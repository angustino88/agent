"""Department backend (Lab Mango): the signed agent API ``/agent/...``.

The agent authenticates with the identity created by ``LabMango enroll`` (agent UID + Ed25519 key);
there is no shared API key. This model owns that identity and every backend call the app makes:
heartbeat, live activity, remote session logs, bookings and device observations.
"""

from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

from src.app.model.config.task_schedule_config import TaskScheduleConfig
from src.app.model.types.activity_status import ActivityStatus
from src.app.model.types.booking import Booking, BookingRefused, BookingStatus
from src.app.model.types.remote_session import RemoteSession
from src.core.agent_api import (
    ActivityReport,
    AgentApiClient,
    AgentIdentity,
    BookingResult,
    DesktopIdentityStore,
    LicenseReportOutbox,
    SessionLogOutbox,
    load_credentials,
)
from src.core.agent_api import errors as agent_errors
from src.core.agent_api.client import CAPABILITY_COMPUTING_PROFILE, CAPABILITY_STORAGE_QUOTAS
from src.core.licensing import CheckResult, result_body
from src.core.monitoring import DeviceObservationReporter
from src.core.sequence import next_sequence
from src.core.runtime import FailureTracker, RunnerLifecycleState, RuntimeStateStore
from src.mvc.base_model import BaseModel
from src.mvc.task_schedule import task

MAX_LICENSE_REPORT_BYTES = 262_144


class BackendModel(BaseModel):
    def __init__(self):
        super().__init__()
        self._store: Optional[DesktopIdentityStore] = None
        self._client: Optional[AgentApiClient] = None
        self._session_logs: Optional[SessionLogOutbox] = None
        self._license_outbox: Optional[LicenseReportOutbox] = None
        self._state_store: Optional[RuntimeStateStore] = None
        self._heartbeat_tracker = FailureTracker()
        self._heartbeat_not_before = 0.0
        self._lock = threading.Lock()
        self._capabilities: tuple[str, ...] = ()
        self._capabilities_read_at = 0.0
        self._license_checks_etag = ""
        self._last_license_sequence = 0
        self._last_heartbeat_ok: Optional[bool] = None
        self._last_heartbeat_at: Optional[datetime] = None
        self._operator_cache: dict[str, tuple[float, Optional[bool]]] = {}  # username -> (read at, answer)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._app_settings = self.model.config_model.app_settings
        self._logger = self.model.logging_model.system_logger
        debug = self.model.config_model.app_config_dynamic.app_debug_enabled

        self._store = DesktopIdentityStore(self._app_config.AGENT_DIR)
        self._state_store = RuntimeStateStore(self._app_config.AGENT_DIR)
        self._client = AgentApiClient(
            "", timeout=5, verify=self._app_settings.tls_verify, logger=self._logger if debug else None
        )
        self._session_logs = SessionLogOutbox(self._app_config.SESSION_LOG_OUTBOX_FILE, logger=self._logger)
        self._license_outbox = LicenseReportOutbox(
            os.path.join(self._app_config.AGENT_DIR, "license_report_outbox.json"),
            logger=self._logger,
        )
        self.reload_identity()
        self._update_runtime_state(
            mode="desktop",
            state=RunnerLifecycleState.STARTING if self.is_enrolled else RunnerLifecycleState.NOT_ENROLLED,
            pid=os.getpid(),
            agent_version=str(self._app_config.APP_VERSION),
            started_at=datetime.now(timezone.utc).isoformat(),
        )

    def teardown(self) -> None:
        self._update_runtime_state(state=RunnerLifecycleState.STOPPED)
        if self._client is not None:
            self._client.close()
        super().teardown()

    def _update_runtime_state(self, **changes) -> None:
        if self._state_store is None:
            return
        try:
            if self._session_logs is not None:
                changes.setdefault("pending_session_logs", self._session_logs.count())
            self._state_store.update(**changes)
        except Exception:
            pass

    def set_debug_logging(self, enabled: bool) -> None:
        if self._client is not None:
            self._client.set_logger(self._logger if enabled else None)

    # ------------------------------------------------------------------ identity

    @property
    def client(self) -> AgentApiClient:
        return self._client

    @property
    def identity(self) -> Optional[AgentIdentity]:
        return self._client.identity if self._client else None

    @property
    def is_enrolled(self) -> bool:
        return bool(self._client and self._client.is_enrolled)

    @property
    def is_identity_managed(self) -> bool:
        """Whether an administrator gave the app its identity, so that no user can have planted it."""
        return bool(self._store is not None and self._store.is_managed)

    @property
    def backend_url(self) -> str:
        return self.identity.backend_url if self.identity else ""

    @property
    def frontend_url(self) -> str:
        return self._app_settings.frontend_url

    @property
    def last_heartbeat_ok(self) -> Optional[bool]:
        return self._last_heartbeat_ok

    @property
    def last_heartbeat_at(self) -> Optional[datetime]:
        return self._last_heartbeat_at

    def _set_heartbeat_result(self, online: bool | None, *, identity_changed: bool = False) -> None:
        if identity_changed:
            self._last_heartbeat_at = None
        # Every successful heartbeat refreshes the dashboard timestamp.
        self.set_field("_last_heartbeat_ok", online, event="backend:connection", force=identity_changed or online is True)

    def reload_identity(self) -> bool:
        """(Re)load the enrolled identity and key from disk; returns True when usable."""
        with self._lock:
            previous = self.identity
            self._capabilities = ()
            self._capabilities_read_at = 0.0
            self._license_checks_etag = ""
            self._heartbeat_tracker.record_success()
            self._heartbeat_not_before = 0.0

            identity, key = load_credentials(self._store)
            if identity is None or not identity.is_enrolled:
                self._client.set_credentials(None, None)
                if previous is not None:
                    self._set_heartbeat_result(None, identity_changed=True)
                self._logger.warning("[Backend] Not enrolled. Run `LabMango enroll --url ... --agent-uid ...`.")
                return False
            if key is None:
                self._client.set_credentials(None, None)
                if previous is not None:
                    self._set_heartbeat_result(None, identity_changed=True)
                self._logger.error(f"[Backend] Key of agent {identity.agent_uid} is missing; enroll again.")
                return False
            if previous is not None and previous.agent_uid != identity.agent_uid and self._license_outbox is not None:
                self._license_outbox.clear()
            self._client.base_url = identity.backend_url
            self._client.verify = self._app_settings.tls_verify
            if self._client.verify is True and self._store.is_managed:
                self._client.verify = identity.extra.get("tls_verify") or True  # the administrator's CA bundle
            self._client.set_credentials(identity, key)
            if previous != identity:
                self._set_heartbeat_result(None, identity_changed=True)
            self._logger.info(f"[Backend] Agent {identity.agent_uid} on {identity.backend_key}.")
            return True

    def _reload_changed_key(self) -> bool:
        """The computer was enrolled again, or got a new app key, while the app runs."""
        _, key = load_credentials(self._store)
        if key is None or self.identity is None or key.public_key_sha256 == self.identity.public_key_sha256:
            return False
        return self.reload_identity()

    def _enrolled_client(self) -> AgentApiClient:
        if not self.is_enrolled and not self.reload_identity():
            raise agent_errors.NotEnrolled(
                "This computer is not enrolled with Lab Mango. Ask an administrator to enroll it."
            )
        return self._client

    # ------------------------------------------------------------------ health

    def check_alive(self) -> bool:
        if not self.backend_url:
            return False
        try:
            self._client.get_info()
            return True
        except agent_errors.AgentApiError:
            return False

    def check_frontend_alive(self) -> bool:
        if not self.frontend_url:
            return False
        try:
            resp = requests.get(self.frontend_url, verify=self._app_settings.tls_verify, timeout=3)
            return 200 <= resp.status_code < 400
        except requests.RequestException:
            return False

    @task(schedule=TaskScheduleConfig.AGENT_HEARTBEAT, heavy=True)
    def send_heartbeat(self) -> bool:
        """Liveness for operators, respecting backoff / Retry-After, then deliver queued session logs."""
        now_mono = time.monotonic()
        if now_mono < self._heartbeat_not_before:
            return False
        if not self.is_enrolled and not self.reload_identity():
            self._set_heartbeat_result(False)
            self._update_runtime_state(state=RunnerLifecycleState.NOT_ENROLLED, last_heartbeat_ok=False)
            return False
        try:
            try:
                self._client.heartbeat(agent_version=str(self._app_config.APP_VERSION))
            except agent_errors.Unauthenticated:
                if not self._reload_changed_key():
                    raise
                self._client.heartbeat(agent_version=str(self._app_config.APP_VERSION))
        except agent_errors.Unauthenticated as e:
            self._set_heartbeat_result(False)
            delay = self._heartbeat_tracker.record_failure(str(e), is_auth_error=True)
            self._heartbeat_not_before = time.monotonic() + delay
            lifecycle = (
                RunnerLifecycleState.AUTH_REJECTED
                if self._heartbeat_tracker.is_auth_tripped
                else RunnerLifecycleState.DEGRADED
            )
            self._logger.error(
                f"[Backend] Heartbeat rejected (agent revoked, or clock off by > 5 min; retry in {delay:.0f}s): {e}"
            )
            self._update_runtime_state(
                state=lifecycle,
                last_heartbeat_ok=False,
                last_heartbeat_error=str(e)[:300],
                consecutive_heartbeat_failures=self._heartbeat_tracker.consecutive_failures,
            )
            return False
        except agent_errors.AgentApiError as e:
            self._set_heartbeat_result(False)
            delay = self._heartbeat_tracker.record_failure(str(e), retry_after=e.retry_after)
            self._heartbeat_not_before = time.monotonic() + delay
            self._logger.warning(f"[Backend] Heartbeat failed (retry in {delay:.0f}s): {e}")
            self._update_runtime_state(
                state=RunnerLifecycleState.DEGRADED,
                last_heartbeat_ok=False,
                last_heartbeat_error=str(e)[:300],
                consecutive_heartbeat_failures=self._heartbeat_tracker.consecutive_failures,
            )
            return False
        self._heartbeat_tracker.record_success()
        self._heartbeat_not_before = 0.0
        self._last_heartbeat_at = datetime.now()
        self._set_heartbeat_result(True)
        self.flush_session_logs()
        self.flush_license_reports()
        self._update_runtime_state(
            state=RunnerLifecycleState.RUNNING,
            last_heartbeat_at=datetime.now(timezone.utc).isoformat(),
            last_heartbeat_ok=True,
            last_heartbeat_error=None,
            consecutive_heartbeat_failures=0,
        )
        return True

    # ------------------------------------------------------------------ state, activity & storage quotas

    def report_computing_profile(self, profile: dict) -> bool:
        """``PATCH /agent/equipment/computing-profile``: report OS, IP, disk usage and system info."""
        if not self.is_enrolled or not self.supports(CAPABILITY_COMPUTING_PROFILE):
            return False
        try:
            self._enrolled_client().report_computing_profile(profile)
            return True
        except agent_errors.AgentApiError as e:
            if e.code == agent_errors.REPORTED_BY_SERVICE:
                return True
            self._logger.warning(f"[Backend] Computing profile report failed: {e}")
            return False

    def report_storage_quotas(self, measured_at: datetime, measurements: list[dict]) -> bool:
        """``POST /agent/storage-quotas``: upload per-user shared-drive storage measurements."""
        if not self.is_enrolled or not self.supports(CAPABILITY_STORAGE_QUOTAS):
            return False
        body = {
            "measured_at": _aware_iso(measured_at),
            "measurements": measurements,
        }
        try:
            self._enrolled_client().report_storage_quotas(body)
            return True
        except agent_errors.AgentApiError as e:
            self._logger.warning(f"[Backend] Storage quota report failed: {e}")
            return False

    def report_activity(self, status: ActivityStatus, session: Optional[RemoteSession]) -> bool:
        """``PATCH /agent/equipment/activity``. The backend derives inactive/offline times itself."""
        report = ActivityReport(
            status=status.value,
            booking_code=(session.booking_code or "") if session else "",
            remote_user=session.remote_user.lower() if session else "",
            remote_user_display_name=session.remote_user_display_name if session else "",
            remote_computer=session.remote_computer if session else "",
            remote_ip=_ip_or_none(session.remote_ip) or "" if session else "",
        )
        try:
            self._enrolled_client().report_activity(report)
            return True
        except agent_errors.AgentApiError as e:
            self._logger.warning(f"[Backend] Activity report failed: {e}")
            return False

    def queue_session_log(
        self, session: RemoteSession, login_at: datetime, logout_at: datetime, active_seconds: float
    ) -> str:
        """Persist a finished session for delivery (``POST /agent/session-logs``); returns its event key."""
        event_key = str(uuid.uuid4())
        aware_login = _as_aware(login_at)
        aware_logout = _as_aware(logout_at)
        if aware_logout <= aware_login:
            aware_logout = aware_login + timedelta(milliseconds=1)
        wall_seconds = (aware_logout - aware_login).total_seconds()
        clamped_active = min(wall_seconds, max(0.0, float(active_seconds)))
        remote_user = (session.remote_user or "").strip() or "-"
        booking_code = (session.booking_code or "").strip()[:64] or None
        self._session_logs.add(
            {
                "event_key": event_key,
                "login_at": aware_login.isoformat(),
                "logout_at": aware_logout.isoformat(),
                "active_duration_seconds": clamped_active,
                "remote_user": remote_user[:255],
                "remote_ip": _ip_or_none(session.remote_ip),
                "remote_host": (session.remote_computer or "")[:255] or None,
                "booking_code": booking_code,
                "agent_version": str(self._app_config.APP_VERSION)[:64],
            }
        )
        return event_key

    def flush_session_logs(self) -> int:
        return self._session_logs.flush(self._client) if self.is_enrolled else 0

    # ------------------------------------------------------------------ bookings

    def validate_booking(self, booking_code: str) -> Booking:
        """Read-only eligibility check (does not check in).

        Raises :class:`BookingRefused` when the code cannot be used on this computer now, with the
        backend's reason (``not_found``, ``wrong_computer``, ``not_started``, ...) when it gives one.
        """
        result = self._enrolled_client().validate_booking(booking_code)
        if not result.ok:
            raise _refused(result)
        return _booking(result, BookingStatus.RESERVED)

    def get_running_booking(self, booking_code: str) -> Optional[Booking]:
        """The booking while it is still running here; ``None`` once completed, cancelled or ended."""
        result = self._enrolled_client().validate_booking(booking_code)
        return _booking(result, BookingStatus.IN_PROGRESS) if result.ok else None

    def check_in_booking(self, booking_code: str) -> Booking:
        """Start (or resume) the booking for this login; safe to repeat."""
        result = self._enrolled_client().check_in_booking(booking_code)
        if not result.ok:
            raise _refused(result)
        return _booking(result, BookingStatus.IN_PROGRESS)

    def complete_booking(self, booking_code: str) -> None:
        if not self._enrolled_client().complete_booking(booking_code).ok:
            raise RuntimeError("Booking could not be ended (it may already be finished)")

    def extend_booking(self, booking_code: str, ends_at: datetime) -> Booking:
        """Move the end of a running booking. Raises ValueError with a readable reason."""
        try:
            result = self._enrolled_client().extend_booking(booking_code, _aware_iso(ends_at))
        except agent_errors.BookingExtensionRejected as e:
            raise ValueError(_extension_reason(e)) from e
        if not result.ok:
            raise RuntimeError("Booking could not be extended (no running booking on this computer)")
        return _booking(result, BookingStatus.IN_PROGRESS)

    # ------------------------------------------------------------------ people

    OPERATOR_TTL_S = 300

    def lab_operator_status(self, username: str) -> Optional[bool]:
        """Whether Lab Mango says ``username`` is a lab operator (coordinator or administrator).

        ``None`` when the backend cannot answer: not enrolled, unreachable, too old (no ``user_access``
        capability) or no Lab Mango account has this username. The caller then decides from the local
        list. Answers are cached for ``OPERATOR_TTL_S`` so role changes reach this computer within minutes.
        This only enables screens on this computer; the backend checks permissions itself.
        """
        name = (username or "").strip().lower()
        if not name or not self.is_enrolled:
            return None
        with self._lock:
            cached = self._operator_cache.get(name)
        if cached is not None and time.monotonic() - cached[0] < self.OPERATOR_TTL_S:
            return cached[1]
        if not self.supports("user_access"):
            return None
        try:
            access = self._enrolled_client().check_user_access(name)
        except agent_errors.AgentApiError as e:
            self._logger.warning(f"[Backend] operator check failed for {name}: {e}")
            return cached[1] if cached is not None else None
        answer = access.is_lab_operator if access.is_known else None
        with self._lock:
            self._operator_cache[name] = (time.monotonic(), answer)
        return answer

    # ------------------------------------------------------------------ capabilities

    CAPABILITIES_TTL_S = 3600

    def supports(self, capability: str) -> bool:
        """Whether this backend serves a capability (``GET /agent/info``, cached for an hour)."""
        with self._lock:
            stale = time.monotonic() - self._capabilities_read_at > self.CAPABILITIES_TTL_S or not self._capabilities
            cached = self._capabilities
        if stale:
            try:
                fresh = self._client.get_info().capabilities
                with self._lock:
                    self._capabilities = fresh
                    self._capabilities_read_at = time.monotonic()
                    cached = fresh
            except agent_errors.AgentApiError:
                return capability in cached
        return capability in cached

    # ------------------------------------------------------------------ license checks

    def fetch_license_checks(self) -> Optional[list]:
        """Raw check configurations for this computer, ``None`` when unchanged since the last fetch."""
        with self._lock:
            etag = self._license_checks_etag
        items, new_etag = self._enrolled_client().get_license_checks(etag)
        with self._lock:
            self._license_checks_etag = new_etag
        return items

    def report_license_check(self, result: CheckResult) -> bool:
        """Persist one check run to the license outbox and deliver it; retried on the next call."""
        with self._lock:
            sequence = next_sequence(self._last_license_sequence, time.time())
            self._last_license_sequence = sequence
        body = result_body(result, sequence=sequence)
        encoded_len = len(json.dumps(body, separators=(",", ":")).encode("utf-8"))
        if encoded_len > MAX_LICENSE_REPORT_BYTES:
            self._logger.warning(
                f"[Licenses] Report for {result.check_key} exceeds {MAX_LICENSE_REPORT_BYTES} bytes "
                f"({encoded_len} bytes); not sent"
            )
            return False
        if self._license_outbox is not None:
            self._license_outbox.put(result.check_key, str(uuid.uuid4()), body)
        return self.flush_license_reports()

    def flush_license_reports(self) -> bool:
        if not self.is_enrolled or self._license_outbox is None:
            return False
        ok, outdated = self._license_outbox.flush(self._client)
        if outdated:
            with self._lock:
                self._license_checks_etag = ""
        return ok

    # ------------------------------------------------------------------ device monitoring

    def device_observation_reporter(self, collector_key: str) -> DeviceObservationReporter:
        return DeviceObservationReporter(
            self._client,
            os.path.join(self._app_config.AGENT_DIR, f"observations_{collector_key}.json"),
            collector_key=collector_key,
            logger=self._logger,
        )


# ---------------------------------------------------------------------- helpers


def _booking(result: BookingResult, status: BookingStatus) -> Booking:
    return Booking(
        booking_code=result.booking_code,
        booked_for=(result.booked_for or "").lower(),
        starts_at=_local_minutes(result.starts_at),
        ends_at=_local_minutes(result.ends_at),
        status=status,
    )


def _refused(result: BookingResult) -> BookingRefused:
    return BookingRefused(
        code=result.refusal_code,
        message=result.refusal_message,
        starts_at=_local_minutes(result.starts_at),
        ends_at=_local_minutes(result.ends_at),
    )


def _as_aware(value: datetime) -> datetime:
    """Naive datetimes are local wall-clock time; convert to timezone-aware."""
    return value.astimezone() if value.tzinfo is None else value


def _aware_iso(value: datetime) -> str:
    """Naive datetimes are local wall-clock time; send them with their UTC offset."""
    return _as_aware(value).isoformat()


def _local_minutes(value: Optional[datetime]) -> Optional[datetime]:
    """Backend times → naive local time (the UI and session timer work in local time)."""
    if value is None:
        return None
    return value.astimezone().replace(tzinfo=None, second=0, microsecond=0)


def _ip_or_none(value: Optional[str]) -> Optional[str]:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


_EXTENSION_REASONS = {
    "already_ended": "The booking has already ended.",
    "not_later": "The new end time must be later than the current end.",
    "too_short": "Extend by at least 10 minutes.",
    "needs_approval": "Bookings longer than 4 hours need approval in the web app.",
    "bench_not_in_service": "The bench is not in service.",
    "bench_not_free": "Another booking starts on this bench before that time.",
    "bench_unavailable": "The bench is unavailable during the requested time (scheduled downtime).",
}


def _extension_reason(error: agent_errors.BookingExtensionRejected) -> str:
    message = _EXTENSION_REASONS.get(error.reason, str(error.args[0]))
    limit = _local_minutes(error.limit_at)
    return f"{message}\nLimit: {limit:%Y-%m-%d %H:%M}" if limit else message
