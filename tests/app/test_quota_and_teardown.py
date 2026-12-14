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


def test_unavailable_sharing_root_does_not_abort_monitor_initialization(tmp_path):
    from src.app.controller.monitoring.storage_quota_monitor import StorageQuotaMonitor

    sharing_root = tmp_path / "share"
    sharing_root.touch()
    usage_file = tmp_path / "user_storage.json"
    monitor = StorageQuotaMonitor(str(sharing_root), str(usage_file))
    errors = []
    monitor.exception.connect(errors.append)

    monitor.run()
    assert isinstance(errors[0], OSError)
    assert not usage_file.exists()

    sharing_root.unlink()
    monitor.run()
    assert usage_file.exists()
    assert len(errors) == 1


def test_polling_worker_stops_during_its_interval():
    from threading import Event

    from PySide6.QtTest import QTest

    from src.mvc.base_thread import BaseThread

    polled = Event()

    class PollingThread(BaseThread):
        def run_user(self):
            polled.set()

    thread = PollingThread(loop=True, interval=2)
    thread.start()
    try:
        assert polled.wait(timeout=2)
        QTest.qWait(50)
        thread.kill()
        assert thread.wait(750)
    finally:
        thread.kill()
        thread.wait(3000)


def test_stopping_a_paused_worker_skips_its_next_poll():
    from threading import Event

    from PySide6.QtTest import QTest

    from src.mvc.base_thread import BaseThread

    polled = Event()

    class PollingThread(BaseThread):
        def run_user(self):
            polled.set()

    thread = PollingThread(loop=True, interval=2)
    thread.pause()
    thread.start()
    try:
        for _ in range(50):
            if thread.has_started():
                break
            QTest.qWait(20)
        assert thread.has_started()
        assert thread.has_paused()
        thread.kill()
        assert thread.wait(750)
        assert not polled.is_set()
    finally:
        thread.kill()
        thread.wait(3000)
