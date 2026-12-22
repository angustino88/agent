"""Production headless agent runner (``labmango-agent run``).

Modeled after self-hosted agent runners (GitHub Actions Runner, Buildkite Agent):
- Runs Qt-free on Windows, Linux, and macOS (foreground or under an OS service manager).
- Acquires an exclusive single-instance lockfile (``runner.lock``) per agent home.
- Handles ``SIGINT`` / ``SIGTERM`` (and Windows ``SIGBREAK``) with immediate wake-up and graceful
  outbox drain + ``offline`` activity report before exit.
- Schedules heartbeat (with ``agent_version``) + outbox flushes (session logs & durable license
  reports), equipment state snapshot (OS, IP, disk usage, system info), live activity keep-alive,
  monitoring policy sync (ETag) + PnP/USB device observations, and optional license checks using
  monotonic deadlines, fleet jitter, bounded exponential backoff, ``Retry-After`` precedence, and
  an auth-revocation circuit breaker.
- Carries out signed backend commands (capability ``commands_v1``, Windows only): verifies each envelope against
  a pinned key, acknowledges, restarts, and reports the result after the reboot (``src/core/commands``).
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
from pathlib import Path
from typing import Any, Callable, Optional

from ..agent_api import (
    ActivityReport,
    AgentApiClient,
    AgentIdentity,
    IdentityStore,
    LicenseReportOutbox,
    SessionLogOutbox,
    errors,
    load_credentials,
)
from ..agent_api.client import (
    CAPABILITY_ACTIVITY,
    CAPABILITY_COMMANDS,
    CAPABILITY_COMPUTING_PROFILE,
    CAPABILITY_DEVICE_OBSERVATIONS,
    CAPABILITY_LICENSE_CHECKS,
)
from ..commands import (
    CommandExecutor,
    PinnedCommandKeys,
    commands_dir,
    restart_windows,
    supports_commands,
    tls_is_verified,
)
from ..commands import boot_time as os_boot_time
from ..commands.actions import OsActions, default_os_actions
from ..commands.envelope import MAX_CLOCK_SKEW_SECONDS
from ..sequence import next_sequence
from ..licensing import CheckResult, CheckStatus, SafetyPolicy, parse_checks, preset_executables, result_body, run_check
from ..licensing.presets import preset_commands
from ..licensing.checks import KEY_PATTERN
from ..licensing.probes import default_allowed_roots, default_program_roots
from ..monitoring import (
    PNP_COLLECTOR_KEY,
    ComputingProfileReporter,
    DeviceObservationReporter,
    ObservedDevice,
    WatchList,
    collect_computing_profile,
    pnp_device,
    scan_sysfs_usb,
)
from .backoff import FailureTracker, RetryPolicy, jittered_interval
from .lock import ProcessLock
from .state import RunnerLifecycleState, RuntimeState, RuntimeStateStore

MAX_LICENSE_REPORT_BYTES = 262_144
SERVER_TIME_MAX_AGE_S = 60.0  # older: ask the backend again before a command is checked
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


def _scan_pnp_devices() -> dict[str, ObservedDevice]:
    """Cross-platform PnP / USB device scan (WMI on Windows, sysfs on Linux)."""
    if os.name == "nt":
        try:
            import pythoncom  # type: ignore[import-not-found]
            import wmi  # type: ignore[import-not-found]
        except ImportError:
            return {}
        pythoncom.CoInitialize()
        try:
            conn = wmi.WMI()
            found: dict[str, ObservedDevice] = {}
            for entity in conn.Win32_PnPEntity():
                device = pnp_device(getattr(entity, "PNPDeviceID", "") or "", getattr(entity, "Name", "") or "")
                if device is not None:
                    found[device.observation_key] = device
            return found
        finally:
            pythoncom.CoUninitialize()
    return scan_sysfs_usb()


@dataclass(frozen=True)
class RunnerConfig:
    heartbeat_interval_s: float = 60.0
    policy_interval_s: float = 120.0
    device_scan_interval_s: float = 30.0
    state_interval_s: float = 300.0
    activity_interval_s: float = 300.0
    license_interval_s: float = 900.0
    unenrolled_poll_interval_s: float = 30.0
    jitter_ratio: float = 0.15
    shutdown_drain_timeout_s: float = 5.0
    enable_license_checks: bool = True
    enable_state_reporting: bool = True
    enable_device_observations: bool = True
    enable_activity_reporting: bool = True
    # Signed backend commands (restart, shutdown, ...). None: on only for the Windows service (D6), whose home no
    # user can write; a copy started by a user does not run commands unless this is set.
    enable_commands: Optional[bool] = None
    # The agent's own log file, returned by the collect_logs command.
    log_file: Optional[str] = None
    # True under the Windows service host, whose recovery action restarts the agent (restart_agent command).
    is_service: bool = False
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
    state_reported: bool = False
    devices_reported: bool = False
    activity_reported: bool = False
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
        state_collector: Optional[Callable[[], dict[str, Any]]] = None,
        device_scanner: Optional[Callable[[], dict[str, ObservedDevice]]] = None,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        boot_time: Callable[[], Optional[datetime]] = os_boot_time,
        restarter: Callable[[int, str], tuple[bool, str]] = restart_windows,
        actions: Optional[OsActions] = None,
    ):
        self._store = store
        self._config = config or RunnerConfig()
        self._logger = logger or logging.getLogger("labmango.runner")
        self._client_factory = client_factory
        self._license_runner = license_runner
        self._state_collector = state_collector
        self._device_scanner = device_scanner or _scan_pnp_devices
        self._clock = clock
        self._monotonic = monotonic
        self._boot_time = boot_time
        self._restarter = restarter
        self._actions = actions
        self._commands_enabled = (
            supports_commands() and self._config.is_service
            if self._config.enable_commands is None
            else self._config.enable_commands
        )
        self._commands_dir = commands_dir(store.directory)
        self._pinned_keys = PinnedCommandKeys(self._commands_dir, logger=self._logger)
        self._command_executor: Optional[CommandExecutor] = None
        self._clock_skew: Optional[float] = None
        self._server_time: Optional[tuple[float, float]] = None  # (backend time, monotonic) at the last probe

        self._stop_event = threading.Event()
        self._reload_event = threading.Event()
        self._state_store = RuntimeStateStore(store.directory)
        self._outbox = SessionLogOutbox(store.directory / "session_log_outbox.json", logger=self._logger)
        self._license_outbox = LicenseReportOutbox(store.directory / "license_report_outbox.json", logger=self._logger)
        self._lock = ProcessLock(
            store.directory / "runner.lock",
            mode=self._config.mode,
            version=self._config.agent_version,
        )

        self._client: Optional[AgentApiClient] = None
        self._identity: Optional[AgentIdentity] = None
        self._capabilities: tuple[str, ...] = ()
        self._policy_etag = ""
        self._watch_list: Optional[WatchList] = None
        self._device_reporter: Optional[DeviceObservationReporter] = None
        self._state_reporter: Optional[ComputingProfileReporter] = None
        self._license_etag = ""
        self._license_checks: list[Any] = []
        self._license_last_run: dict[str, datetime] = {}
        self._last_license_sequence = 0

        self._heartbeat_tracker = FailureTracker(self._config.retry_policy)
        self._policy_tracker = FailureTracker(self._config.retry_policy)
        self._state_tracker = FailureTracker(self._config.retry_policy)
        self._activity_tracker = FailureTracker(self._config.retry_policy)
        self._device_tracker = FailureTracker(self._config.retry_policy)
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
        self._device_reporter = None
        self._state_reporter = None

    def reload_identity(self) -> bool:
        """Load credentials from :class:`IdentityStore`; returns True when usable."""
        self._reload_event.clear()
        identity, key = load_credentials(self._store)
        if identity is None or not identity.is_enrolled or key is None:
            self._close_client()
            self._identity = None
            self._capabilities = ()
            self._policy_etag = ""
            self._watch_list = None
            self._license_etag = ""
            self._license_checks = []
            if identity is not None and identity.is_enrolled and key is None:
                self._logger.error(
                    "[Runner] Private key for agent %s is missing or mismatched; re-enrollment required.",
                    identity.agent_uid,
                )
            else:
                self._logger.warning(
                    "[Runner] %s is not enrolled. Run `labmango-agent enroll --url <url> --agent-uid <uuid>`%s.",
                    "The service" if self._config.is_service else "Computer",
                    " as administrator" if self._config.is_service else "",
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

        previous_uid = self._identity.agent_uid if self._identity is not None else None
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
        self._watch_list = None
        self._license_etag = ""
        self._pinned_keys = PinnedCommandKeys(self._commands_dir, backend_key=identity.backend_key, logger=self._logger)
        self._command_executor = CommandExecutor(
            self._client,
            self._commands_dir,
            agent_uid=identity.agent_uid,
            backend_key=identity.backend_key,
            pinned_keys=self._pinned_keys.load,
            server_now=self._server_now,
            boot_time=self._boot_time,
            restarter=self._restarter,
            actions=self._actions
            or default_os_actions(
                restarter=self._restarter,
                log_file=Path(self._config.log_file) if self._config.log_file else None,
                is_service=self._config.is_service,
            ),
            clock=lambda: datetime.fromtimestamp(self._clock(), tz=timezone.utc),
            logger=self._logger,
        )
        if previous_uid and previous_uid != identity.agent_uid:
            self._license_outbox.clear()
        self._device_reporter = DeviceObservationReporter(
            self._client,
            self._store.directory / f"observations_{PNP_COLLECTOR_KEY}.json",
            collector_key=PNP_COLLECTOR_KEY,
            logger=self._logger,
            clock=self._clock,
        )
        collector = self._state_collector or (
            lambda: collect_computing_profile(
                agent_version=self._config.agent_version,
                backend_url=identity.backend_url,
            )
        )
        self._state_reporter = ComputingProfileReporter(
            collector=collector,
            clock=self._monotonic,
            logger=self._logger,
        )
        self._logger.info(
            "[Runner] Loaded identity agent_uid=%s backend=%s key_storage=%s",
            identity.agent_uid,
            identity.backend_key,
            identity.key_storage,
        )
        return True

    def _reload_changed_key(self) -> bool:
        identity, key = load_credentials(self._store)
        if key is None or self._identity is None or key.public_key_sha256 == self._identity.public_key_sha256:
            return False
        return self.reload_identity()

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
        self._clock_skew = skew
        self._server_time = None if skew is None else (self._clock() - skew, self._monotonic())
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
            heartbeat = self._client.heartbeat(agent_version=self._config.agent_version)
        except errors.Unauthenticated as error:
            if self._reload_changed_key():  # enrolled again while this process runs
                self._heartbeat_tracker.record_success()
                self._probe_backend_info()
                return False, 1.0, 0, str(error)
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
        if not self._capabilities:
            self._probe_backend_info()  # the one at start failed
        sent = self._outbox.flush(self._client)
        self._flush_license_reports()
        self._run_commands(heartbeat.pending_commands)
        self._persist_state(
            state=RunnerLifecycleState.RUNNING,
            last_heartbeat_at=self._now_iso(),
            last_heartbeat_ok=True,
            last_heartbeat_error=None,
            consecutive_heartbeat_failures=0,
        )
        next_delay = jittered_interval(self._config.heartbeat_interval_s, jitter_ratio=self._config.jitter_ratio)
        return True, next_delay, sent, None

    def _server_now(self) -> Optional[datetime]:
        """The backend's clock; None when the offset is unknown or over 60 s (design T5). Counted on from the last
        probe with the monotonic clock, so setting this computer's clock back does not revive an expired command."""
        skew = self._clock_skew
        if self._server_time is None or skew is None or abs(skew) > MAX_CLOCK_SKEW_SECONDS:
            return None
        server, at = self._server_time
        return datetime.fromtimestamp(server + (self._monotonic() - at), tz=timezone.utc)

    def _ensure_command_keys(self) -> None:
        """Pin the backend's command keys once, and only over verified TLS (design D2). Never replaces a pin."""
        if self._pinned_keys.load() or self._client is None or self._identity is None:
            return
        if not tls_is_verified(self._identity.extra.get("tls_verify", True)):
            self._logger.warning(
                "[Commands] No command key pinned and TLS verification is off; commands will be refused."
            )
            return
        try:
            keys = self._client.get_command_keys()
        except errors.AgentApiError as error:
            self._logger.warning("[Commands] Fetching command keys failed: %s", error)
            return
        self._pinned_keys.pin(keys, source="tls_fetch")

    def _run_commands(self, pending: int) -> int:
        """Finish a command left from before a restart, then claim and run pending ones. Returns handled count."""
        executor = self._command_executor
        if not self._commands_enabled or executor is None:
            return 0
        try:
            finished = executor.resume()  # also when the backend offers no commands any more
            if finished is not None:
                self._persist_state(last_command_id=finished.command_id, last_command_status=finished.status)
            checkpoint = executor.load_checkpoint()
            if CAPABILITY_COMMANDS not in self._capabilities or (pending <= 0 and checkpoint is None):
                return 0
            if pending <= 0 and checkpoint.phase != "acking":
                return 0
            self._ensure_command_keys()
            if self._server_now() is None or self._monotonic() - self._server_time[1] > SERVER_TIME_MAX_AGE_S:
                self._probe_backend_info()  # refresh the clock offset before deciding on expiry
            handled = 0
            for envelope in self._client.claim_commands() if self._client is not None else []:
                outcome = executor.handle(envelope)
                handled += 1
                self._persist_state(last_command_id=outcome.command_id, last_command_status=outcome.status)
            return handled
        except errors.AgentApiError as error:
            self._logger.warning("[Commands] Command cycle failed: %s", error)
            return 0
        except Exception:
            self._logger.exception("[Commands] Unexpected error while running commands.")
            return 0

    def _run_state_sync(self) -> tuple[bool, float]:
        if self._client is None or self._state_reporter is None or not self._config.enable_state_reporting:
            return False, self._config.state_interval_s
        if CAPABILITY_COMPUTING_PROFILE not in self._capabilities:
            return False, jittered_interval(self._config.state_interval_s, jitter_ratio=self._config.jitter_ratio)
        try:
            sent = self._state_reporter.report_if_due(self._client)
            self._state_tracker.record_success()
            return sent, jittered_interval(self._config.state_interval_s, jitter_ratio=self._config.jitter_ratio)
        except errors.AgentApiError as error:
            delay = self._state_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] Computing profile report failed (retry in %.1fs): %s", delay, error)
            return False, delay

    def _run_activity_sync(self) -> tuple[bool, float]:
        if self._client is None or not self._config.enable_activity_reporting:
            return False, self._config.activity_interval_s
        if CAPABILITY_ACTIVITY not in self._capabilities:
            return False, jittered_interval(self._config.activity_interval_s, jitter_ratio=self._config.jitter_ratio)
        try:
            self._client.report_activity(ActivityReport(status="free"))
            self._activity_tracker.record_success()
            return True, jittered_interval(self._config.activity_interval_s, jitter_ratio=self._config.jitter_ratio)
        except errors.AgentApiError as error:
            delay = self._activity_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] Activity report failed (retry in %.1fs): %s", delay, error)
            return False, delay

    def _run_policy_sync(self) -> tuple[bool, float]:
        if self._client is None:
            return False, self._config.unenrolled_poll_interval_s
        try:
            if self._device_reporter is not None:
                policy = self._device_reporter.refresh_policy()
                self._policy_etag = policy.etag
                self._watch_list = WatchList.from_policy(policy.expected_devices)
            else:
                policy = self._client.get_monitoring_policy(self._policy_etag)
                if policy is not None:
                    self._policy_etag = policy.etag
                    self._watch_list = WatchList.from_policy(policy.expected_devices)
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

    def _run_device_scan(self) -> tuple[bool, float]:
        if (
            self._client is None
            or self._device_reporter is None
            or not self._config.enable_device_observations
            or CAPABILITY_DEVICE_OBSERVATIONS not in self._capabilities
        ):
            return False, jittered_interval(self._config.device_scan_interval_s, jitter_ratio=self._config.jitter_ratio)
        if self._watch_list is None:
            return False, jittered_interval(self._config.device_scan_interval_s, jitter_ratio=self._config.jitter_ratio)
        try:
            found = self._device_scanner()
            watched = self._watch_list.select(found.values())
            ack = self._device_reporter.report(watched)
            self._device_tracker.record_success()
            return ack is not None, jittered_interval(
                self._config.device_scan_interval_s, jitter_ratio=self._config.jitter_ratio
            )
        except errors.AgentApiError as error:
            delay = self._device_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] Device observation report failed (retry in %.1fs): %s", delay, error)
            return False, delay
        except Exception as error:
            self._logger.warning("[Runner] Device scan failed: %s", error)
            return False, jittered_interval(self._config.device_scan_interval_s, jitter_ratio=self._config.jitter_ratio)

    def _safety_policy(self) -> SafetyPolicy:
        verify = self._identity.extra.get("tls_verify", True) if self._identity else True
        return SafetyPolicy(
            allowed_roots=default_allowed_roots(),
            program_roots=default_program_roots(),
            trusted_paths=frozenset(preset_executables()),
            allow_configured_paths=bool(verify),
            fixed_commands=preset_commands() if self._config.is_service else None,
        )

    def _run_license_checks(self) -> tuple[int, float]:
        if self._client is None or not self._config.enable_license_checks:
            return 0, self._config.license_interval_s
        if CAPABILITY_LICENSE_CHECKS not in self._capabilities:
            return 0, jittered_interval(self._config.license_interval_s, jitter_ratio=self._config.jitter_ratio)

        now_dt = datetime.fromtimestamp(self._clock(), tz=timezone.utc)
        try:
            items, new_etag = self._client.get_license_checks(self._license_etag)
            if items is not None:
                checks, rejected = parse_checks(items)
                self._license_checks = checks
                self._license_etag = new_etag
                revisions = {item.get("key"): item.get("revision") for item in items if isinstance(item, dict)}
                for key, reason in rejected.items():
                    self._logger.warning("[Runner] License check '%s' rejected: %s", key, reason)
                    revision = revisions.get(key)
                    if (
                        KEY_PATTERN.match(key)
                        and not isinstance(revision, bool)
                        and isinstance(revision, int)
                        and revision >= 1
                    ):
                        self._queue_license_report(
                            CheckResult(
                                key,
                                revision,
                                CheckStatus.REJECTED,
                                now_dt,
                                0,
                                (),
                                "invalid_check",
                                reason[:512],
                            )
                        )
            self._license_tracker.record_success()
        except errors.AgentApiError as error:
            delay = self._license_tracker.record_failure(
                str(error),
                is_auth_error=isinstance(error, errors.Unauthenticated),
                retry_after=error.retry_after,
            )
            self._logger.warning("[Runner] License check sync failed (retry in %.1fs): %s", delay, error)
            return 0, delay

        policy = self._safety_policy()
        executed = 0
        for check in self._license_checks:
            if self._stop_event.is_set():
                break
            last = self._license_last_run.get(check.key)
            if last is not None and (now_dt - last).total_seconds() < check.interval_minutes * 60:
                continue
            if not policy.may_run(check.probe):
                continue  # the desktop app runs and reports it; a refusal from here would hide its result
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
        sequence = next_sequence(self._last_license_sequence, self._clock())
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
        self._license_outbox.put(result.check_key, str(uuid.uuid4()), body)

    def _flush_license_reports(self) -> None:
        if self._client is None:
            return
        _, outdated = self._license_outbox.flush(self._client)
        if outdated:
            self._license_etag = ""

    # ------------------------------------------------------------------ lifecycle

    def _drain(self) -> None:
        self._persist_state(state=RunnerLifecycleState.DRAINING)
        if self._client is not None and self._outbox.count() > 0:
            self._logger.info("[Runner] Draining %d pending session log(s) before exit.", self._outbox.count())
            try:
                self._outbox.flush(self._client)
            except Exception as error:
                self._logger.warning("[Runner] Final outbox drain failed: %s", error)
        if (
            self._client is not None
            and self._config.enable_activity_reporting
            and CAPABILITY_ACTIVITY in self._capabilities
        ):
            try:
                self._client.report_activity(ActivityReport(status="offline"))
            except Exception as error:
                self._logger.warning("[Runner] Final offline activity report failed: %s", error)
        self._close_client()
        self._persist_state(state=RunnerLifecycleState.STOPPED)
        self._logger.info("[Runner] Agent stopped cleanly.")

    def run_once(self) -> CycleSummary:
        """Execute a single heartbeat, state, activity, policy/device, and license cycle, then return."""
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
            state_ok = False
            activity_ok = False
            policy_ok = False
            devices_ok = False
            license_runs = 0
            if hb_ok:
                state_ok, _ = self._run_state_sync()
                activity_ok, _ = self._run_activity_sync()
                policy_ok, _ = self._run_policy_sync()
                if policy_ok:
                    devices_ok, _ = self._run_device_scan()
                if self._config.enable_license_checks:
                    license_runs, _ = self._run_license_checks()
            self._drain()
            return CycleSummary(
                enrolled=True,
                heartbeat_ok=hb_ok,
                session_logs_sent=logs_sent,
                policy_synced=policy_ok,
                license_checks_run=license_runs,
                state_reported=state_ok,
                devices_reported=devices_ok,
                activity_reported=activity_ok,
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
            next_state = now
            next_activity = now
            next_policy = now
            next_device_scan = now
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
                        next_state = now
                        next_activity = now
                        next_policy = now
                        next_device_scan = now
                        next_license = now
                        next_info = now + 3600.0

                now = self._monotonic()
                if self._client is None:
                    if now >= next_heartbeat:
                        if self.reload_identity():
                            self._probe_backend_info()
                            next_heartbeat = now
                            next_state = now
                            next_activity = now
                            next_policy = now
                            next_device_scan = now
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

                if not self._stop_event.is_set() and self._config.enable_state_reporting and now >= next_state:
                    _, delay = self._run_state_sync()
                    next_state = self._monotonic() + delay

                if not self._stop_event.is_set() and self._config.enable_activity_reporting and now >= next_activity:
                    _, delay = self._run_activity_sync()
                    next_activity = self._monotonic() + delay

                if not self._stop_event.is_set() and now >= next_policy:
                    _, delay = self._run_policy_sync()
                    next_policy = self._monotonic() + delay

                if (
                    not self._stop_event.is_set()
                    and self._config.enable_device_observations
                    and now >= next_device_scan
                ):
                    _, delay = self._run_device_scan()
                    next_device_scan = self._monotonic() + delay

                if not self._stop_event.is_set() and self._config.enable_license_checks and now >= next_license:
                    _, delay = self._run_license_checks()
                    next_license = self._monotonic() + delay

                next_due = min(next_heartbeat, next_policy, next_info)
                if self._config.enable_state_reporting:
                    next_due = min(next_due, next_state)
                if self._config.enable_activity_reporting:
                    next_due = min(next_due, next_activity)
                if self._config.enable_device_observations:
                    next_due = min(next_due, next_device_scan)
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
