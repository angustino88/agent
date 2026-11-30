"""Desktop controller tests for storage quota upload and clean shutdown teardown."""

from __future__ import annotations

from types import SimpleNamespace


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
