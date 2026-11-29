import threading
import time
from datetime import datetime, timezone

from src.core.agent_api import (
    AgentApiClient,
    AgentIdentity,
    AgentKey,
    FileKeyStore,
    IdentityStore,
    SessionLogOutbox,
)
from src.core.licensing import PRESETS, CheckResult, CheckStatus, LicenseObservation
from src.core.runtime import (
    AgentRunner,
    RetryPolicy,
    RunnerConfig,
    RunnerLifecycleState,
    RuntimeStateStore,
    compute_clock_skew_seconds,
)
from tests.fakes import AGENT_UID, BACKEND_KEY, FakeSession


def _enrolled_store(tmp_path, *, tls_verify=True):
    store = IdentityStore(tmp_path / "agent", key_store=FileKeyStore(tmp_path / "agent" / "keys"))
    key = AgentKey.generate()
    store.save_key(AGENT_UID, key)
    store.save(
        AgentIdentity(
            agent_uid=AGENT_UID,
            backend_url="https://backend.example/api/dept_a",
            backend_key=BACKEND_KEY,
            key_storage="software",
            public_key_sha256=key.public_key_sha256,
            state="enrolled",
            agent_version="2.8.0",
            extra={"tls_verify": tls_verify},
        )
    )
    return store


def _factory(session):
    def _make(url, **kw):
        kw.pop("session", None)
        return AgentApiClient(url, session=session, **kw)

    return _make


def test_compute_clock_skew_seconds():
    server = datetime(2026, 11, 18, 7, 0, 0, tzinfo=timezone.utc)
    assert compute_clock_skew_seconds(server, now=server.timestamp() + 12.5) == 12.5
    assert compute_clock_skew_seconds(server, now=server.timestamp() - 45.0) == -45.0
    assert compute_clock_skew_seconds(None) is None


def test_runner_run_once_executes_heartbeat_outbox_policy_and_licenses(tmp_path):
    store = _enrolled_store(tmp_path)
    outbox = SessionLogOutbox(store.directory / "session_log_outbox.json")
    outbox.add(
        {
            "event_key": "evt-1",
            "login_at": "2026-11-18T06:00:00+00:00",
            "logout_at": "2026-11-18T07:00:00+00:00",
            "active_duration_seconds": 60.0,
            "remote_user": "alice",
        }
    )

    now_ts = datetime(2026, 11, 18, 7, 0, 5, tzinfo=timezone.utc).timestamp()
    session = (
        FakeSession()
        # 1. GET /agent/info
        .queue(
            200,
            {
                "data": {
                    "backend_key": BACKEND_KEY,
                    "server_time": "2026-11-18T07:00:00Z",
                    "capabilities": ["enrollment", "request_signature_v1", "heartbeat", "license_checks"],
                    "endpoints": {},
                }
            },
        )
        # 2. POST /agent/heartbeat
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-11-18T07:00:05Z"}})
        # 3. POST /agent/session-logs (outbox flush)
        .queue(201, {"data": {"id": 1, "event_key": "evt-1"}})
        # 4. GET /agent/monitoring-policy
        .queue(
            200,
            {
                "data": {
                    "generation_key": "gen-1",
                    "max_devices": 20,
                    "max_body_bytes": 65536,
                    "freshness_seconds": 120,
                    "interface_names": ["usb"],
                    "expected_devices": [],
                }
            },
            {"ETag": '"p1"'},
        )
        # 5. GET /agent/license-checks
        .queue(
            200,
            {"data": {"checks": [PRESETS["vector-license-client"]]}},
            {"ETag": '"l1"'},
        )
        # 6. POST /agent/license-checks/vector-license-client/actions/report
        .queue(201, {"data": {"result": {"value": "applied"}}})
    )

    def fake_license_runner(check, _policy):
        return CheckResult(
            check_key=check.key,
            revision=check.revision,
            status=CheckStatus.OK,
            started_at=datetime(2026, 11, 18, 7, 0, 5, tzinfo=timezone.utc),
            duration_ms=42,
            licenses=(
                LicenseObservation(
                    check_key=check.key,
                    observation_key="lic-1",
                    vendor="Vector",
                    product_code="CANoe",
                    product_name="CANoe",
                    carrier_type="computer",
                    carrier_hardware_id=None,
                    expires_at=None,
                    final_expires_at=None,
                ),
            ),
        )

    runner = AgentRunner(
        store,
        config=RunnerConfig(agent_version="2.8.0", jitter_ratio=0.0),
        client_factory=_factory(session),
        license_runner=fake_license_runner,
        clock=lambda: now_ts,
    )
    summary = runner.run_once()

    assert summary.enrolled is True
    assert summary.heartbeat_ok is True
    assert summary.session_logs_sent == 1
    assert summary.policy_synced is True
    assert summary.license_checks_run == 1
    assert summary.clock_skew_seconds == 5.0
    assert outbox.count() == 0

    persisted = RuntimeStateStore(store.directory).load()
    assert persisted is not None
    assert persisted.state == RunnerLifecycleState.STOPPED
    assert persisted.last_heartbeat_ok is True
    assert persisted.pending_session_logs == 0


def test_runner_handles_unenrolled_computer_cleanly(tmp_path):
    store = IdentityStore(tmp_path / "agent", key_store=FileKeyStore(tmp_path / "agent" / "keys"))
    runner = AgentRunner(store, config=RunnerConfig(agent_version="2.8.0"))
    summary = runner.run_once()
    assert summary.enrolled is False
    assert summary.heartbeat_ok is False


def test_runner_trips_auth_rejected_state_on_repeated_401(tmp_path):
    store = _enrolled_store(tmp_path)
    session = FakeSession()
    for _ in range(3):
        session.queue(401, {"error": {"code": "revoked", "message": "Agent revoked"}})
        session.queue(
            200,
            {
                "data": {
                    "backend_key": BACKEND_KEY,
                    "server_time": "2026-11-18T07:00:00Z",
                    "capabilities": ["enrollment", "request_signature_v1", "heartbeat"],
                    "endpoints": {},
                }
            },
        )

    runner = AgentRunner(
        store,
        config=RunnerConfig(
            agent_version="2.8.0",
            jitter_ratio=0.0,
            retry_policy=RetryPolicy(base_s=2.0, jitter_ratio=0.0, auth_backoff_s=240.0),
        ),
        client_factory=_factory(session),
    )
    assert runner.reload_identity() is True
    ok1, delay1, _, _ = runner._run_heartbeat()
    ok2, delay2, _, _ = runner._run_heartbeat()
    ok3, delay3, _, _ = runner._run_heartbeat()

    assert (ok1, ok2, ok3) == (False, False, False)
    assert delay1 == 2.0 and delay2 == 4.0 and delay3 == 240.0
    assert runner.state.state == RunnerLifecycleState.AUTH_REJECTED
    assert runner.state.consecutive_heartbeat_failures == 3


def test_runner_run_forever_exits_promptly_on_request_stop(tmp_path):
    store = _enrolled_store(tmp_path)
    session = (
        FakeSession()
        .queue(
            200,
            {
                "data": {
                    "backend_key": BACKEND_KEY,
                    "server_time": "2026-11-18T07:00:00Z",
                    "capabilities": ["enrollment", "request_signature_v1", "heartbeat"],
                    "endpoints": {},
                }
            },
        )
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-11-18T07:00:05Z"}})
        .queue(
            200,
            {
                "data": {
                    "generation_key": "gen-1",
                    "max_devices": 10,
                    "max_body_bytes": 65536,
                    "freshness_seconds": 120,
                    "interface_names": [],
                    "expected_devices": [],
                }
            },
        )
    )
    runner = AgentRunner(
        store,
        config=RunnerConfig(
            heartbeat_interval_s=60.0,
            policy_interval_s=120.0,
            enable_license_checks=False,
            agent_version="2.8.0",
        ),
        client_factory=_factory(session),
    )

    def _stop_soon():
        time.sleep(0.15)
        runner.request_stop("test stop")

    stopper = threading.Thread(target=_stop_soon, daemon=True)
    stopper.start()
    started = time.monotonic()
    rc = runner.run_forever(install_signals=False)
    elapsed = time.monotonic() - started

    assert rc == 0
    assert elapsed < 2.0
    assert runner.state.state == RunnerLifecycleState.STOPPED
