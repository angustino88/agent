"""Tests for new agent API methods, LicenseReportOutbox persistence, storage quota upload,
headless runner reporting loops, and graceful shutdown hooks."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

from src.core.agent_api import (
    AgentApiClient,
    AgentIdentity,
    AgentKey,
    FileKeyStore,
    IdentityStore,
    LicenseReportOutbox,
)
from src.core.licensing import CheckResult, CheckStatus
from src.core.monitoring import HardwareId, ObservedDevice
from src.core.runtime import AgentRunner, RunnerConfig
from tests.fakes import AGENT_UID, BACKEND_KEY, FakeSession


def _enrolled_client(session: FakeSession) -> AgentApiClient:
    key = AgentKey.generate()
    identity = AgentIdentity(
        agent_uid=AGENT_UID,
        backend_url="https://backend.example/api/dept_a",
        backend_key=BACKEND_KEY,
        key_storage="software",
        public_key_sha256=key.public_key_sha256,
        state="enrolled",
        agent_version="2.9.0",
    )
    return AgentApiClient(identity.backend_url, identity=identity, key=key, session=session)


def _enrolled_store(tmp_path):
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
            agent_version="2.9.0",
        )
    )
    return store


def test_client_heartbeat_sends_agent_version_and_reports_state_and_quotas():
    session = (
        FakeSession()
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-11-30T10:00:00Z"}})
        .queue(200, {"data": {"ip_address": "10.0.0.5", "os_name": "Ubuntu"}})
        .queue(200, {"data": {"recorded": 1, "duplicates": 0, "measured_at": "2026-11-30T10:00:00Z"}})
    )
    client = _enrolled_client(session)

    hb = client.heartbeat(agent_version="2.9.0")
    assert hb.status == "ok"
    assert json.loads(session.sent[0].body) == {"agent_version": "2.9.0"}

    client.report_computing_profile(
        {"os_name": "Ubuntu", "ip_address": "10.0.0.5", "disk_usage": [], "system_info": {}}
    )
    assert session.sent[1].method == "PATCH"
    assert session.sent[1].url.endswith("/agent/equipment/computing-profile")

    client.report_storage_quotas(
        {
            "measured_at": "2026-11-30T10:00:00Z",
            "measurements": [{"account_identifier": "alice", "used_gibibytes": "5.000", "quota_gibibytes": "15.000"}],
        }
    )
    assert session.sent[2].method == "POST"
    assert session.sent[2].url.endswith("/agent/storage-quotas")


def test_license_report_outbox_survives_restart_and_handles_outdated_revision(tmp_path):
    path = tmp_path / "license_report_outbox.json"
    outbox1 = LicenseReportOutbox(path)
    outbox1.put("vector-license-client", "11111111-1111-1111-1111-111111111111", {"revision": 1, "status": "ok"})
    assert outbox1.count() == 1

    # Simulate process restart with a fresh outbox reading the same file
    outbox2 = LicenseReportOutbox(path)
    assert outbox2.count() == 1

    # Retryable 503 keeps entry on disk
    session_fail = FakeSession().queue(503, {"error": {"code": "unavailable", "message": "down"}})
    ok, outdated = outbox2.flush(_enrolled_client(session_fail))
    assert ok is False and outdated is False
    assert outbox2.count() == 1

    # Outdated revision ack clears entry and signals outdated=True
    session_ok = FakeSession().queue(200, {"data": {"result": {"value": "outdated_revision"}}})
    ok, outdated = outbox2.flush(_enrolled_client(session_ok))
    assert ok is True and outdated is True
    assert outbox2.count() == 0
    assert session_ok.sent[0].headers["Idempotency-Key"] == "11111111-1111-1111-1111-111111111111"


def test_headless_runner_reports_state_activity_devices_and_rejected_license_checks(tmp_path):
    store = _enrolled_store(tmp_path)
    now_ts = datetime(2026, 11, 30, 10, 0, 5, tzinfo=timezone.utc).timestamp()

    expected_pnp = r"USB\VID_1248&PID_1073\007113-585343"
    session = (
        FakeSession()
        # 1. GET /agent/info
        .queue(
            200,
            {
                "data": {
                    "backend_key": BACKEND_KEY,
                    "server_time": "2026-11-30T10:00:05Z",
                    "capabilities": [
                        "enrollment",
                        "request_signature_v1",
                        "heartbeat",
                        "computing_profile",
                        "activity",
                        "device_observations",
                        "license_checks",
                    ],
                    "endpoints": {},
                }
            },
        )
        # 2. POST /agent/heartbeat
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-11-30T10:00:05Z"}})
        # 3. PATCH /agent/equipment/computing-profile
        .queue(200, {"data": {"os_name": "Linux", "ip_address": "10.0.0.10"}})
        # 4. PATCH /agent/equipment/activity (free)
        .queue(200, {"data": {"status": {"value": "free"}}})
        # 5. GET /agent/monitoring-policy
        .queue(
            200,
            {
                "data": {
                    "generation_key": "11111111-1111-1111-1111-111111111111",
                    "max_devices": 20,
                    "max_body_bytes": 65536,
                    "freshness_seconds": 120,
                    "interface_names": ["USB"],
                    "expected_devices": [
                        {
                            "equipment_uid": "22222222-2222-2222-2222-222222222222",
                            "name": "VN1640A",
                            "hardware_ids": [{"kind": "pnp_id", "value": expected_pnp}],
                        }
                    ],
                }
            },
            {"ETag": '"p1"'},
        )
        # 6. POST /agent/device-observations/actions/report
        .queue(
            200,
            {
                "data": {
                    "batch_key": "33333333-3333-3333-3333-333333333333",
                    "sequence": 1,
                    "disposition": {"value": "applied"},
                    "received_at": "2026-11-30T10:00:05Z",
                }
            },
        )
        # 7. GET /agent/license-checks (one malformed/rejected check)
        .queue(
            200,
            {
                "data": {
                    "checks": [
                        {
                            "key": "bad-check",
                            "revision": 3,
                            "name": "Bad Check",
                            "vendor": "Vendor",
                            "interval_minutes": 60,
                            "probe": {"kind": "unsupported_probe"},
                            "extract": {},
                            "carrier": {},
                        }
                    ]
                }
            },
            {"ETag": '"l1"'},
        )
        # 8. POST /agent/license-checks/bad-check/actions/report (rejected status)
        .queue(201, {"data": {"result": {"value": "recorded"}}})
        # 9. PATCH /agent/equipment/activity (offline during _drain)
        .queue(200, {"data": {"status": {"value": "offline"}}})
    )

    def _factory(url, **kw):
        kw.pop("session", None)
        return AgentApiClient(url, session=session, **kw)

    scanned_device = ObservedDevice(
        observation_key=f"pnp:{expected_pnp}",
        interface_name="USB",
        name="VN1640A",
        hardware_ids=(HardwareId.pnp(expected_pnp),),
    )

    runner = AgentRunner(
        store,
        config=RunnerConfig(agent_version="2.9.0", jitter_ratio=0.0),
        client_factory=_factory,
        license_runner=lambda c, _p: CheckResult(c.key, c.revision, CheckStatus.OK, datetime.now(timezone.utc), 1, ()),
        state_collector=lambda: {"os_name": "Linux", "ip_address": "10.0.0.10", "disk_usage": [], "system_info": {}},
        device_scanner=lambda: {scanned_device.observation_key: scanned_device},
        clock=lambda: now_ts,
    )
    summary = runner.run_once()

    assert summary.enrolled is True
    assert summary.heartbeat_ok is True
    assert summary.state_reported is True
    assert summary.activity_reported is True
    assert summary.policy_synced is True
    assert summary.devices_reported is True

    # Verify exact sequence of calls
    paths = [(req.method, req.url.split("/api/dept_a", 1)[-1]) for req in session.sent]
    assert paths == [
        ("GET", "/agent/info"),
        ("POST", "/agent/heartbeat"),
        ("PATCH", "/agent/equipment/computing-profile"),
        ("PATCH", "/agent/equipment/activity"),
        ("GET", "/agent/monitoring-policy"),
        ("POST", "/agent/device-observations/actions/report"),
        ("GET", "/agent/license-checks"),
        ("POST", "/agent/license-checks/bad-check/actions/report"),
        ("PATCH", "/agent/equipment/activity"),
    ]
    assert json.loads(session.sent[1].body) == {"agent_version": "2.9.0"}
    assert json.loads(session.sent[3].body) == {"status": "free"}
    obs_body = json.loads(session.sent[5].body)
    assert len(obs_body["devices"]) == 1
    assert obs_body["devices"][0]["hardware_ids"][0]["value"] == expected_pnp
    rejected_body = json.loads(session.sent[7].body)
    assert rejected_body["status"] == "rejected"
    assert rejected_body["error"]["code"] == "invalid_check"
    assert json.loads(session.sent[8].body) == {"status": "offline"}


def test_storage_quota_monitor_uploads_to_backend_and_writes_local_report(tmp_path):
    from src.app.controller.monitoring.storage_quota_monitor import StorageQuotaMonitor

    sharing_root = tmp_path / "share"
    (sharing_root / "users" / "alice").mkdir(parents=True)
    (sharing_root / "users" / "alice" / "data.bin").write_bytes(b"x" * 1024)
    usage_file = tmp_path / "user_storage.json"

    uploaded: list = []
    fake_backend = SimpleNamespace(
        report_storage_quotas=lambda measured_at, items: uploaded.append((measured_at, items)) or True
    )
    monitor = StorageQuotaMonitor(
        str(sharing_root),
        str(usage_file),
        default_quota_gb=15.0,
        user_quotas_gb={"alice": 20.0},
        backend_model=fake_backend,
    )
    monitor.run()

    assert usage_file.exists()
    assert (sharing_root / ".system" / "quota" / "quota_report.json").exists()
    assert len(uploaded) == 1
    measured_at, items = uploaded[0]
    assert measured_at.tzinfo is not None
    assert items == [{"account_identifier": "alice", "used_gibibytes": "0.000", "quota_gibibytes": "20.000"}]


def test_activity_ctrl_teardown_reports_offline_and_remote_session_ctrl_ends_session():
    from src.app.controller.activity.activity_ctrl import ActivityCtrl
    from src.app.controller.remote_session.remote_session_ctrl import RemoteSessionCtrl
    from src.app.model.types.activity_status import ActivityStatus
    from src.mvc.lifecycle import State

    reported = []
    act = ActivityCtrl()
    act._backend_model = SimpleNamespace(
        is_enrolled=True,
        report_activity=lambda status, session: reported.append((status, session)) or True,
    )
    act._logger = SimpleNamespace(warning=lambda *a, **k: None)
    act._state = State.RUNNING
    act.teardown()
    assert reported == [(ActivityStatus.OFFLINE, None)]

    ended = []
    rsc = RemoteSessionCtrl()
    rsc._session = object()
    rsc._logger = SimpleNamespace(warning=lambda *a, **k: None)
    rsc._state = State.RUNNING
    rsc.end_session = lambda: ended.append(True)
    rsc.teardown()
    assert ended == [True]
