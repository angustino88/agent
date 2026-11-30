"""Production diagnostics & preflight checks (``labmango-agent doctor``).

Modeled after ``actions/runner --check`` and ``brew doctor``: runs fast, secret-safe checks
covering host environment, disk space, identity/key integrity, key file permissions, backend
reachability, clock skew (crucial for Ed25519 ±300s signatures), live heartbeat, outbox health,
and OS service / runner lock status.
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import stat
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from ..agent_api import AgentApiClient, FileKeyStore, IdentityStore, SessionLogOutbox, errors, load_credentials
from .lock import inspect_lock, is_pid_alive
from .runner import CLOCK_SKEW_CRITICAL_SECONDS, CLOCK_SKEW_WARN_SECONDS, compute_clock_skew_seconds
from .service import ServiceStatus, get_service_backend
from .state import RuntimeStateStore

MIN_DISK_FREE_FAIL_BYTES = 10 * 1024 * 1024  # 10 MiB
MIN_DISK_FREE_WARN_BYTES = 100 * 1024 * 1024  # 100 MiB


@dataclass(frozen=True)
class DiagnosticCheck:
    name: str
    status: str  # "ok" | "warn" | "fail" | "skip"
    summary: str
    detail: dict[str, Any]
    remediation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DiagnosticReport:
    overall: str  # "ok" | "warn" | "fail"
    agent_version: str
    agent_home: str
    checks: tuple[DiagnosticCheck, ...]

    @property
    def ok(self) -> bool:
        return self.overall != "fail"

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "agent_version": self.agent_version,
            "agent_home": self.agent_home,
            "checks": [c.to_dict() for c in self.checks],
        }


def run_diagnostics(
    store: IdentityStore,
    *,
    agent_version: str = "0.0.0",
    offline: bool = False,
    client_factory: Callable[..., AgentApiClient] = AgentApiClient,
    service_status_fn: Optional[Callable[[], ServiceStatus]] = None,
    clock: Callable[[], float] = time.time,
) -> DiagnosticReport:
    """Run all preflight and runtime health checks without leaking any secrets."""
    checks: list[DiagnosticCheck] = []
    home = store.directory

    # 1. Runtime environment
    checks.append(
        DiagnosticCheck(
            name="runtime",
            status="ok",
            summary=f"Lab Mango Agent {agent_version} on {platform.system()} {platform.machine()} (Python {platform.python_version()})",
            detail={
                "agent_version": agent_version,
                "python": platform.python_version(),
                "platform": sys.platform,
                "arch": platform.machine(),
                "hostname": socket.gethostname(),
            },
        )
    )

    # 2. Agent home directory & disk space
    checks.append(_check_agent_home(home))

    # 3. Identity & TLS configuration
    identity, key = load_credentials(store)
    if identity is None:
        checks.append(
            DiagnosticCheck(
                name="identity",
                status="fail",
                summary="Not enrolled (identity.json not found).",
                detail={"enrolled": False, "path": str(store.path)},
                remediation="Run `labmango-agent enroll --url <server-url> --agent-uid <uuid>`.",
            )
        )
    elif not identity.is_enrolled:
        checks.append(
            DiagnosticCheck(
                name="identity",
                status="fail",
                summary=f"Enrollment incomplete (state={identity.state}).",
                detail={"enrolled": False, "state": identity.state, "agent_uid": identity.agent_uid},
                remediation="Re-run `labmango-agent enroll` with a fresh grant to complete enrollment.",
            )
        )
    else:
        verify = identity.extra.get("tls_verify", True)
        tls_warn = verify is False or identity.backend_url.startswith("http://")
        checks.append(
            DiagnosticCheck(
                name="identity",
                status="warn" if tls_warn else "ok",
                summary=(
                    f"Enrolled as {identity.agent_uid} on {identity.backend_key}"
                    + (" (TLS verification disabled!)" if tls_warn else "")
                ),
                detail={
                    "enrolled": True,
                    "agent_uid": identity.agent_uid,
                    "backend_key": identity.backend_key,
                    "backend_url": identity.backend_url,
                    "tls_verify": verify,
                },
                remediation="Re-enroll over HTTPS without --insecure for production use." if tls_warn else "",
            )
        )

    # 4. Private key availability & permissions
    checks.append(_check_key_store(store, identity, key))

    # 5. Outbox health
    outbox = SessionLogOutbox(home / "session_log_outbox.json")
    pending = outbox.count()
    quarantined = outbox.quarantined_count()
    outbox_status = "warn" if (pending > 100 or quarantined > 0) else "ok"
    checks.append(
        DiagnosticCheck(
            name="outbox",
            status=outbox_status,
            summary=f"{pending} pending session log(s), {quarantined} quarantined file(s).",
            detail={"pending_session_logs": pending, "quarantined_files": quarantined},
            remediation="Inspect backend connectivity or quarantined outbox files." if outbox_status == "warn" else "",
        )
    )

    # 6. Runner lock & service state
    checks.append(_check_runner_and_service(home, service_status_fn))

    # 7. Online checks: backend info, clock skew, signed heartbeat
    if offline:
        checks.append(
            DiagnosticCheck(
                name="backend",
                status="skip",
                summary="Skipped (--offline).",
                detail={},
            )
        )
    elif identity is not None and identity.is_enrolled and key is not None:
        checks.extend(_check_online(identity, key, client_factory=client_factory, clock=clock))
    else:
        checks.append(
            DiagnosticCheck(
                name="backend",
                status="skip",
                summary="Skipped until enrolled with a valid key.",
                detail={},
            )
        )

    if any(c.status == "fail" for c in checks):
        overall = "fail"
    elif any(c.status == "warn" for c in checks):
        overall = "warn"
    else:
        overall = "ok"

    return DiagnosticReport(
        overall=overall,
        agent_version=agent_version,
        agent_home=str(home),
        checks=tuple(checks),
    )


def _check_agent_home(home: Path) -> DiagnosticCheck:
    probe_target = home if home.exists() else home.parent
    writable = os.access(probe_target, os.W_OK) if probe_target.exists() else False
    free_bytes: Optional[int] = None
    try:
        if probe_target.exists():
            free_bytes = shutil.disk_usage(probe_target).free
    except OSError:
        free_bytes = None

    detail = {
        "path": str(home),
        "exists": home.exists(),
        "writable": writable,
        "free_bytes": free_bytes,
    }
    if not writable:
        return DiagnosticCheck(
            name="agent_home",
            status="fail",
            summary=f"Agent state directory is not writable: {home}",
            detail=detail,
            remediation="Run as the service/admin account or set --home / LABMANGO_AGENT_HOME.",
        )
    if free_bytes is not None and free_bytes < MIN_DISK_FREE_FAIL_BYTES:
        return DiagnosticCheck(
            name="agent_home",
            status="fail",
            summary=f"Critically low disk space at {home} ({free_bytes // (1024 * 1024)} MiB free).",
            detail=detail,
            remediation="Free disk space so the outbox and logs can be persisted safely.",
        )
    if free_bytes is not None and free_bytes < MIN_DISK_FREE_WARN_BYTES:
        return DiagnosticCheck(
            name="agent_home",
            status="warn",
            summary=f"Low disk space at {home} ({free_bytes // (1024 * 1024)} MiB free).",
            detail=detail,
            remediation="Free disk space before log/outbox growth hits limits.",
        )
    free_mb = f"{free_bytes // (1024 * 1024)} MiB free" if free_bytes is not None else "disk space unknown"
    return DiagnosticCheck(
        name="agent_home",
        status="ok",
        summary=f"Writable ({free_mb}).",
        detail=detail,
    )


def _check_key_store(store: IdentityStore, identity: Any, key: Any) -> DiagnosticCheck:
    if identity is None or not identity.is_enrolled:
        return DiagnosticCheck(
            name="key_store",
            status="skip",
            summary="No enrolled identity to verify key against.",
            detail={"configured_tier": store.key_store.storage_tier},
        )
    if key is None:
        return DiagnosticCheck(
            name="key_store",
            status="fail",
            summary=f"Private key missing or mismatched for agent {identity.agent_uid}.",
            detail={"key_storage": identity.key_storage, "key_available": False},
            remediation="Ensure you run as the same account that enrolled, or unenroll and re-enroll.",
        )

    # Check software key file permissions on POSIX
    key_file = FileKeyStore(store.directory / "keys")._path(identity.agent_uid)
    if os.name == "posix" and key_file.exists():
        mode = stat.S_IMODE(key_file.stat().st_mode)
        if mode & 0o077:
            return DiagnosticCheck(
                name="key_store",
                status="warn",
                summary=f"Key available ({identity.key_storage}), but key file permissions are too open ({oct(mode)}).",
                detail={"key_storage": identity.key_storage, "key_available": True, "file_mode": oct(mode)},
                remediation=f"Restrict key file permissions: chmod 600 {key_file}",
            )

    return DiagnosticCheck(
        name="key_store",
        status="ok",
        summary=f"Private key verified ({identity.key_storage}).",
        detail={
            "key_storage": identity.key_storage,
            "key_available": True,
            "public_key_sha256_prefix": identity.public_key_sha256[:16],
        },
    )


def _check_runner_and_service(
    home: Path,
    service_status_fn: Optional[Callable[[], ServiceStatus]],
) -> DiagnosticCheck:
    locked, lock_meta = inspect_lock(home / "runner.lock")
    runtime_state = RuntimeStateStore(home).load()
    if service_status_fn is not None:
        svc = service_status_fn()
    else:
        try:
            svc = get_service_backend(agent_home=home).status()
        except Exception as error:
            svc = ServiceStatus(
                installed=False,
                running=False,
                state="unknown",
                service_name="labmango-agent",
                platform=sys.platform,
                detail=str(error),
            )

    runner_alive = locked or (lock_meta is not None and is_pid_alive(lock_meta.pid))
    detail: dict[str, Any] = {
        "service": svc.to_dict(),
        "runner_locked": locked,
        "runner_pid": lock_meta.pid if lock_meta else None,
        "runtime_state": runtime_state.to_dict() if runtime_state else None,
    }
    if runtime_state and runtime_state.state == "auth_rejected":
        return DiagnosticCheck(
            name="service",
            status="fail",
            summary="Runner is active but backend rejected authentication (revoked or clock skew).",
            detail=detail,
            remediation="Verify clock skew and check agent status in Lab Mango; re-enroll if revoked.",
        )
    if svc.running or runner_alive:
        return DiagnosticCheck(
            name="service",
            status="ok",
            summary=f"Service={svc.state}, runner_active={runner_alive}"
            + (f" (pid={lock_meta.pid})" if lock_meta and runner_alive else ""),
            detail=detail,
        )
    return DiagnosticCheck(
        name="service",
        status="warn",
        summary=f"No running agent process detected (service={svc.state}).",
        detail=detail,
        remediation="Run `labmango-agent service install --start` or `labmango-agent run`.",
    )


def _check_online(
    identity: Any,
    key: Any,
    *,
    client_factory: Callable[..., AgentApiClient],
    clock: Callable[[], float],
) -> list[DiagnosticCheck]:
    results: list[DiagnosticCheck] = []
    verify = identity.extra.get("tls_verify", True)
    client = client_factory(
        identity.backend_url,
        identity=identity,
        key=key,
        verify=verify,
        timeout=10.0,
        clock=clock,
    )
    try:
        # Backend info & backend_key match
        try:
            info = client.get_info()
        except errors.AgentApiError as error:
            results.append(
                DiagnosticCheck(
                    name="backend_info",
                    status="fail",
                    summary=f"Backend unreachable: {error}",
                    detail={"backend_url": identity.backend_url, "error": str(error)},
                    remediation="Check network, DNS, proxy, and TLS certificate trust.",
                )
            )
            return results

        if info.backend_key and info.backend_key != identity.backend_key:
            results.append(
                DiagnosticCheck(
                    name="backend_info",
                    status="fail",
                    summary=f"Backend key mismatch (enrolled={identity.backend_key}, server={info.backend_key}).",
                    detail={"enrolled_backend_key": identity.backend_key, "server_backend_key": info.backend_key},
                    remediation="Verify the enrolled URL points to the right department backend.",
                )
            )
        else:
            results.append(
                DiagnosticCheck(
                    name="backend_info",
                    status="ok",
                    summary=f"Reachable ({info.backend_key}, {len(info.capabilities)} capabilities).",
                    detail={"backend_key": info.backend_key, "capabilities": list(info.capabilities)},
                )
            )

        # Clock skew
        skew = compute_clock_skew_seconds(info.server_time, now=clock())
        if skew is None:
            results.append(
                DiagnosticCheck(
                    name="clock_skew",
                    status="warn",
                    summary="Backend did not return server_time; clock skew not verified.",
                    detail={},
                )
            )
        elif abs(skew) >= CLOCK_SKEW_CRITICAL_SECONDS:
            results.append(
                DiagnosticCheck(
                    name="clock_skew",
                    status="fail",
                    summary=f"Clock skew is {skew:+.1f}s (limit ±300s).",
                    detail={"skew_seconds": skew},
                    remediation="Sync system time with NTP immediately; signed requests fail beyond ±300s.",
                )
            )
        elif abs(skew) >= CLOCK_SKEW_WARN_SECONDS:
            results.append(
                DiagnosticCheck(
                    name="clock_skew",
                    status="warn",
                    summary=f"Clock skew is {skew:+.1f}s.",
                    detail={"skew_seconds": skew},
                    remediation="Check NTP synchronization on this host.",
                )
            )
        else:
            results.append(
                DiagnosticCheck(
                    name="clock_skew",
                    status="ok",
                    summary=f"Clock within tolerance ({skew:+.1f}s).",
                    detail={"skew_seconds": skew},
                )
            )

        # Live signed heartbeat
        try:
            beat = client.heartbeat()
            results.append(
                DiagnosticCheck(
                    name="heartbeat",
                    status="ok",
                    summary=f"Signed heartbeat succeeded (status={beat.status or 'ok'}).",
                    detail={
                        "ok": True,
                        "status": beat.status,
                        "last_seen_at": beat.last_seen_at.isoformat() if beat.last_seen_at else None,
                    },
                )
            )
        except errors.Unauthenticated as error:
            results.append(
                DiagnosticCheck(
                    name="heartbeat",
                    status="fail",
                    summary=f"Signed heartbeat rejected (401): {error}",
                    detail={"ok": False, "status": error.status, "code": error.code},
                    remediation="Agent may be revoked/decommissioned or clock skew exceeded 300s.",
                )
            )
        except errors.AgentApiError as error:
            results.append(
                DiagnosticCheck(
                    name="heartbeat",
                    status="fail",
                    summary=f"Signed heartbeat failed: {error}",
                    detail={"ok": False, "status": error.status, "code": error.code},
                    remediation="Inspect backend logs and network connectivity.",
                )
            )
    finally:
        client.close()
    return results
