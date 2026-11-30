"""Production headless agent runner (``labmango-agent run``).

Modeled after self-hosted agent runners (GitHub Actions Runner, Buildkite Agent):
- Runs Qt-free on Windows, Linux, and macOS (foreground or under an OS service manager).
- Acquires an exclusive single-instance lockfile (``runner.lock``) per agent home.
- Handles ``SIGINT`` / ``SIGTERM`` (and Windows ``SIGBREAK``) with immediate wake-up and graceful
  outbox drain before exit.
- Schedules heartbeat + outbox flush, monitoring policy sync (ETag), and optional license checks
  using monotonic deadlines, fleet jitter, bounded exponential backoff, ``Retry-After`` precedence,
  and an auth-revocation circuit breaker.
- Persists non-secret operational telemetry atomically to ``runtime_state.json``.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from ..agent_api import (
    AgentApiClient,
    AgentIdentity,
    IdentityStore,
    SessionLogOutbox,
    errors,
    load_credentials,
)
from ..agent_api.client import CAPABILITY_LICENSE_CHECKS
from ..licensing import CheckResult, CheckStatus, SafetyPolicy, parse_checks, preset_executables, result_body, run_check
from ..licensing.probes import default_allowed_roots
from .backoff import FailureTracker, RetryPolicy, jittered_interval
from .lock import ProcessLock
from .state import RunnerLifecycleState, RuntimeState, RuntimeStateStore

MAX_LICENSE_REPORT_BYTES = 262_144
CLOCK_SKEW_WARN_SECONDS = 60.0
CLOCK_SKEW_CRITICAL_SECONDS = 240.0


def compute_clock_skew_seconds(server_time: Optional[datetime], *, now: Optional[float] = None) -> Optional[float]:
    """Return ``local_utc - server_utc`` in seconds, or ``None`` if *server_time* is missing."""
    if server_time is None:
        return None
    if server_time.tzinfo is None:
        server_utc = server_time.replace(tzinfo=timezone.utc)
    else:
        server_utc = server_time.astimezone(timezone.utc)
    local_ts = time.time() if now is None else float(now)
    return round(local_ts - server_utc.timestamp(), 2)


@dataclass(frozen=True)
class RunnerConfig:
    heartbeat_interval_s: float = 60.0
    policy_interval_s: float = 120.0
    license_interval_s: float = 900.0
    unenrolled_poll_interval_s: float = 30.0
    jitter_ratio: float = 0.15
    shutdown_drain_timeout_s: float = 5.0
    enable_license_checks: bool = True
    use_lock: bool = True
    mode: str = "daemon"
    agent_version: str = "0.0.0"
    retry_policy: RetryPolicy = RetryPolicy()


@dataclass(frozen=True)
class CycleSummary:
    enrolled: bool
    heartbeat_ok: bool
    session_logs_sent: int = 0
    policy_synced: bool = False
    license_checks_run: int = 0
    clock_skew_seconds: Optional[float] = None
    error: Optional[str] = None


class AgentRunner:
    """Headless, Qt-free background agent loop."""

    def __init__(
        self,
        store: IdentityStore,
        *,
        config: Optional[RunnerConfig] = None,
        logger: Optional[logging.Logger] = None,
        client_factory: Callable[..., AgentApiClient] = AgentApiClient,
        license_runner: Callable[[Any, SafetyPolicy], CheckResult] = run_check,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self._store = store
        self._config = config or RunnerConfig()
        self._logger = logger or logging.getLogger("labmango.runner")
        self._client_factory = client_factory
        self._license_runner = license_runner
        self._clock = clock
        self._monotonic = monotonic

        self._stop_event = threading.Event()
        self._reload_event = threading.Event()
        self._state_store = RuntimeStateStore(store.directory)
        self._outbox = SessionLogOutbox(store.directory / "session_log_outbox.json", logger=self._logger)
        self._lock = ProcessLock(
            store.directory / "runner.lock",
            mode=self._config.mode,
            version=self._config.agent_version,
        )

        self._client: Optional[AgentApiClient] = None
        self._identity: Optional[AgentIdentity] = None
        self._capabilities: tuple[str, ...] = ()
        self._policy_etag = ""
        self._license_etag = ""
        self._license_checks: list[Any] = []
        self._license_last_run: dict[str, datetime] = {}
        self._last_license_sequence = 0
        self._pending_license_reports: dict[str, tuple[str, dict]] = {}

        self._heartbeat_tracker = FailureTracker(self._config.retry_policy)
        self._policy_tracker = FailureTracker(self._config.retry_policy)
        self._license_tracker = FailureTracker(self._config.retry_policy)

        self._state = RuntimeState(
            mode=self._config.mode,
            state=RunnerLifecycleState.STOPPED,
            pid=os.getpid(),
            agent_version=self._config.agent_version,
        )

    @property
    def state(self) -> RuntimeState:
        return self._state

    @property
    def stop_requested(self) -> bool:
        return self._stop_event.is_set()

    def request_stop(self, reason: str = "stop requested") -> None:
        if not self._stop_event.is_set():
            self._logger.info("[Runner] Shutdown signal received (%s); draining.", reason)
            self._stop_event.set()

    def request_reload(self) -> None:
        self._logger.info("[Runner] Reload requested; will reload credentials and policy.")
        self._reload_event.set()

    # ------------------------------------------------------------------ signals

    def install_signal_handlers(self) -> dict[int, Any]:
        """Install graceful shutdown / reload handlers on the main thread."""
        previous: dict[int, Any] = {}
        if threading.current_thread() is not threading.main_thread():
            return previous

        def _handle_stop(signum: int, _frame: Any) -> None:
            try:
                name = signal.Signals(signum).name
            except ValueError:
                name = str(signum)
            self.request_stop(name)

        def _handle_reload(_signum: int, _frame: Any) -> None:
            self.request_reload()

        for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    previous[int(sig)] = signal.getsignal(sig)
                    signal.signal(sig, _handle_stop)
                except (OSError, ValueError):
                    pass

        sighup = getattr(signal, "SIGHUP", None)
        if sighup is not None:
            try:
                previous[int(sighup)] = signal.getsignal(sighup)
                signal.signal(sighup, _handle_reload)
            except (OSError, ValueError):
                pass
        return previous

    @staticmethod
    def restore_signal_handlers(previous: dict[int, Any]) -> None:
        if threading.current_thread() is not threading.main_thread():
            return
        for signum, handler in previous.items():
            try:
                signal.signal(signum, handler)
            except (OSError, ValueError):
                pass

    # ------------------------------------------------------------------ credentials & state

    def _now_iso(self) -> str:
        return datetime.fromtimestamp(self._clock(), tz=timezone.utc).isoformat()

    def _persist_state(self, **changes: Any) -> None:
        changes.setdefault("pending_session_logs", self._outbox.count())
        known = set(RuntimeState.__dataclass_fields__)
        merged = {**self._state.to_dict(), **{k: v for k, v in changes.items() if k in known}}
        self._state = self._state_store.save(RuntimeState(**merged))

    def _close_client(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None

    def reload_identity(self) -> bool:
        """Load credentials from :class:`IdentityStore`; returns True when usable."""
        self._reload_event.clear()
        identity, key = load_credentials(self._store)
        if identity is None or not identity.is_enrolled or key is None:
            self._close_client()
            self._identity = None
            self._capabilities = ()
            self._policy_etag = ""
            self._license_etag = ""
            self._license_checks = []
            if identity is not None and identity.is_enrolled and key is None:
                self._logger.error(
                    "[Runner] Private key for agent %s is missing or mismatched; re-enrollment required.",
                    identity.agent_uid,
                )
            else:
                self._logger.warning(
                    "[Runner] Computer is not enrolled. Run `labmango-agent enroll --url <url> --agent-uid <uuid>`."
                )
            self._persist_state(state=RunnerLifecycleState.NOT_ENROLLED)
            return False

        # Re-use existing client if identity is unchanged.
        if (
            self._client is not None
            and self._identity is not None
            and self._identity.agent_uid == identity.agent_uid
            and self._identity.backend_url == identity.backend_url
            and self._identity.public_key_sha256 == identity.public_key_sha256
        ):
            return True

        self._close_client()
        verify = identity.extra.get("tls_verify", True)
        self._client = self._client_factory(
            identity.backend_url,
            identity=identity,
            key=key,
            verify=verify,
            timeout=10.0,
            logger=self._logger,
            clock=self._clock,
        )
        self._identity = identity
        self._capabilities = ()
        self._policy_etag = ""
        self._license_etag = ""
        self._logger.info(
            "[Runner] Loaded identity agent_uid=%s backend=%s key_storage=%s",
            identity.agent_uid,
            identity.backend_key,
            identity.key_storage,
        )
        return True

    def _probe_backend_info(self) -> Optional[float]:
        """Fetch ``GET /agent/info`` to refresh capabilities and detect clock skew."""
        if self._client is None:
            return None
        try:
            info = self._client.get_info()
        except errors.AgentApiError as error:
            self._logger.warning("[Runner] Backend info probe failed: %s", error)
            return None
        self._capabilities = info.capabilities
        if self._identity and info.backend_key and info.backend_key != self._identity.backend_key:
            self._logger.error(
                "[Runner] Backend key mismatch: enrolled=%s server=%s (check proxy/URL configuration).",
                self._identity.backend_key,
                info.backend_key,
            )
        skew = compute_clock_skew_seconds(info.server_time, now=self._clock())
        if skew is not None:
            abs_skew = abs(skew)
            if abs_skew >= CLOCK_SKEW_CRITICAL_SECONDS:
                self._logger.error(
                    "[Runner] Critical clock skew %.1fs (signatures are rejected above 300s); check NTP sync.",
                    skew,
                )
            elif abs_skew >= CLOCK_SKEW_WARN_SECONDS:
                self._logger.warning("[Runner] Clock skew detected: %.1fs relative to backend.", skew)
        self._persist_state(clock_skew_seconds=skew)
        return skew

    # ------------------------------------------------------------------ individual tasks

    def _run_heartbeat(self) -> tuple[bool, float, int, Optional[str]]:
        """Execute one heartbeat + outbox flush. Returns ``(ok, next_delay_s, logs_sent, error_str)``."""
        if self._client is None:
            return False, self._config.unenrolled_poll_interval_s, 0, "not enrolled"
        try:
            self._client.heartbeat()
        except errors.Unauthenticated as error:
            delay = self._heartbeat_tracker.record_failure(str(error), is_auth_error=True)
            if self._heartbeat_tracker.is_auth_tripped:
                self._logger.error(
                    "[Runner] Authentication rejected %d times (revoked/decommissioned or clock skew > 300s); "
                    "slowing probes to %.0fs: %s",
                    self._heartbeat_tracker.consecutive_auth_failures,
                    delay,
                    error,
                )
                lifecycle = RunnerLifecycleState.AUTH_REJECTED
            else:
                self._logger.warning("[Runner] Heartbeat authentication error (retry in %.1fs): %s", delay, error)
                lifecycle = RunnerLifecycleState.DEGRADED
            self._probe_backend_info()
            self._persist_state(
                state=lifecycle,
                last_heartbeat_ok=False,
                last_heartbeat_error=str(error)[:300],
                consecutive_heartbeat_failures=self._heartbeat_tracker.consecutive_failures,
            )
            return False, delay, 0, str(error)
        except errors.AgentApiError as error:
            delay = self._heartbeat_tracker.record_failure(str(error), retry_after=error.retry_after)
            self._logger.warning(
                "[Runner] Heartbeat failed (attempt=%d, retry in %.1fs): %s",
                self._heartbeat_tracker.consecutive_failures,
                delay,
                error,
            )
            self._persist_state(
                state=RunnerLifecycleState.DEGRADED,
                last_heartbeat_ok=False,
                last_heartbeat_error=str(error)[:300],
                consecutive_heartbeat_failures=self._heartbeat_tracker.consecutive_failures,
            )
            return False, delay, 0, str(error)

        self._heartbeat_tracker.record_success()
        sent = self._outbox.flush(self._client)
        self._flush_license_reports()
        self._persist_state(
            state=RunnerLifecycleState.RUNNING,
            last_heartbeat_at=self._now_iso(),
            last_heartbeat_ok=True,
            last_heartbeat_error=None,
            consecutive_heartbeat_failures=0,
        )
        next_delay = jittered_interval(self._config.heartbeat_interval_s, jitter_ratio=self._config.jitter_ratio)
        return True, next_delay, sent, None

    def _run_policy_sync(self) -> tuple[bool, float]:
        if self._client is None:
            return False, self._config.unenrolled_poll_interval_s
        try:
            policy = self._client.get_monitoring_policy(self._policy_etag)
            if policy is not None:
                self._policy_etag = policy.etag
                self._logger.info(
                    "[Runner] Monitoring policy updated generation=%s expected_devices=%d",
                    policy.generation_key,
                    len(policy.expected_devices),
                )
            self._policy_tracker.record_success()
            self._persist_state(last_policy_sync_at=self._now_iso())
            return True, jittered_interval(self._config.policy_interval_s, jitter_ratio=self._config.jitter_ratio)
        except errors.AgentApiError as error:
            delay = self._policy_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] Monitoring policy sync failed (retry in %.1fs): %s", delay, error)
            return False, delay

    def _safety_policy(self) -> SafetyPolicy:
        verify = self._identity.extra.get("tls_verify", True) if self._identity else True
        return SafetyPolicy(
            allowed_roots=default_allowed_roots(),
            trusted_paths=frozenset(preset_executables()),
            allow_configured_paths=bool(verify),
        )

    def _run_license_checks(self) -> tuple[int, float]:
        if self._client is None or not self._config.enable_license_checks:
            return 0, self._config.license_interval_s
        if CAPABILITY_LICENSE_CHECKS not in self._capabilities:
            return 0, jittered_interval(self._config.license_interval_s, jitter_ratio=self._config.jitter_ratio)

        try:
            items, new_etag = self._client.get_license_checks(self._license_etag)
            if items is not None:
                checks, rejected = parse_checks(items)
                self._license_checks = checks
                self._license_etag = new_etag
                for key, reason in rejected.items():
                    self._logger.warning("[Runner] License check '%s' rejected: %s", key, reason)
            self._license_tracker.record_success()
        except errors.AgentApiError as error:
            delay = self._license_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] License check sync failed (retry in %.1fs): %s", delay, error)
            return 0, delay

        now_dt = datetime.fromtimestamp(self._clock(), tz=timezone.utc)
        policy = self._safety_policy()
        executed = 0
        for check in self._license_checks:
            if self._stop_event.is_set():
                break
            last = self._license_last_run.get(check.key)
            if last is not None and (now_dt - last).total_seconds() < check.interval_minutes * 60:
                continue
            result = self._license_runner(check, policy)
            self._license_last_run[check.key] = now_dt
            executed += 1
            self._queue_license_report(result)
            if result.status == CheckStatus.OK:
                self._logger.info(
                    "[Runner] License check %s ok (%d license(s), %dms)",
                    check.key,
                    len(result.licenses),
                    result.duration_ms,
                )
            else:
                self._logger.warning(
                    "[Runner] License check %s status=%s code=%s",
                    check.key,
                    result.status,
                    result.error_code,
                )

        self._flush_license_reports()
        self._persist_state(last_license_sync_at=self._now_iso())
        return executed, jittered_interval(self._config.license_interval_s, jitter_ratio=self._config.jitter_ratio)

    def _queue_license_report(self, result: CheckResult) -> None:
        sequence = max(self._last_license_sequence + 1, int(self._clock() * 1000))
        self._last_license_sequence = sequence
        body = result_body(result, sequence=sequence)
        encoded_len = len(json.dumps(body, separators=(",", ":")).encode("utf-8"))
        if encoded_len > MAX_LICENSE_REPORT_BYTES:
            self._logger.warning(
                "[Runner] License report for %s exceeds %d bytes (%d); skipped",
                result.check_key,
                MAX_LICENSE_REPORT_BYTES,
                encoded_len,
            )
            return
        self._pending_license_reports[result.check_key] = (str(uuid.uuid4()), body)

    def _flush_license_reports(self) -> None:
        if self._client is None or not self._pending_license_reports:
            return
        for check_key, (idem_key, body) in list(self._pending_license_reports.items()):
            try:
                ack = self._client.report_license_check(check_key, body, idem_key)
            except (errors.Unauthenticated, errors.NotEnrolled):
                continue
            except errors.Conflict as error:
                if error.code == "request_in_progress":
                    continue
                self._pending_license_reports.pop(check_key, None)
                continue
            except errors.AgentApiError as error:
                if not error.is_retryable:
                    self._pending_license_reports.pop(check_key, None)
                continue
            result_info = ack.get("result") if isinstance(ack, dict) else None
            outcome = result_info.get("value") if isinstance(result_info, dict) else result_info
            if outcome == "outdated_revision":
                self._license_etag = ""
            if self._pending_license_reports.get(check_key, (None,))[0] == idem_key:
                self._pending_license_reports.pop(check_key, None)

    # ------------------------------------------------------------------ lifecycle

    def _drain(self) -> None:
        self._persist_state(state=RunnerLifecycleState.DRAINING)
        if self._client is not None and self._outbox.count() > 0:
            self._logger.info("[Runner] Draining %d pending session log(s) before exit.", self._outbox.count())
            try:
                self._outbox.flush(self._client)
            except Exception as error:
                self._logger.warning("[Runner] Final outbox drain failed: %s", error)
        self._close_client()
        self._persist_state(state=RunnerLifecycleState.STOPPED)
        self._logger.info("[Runner] Agent stopped cleanly.")

    def run_once(self) -> CycleSummary:
        """Execute a single heartbeat, policy sync, and optional license check cycle, then return."""
        if self._config.use_lock:
            self._lock.acquire()
        try:
            self._persist_state(
                state=RunnerLifecycleState.STARTING,
                pid=os.getpid(),
                started_at=self._now_iso(),
            )
            if not self.reload_identity():
                self._persist_state(state=RunnerLifecycleState.STOPPED)
                return CycleSummary(enrolled=False, heartbeat_ok=False, error="not enrolled")

            skew = self._probe_backend_info()
            hb_ok, _, logs_sent, hb_err = self._run_heartbeat()
            policy_ok = False
            license_runs = 0
            if hb_ok:
                policy_ok, _ = self._run_policy_sync()
                if self._config.enable_license_checks:
                    license_runs, _ = self._run_license_checks()
            self._drain()
            return CycleSummary(
                enrolled=True,
                heartbeat_ok=hb_ok,
                session_logs_sent=logs_sent,
                policy_synced=policy_ok,
                license_checks_run=license_runs,
                clock_skew_seconds=skew,
                error=hb_err,
            )
        finally:
            if self._config.use_lock:
                self._lock.release()

    def run_forever(self, *, install_signals: bool = True) -> int:
        """Run the agent daemon loop until :meth:`request_stop` or a termination signal."""
        if self._config.use_lock:
            self._lock.acquire()
        previous_signals = self.install_signal_handlers() if install_signals else {}
        try:
            self._logger.info(
                "[Runner] Starting Lab Mango agent v%s (pid=%d, home=%s)",
                self._config.agent_version,
                os.getpid(),
                self._store.directory,
            )
            self._persist_state(
                state=RunnerLifecycleState.STARTING,
                pid=os.getpid(),
                started_at=self._now_iso(),
            )
            now = self._monotonic()
            next_heartbeat = now
            next_policy = now
            next_license = now
            next_info = now

            if self.reload_identity():
                self._probe_backend_info()
                next_info = now + 3600.0
            else:
                next_heartbeat = now + self._config.unenrolled_poll_interval_s

            while not self._stop_event.is_set():
                if self._reload_event.is_set():
                    if self.reload_identity():
                        self._probe_backend_info()
                        now = self._monotonic()
                        next_heartbeat = now
                        next_policy = now
                        next_license = now
                        next_info = now + 3600.0

                now = self._monotonic()
                if self._client is None:
                    if now >= next_heartbeat:
                        if self.reload_identity():
                            self._probe_backend_info()
                            next_heartbeat = now
                            next_policy = now
                            next_license = now
                            next_info = now + 3600.0
                            continue
                        next_heartbeat = now + self._config.unenrolled_poll_interval_s
                    sleep_s = max(0.1, min(5.0, next_heartbeat - self._monotonic()))
                    self._stop_event.wait(sleep_s)
                    continue

                if now >= next_info:
                    self._probe_backend_info()
                    next_info = self._monotonic() + 3600.0

                if now >= next_heartbeat:
                    _, delay, _, _ = self._run_heartbeat()
                    next_heartbeat = self._monotonic() + delay

                if not self._stop_event.is_set() and now >= next_policy:
                    _, delay = self._run_policy_sync()
                    next_policy = self._monotonic() + delay

                if not self._stop_event.is_set() and self._config.enable_license_checks and now >= next_license:
                    _, delay = self._run_license_checks()
                    next_license = self._monotonic() + delay

                next_due = min(next_heartbeat, next_policy, next_info)
                if self._config.enable_license_checks:
                    next_due = min(next_due, next_license)
                sleep_s = max(0.1, min(10.0, next_due - self._monotonic()))
                self._stop_event.wait(sleep_s)

            self._drain()
            return 0
        finally:
            if install_signals:
                self.restore_signal_handlers(previous_signals)
            if self._config.use_lock:
                self._lock.release()
