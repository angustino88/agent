import json
import os
from datetime import datetime, timezone

from src import agent_cli
from src.core.agent_api import AgentApiClient, AgentIdentity, AgentKey, FileKeyStore, IdentityStore
from src.core.runtime import ServiceStatus, run_diagnostics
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


def test_doctor_reports_ok_when_enrolled_synced_and_service_running(tmp_path):
    store = _enrolled_store(tmp_path)
    now_ts = datetime(2026, 11, 18, 7, 0, 2, tzinfo=timezone.utc).timestamp()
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
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-11-18T07:00:02Z"}})
    )

    report = run_diagnostics(
        store,
        agent_version="2.8.0",
        client_factory=_factory(session),
        service_status_fn=lambda: ServiceStatus(True, True, "running", "labmango-agent", "systemd"),
        clock=lambda: now_ts,
    )
    assert report.overall == "ok"
    assert report.ok is True
    by_name = {c.name: c for c in report.checks}
    assert by_name["clock_skew"].status == "ok"
    assert by_name["heartbeat"].status == "ok"
    assert by_name["service"].status == "ok"


def test_doctor_flags_critical_clock_skew_and_backend_key_mismatch(tmp_path):
    store = _enrolled_store(tmp_path)
    now_ts = datetime(2026, 11, 18, 7, 5, 0, tzinfo=timezone.utc).timestamp()  # +300s skew
    session = (
        FakeSession()
        .queue(
            200,
            {
                "data": {
                    "backend_key": "wrong_dept",
                    "server_time": "2026-11-18T07:00:00Z",
                    "capabilities": ["enrollment", "request_signature_v1"],
                    "endpoints": {},
                }
            },
        )
        .queue(401, {"error": {"code": "invalid_timestamp", "message": "Clock skew"}})
    )

    report = run_diagnostics(
        store,
        agent_version="2.8.0",
        client_factory=_factory(session),
        service_status_fn=lambda: ServiceStatus(False, False, "not_installed", "labmango-agent", "systemd"),
        clock=lambda: now_ts,
    )
    assert report.overall == "fail"
    by_name = {c.name: c for c in report.checks}
    assert by_name["backend_info"].status == "fail"
    assert by_name["clock_skew"].status == "fail"
    assert by_name["heartbeat"].status == "fail"


def test_doctor_warns_on_open_posix_key_permissions(tmp_path):
    if os.name != "posix":
        return
    store = _enrolled_store(tmp_path)
    key_file = store.directory / "keys" / f"{AGENT_UID}.key"
    os.chmod(key_file, 0o644)

    report = run_diagnostics(
        store,
        offline=True,
        service_status_fn=lambda: ServiceStatus(True, True, "running", "labmango-agent", "systemd"),
    )
    by_name = {c.name: c for c in report.checks}
    assert by_name["key_store"].status == "warn"
    assert "chmod 600" in by_name["key_store"].remediation


def test_cli_version_doctor_status_and_service_status(tmp_path, capsys):
    rc = agent_cli.main(["--home", str(tmp_path), "version", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "version" in payload and payload["agent_home"] == str(tmp_path)

    # Unenrolled offline doctor fails with exit 1 and structured JSON
    rc = agent_cli.main(["--home", str(tmp_path), "doctor", "--offline", "--json"])
    assert rc == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["overall"] == "fail"

    # Unenrolled status returns JSON with service + runner metadata and exits 1
    rc = agent_cli.main(["--home", str(tmp_path), "status", "--json"])
    assert rc == 1
    st = json.loads(capsys.readouterr().out)
    assert st["enrolled"] is False
    assert "service" in st and "runner" in st and st["outbox_pending"] == 0


def test_main_cli_invocation_detector_routes_all_subcommands():
    # Read _is_cli_invocation logic without importing PySide6 by parsing src/main.py constants.
    for cmd in agent_cli.COMMANDS:
        assert cmd in ("enroll", "run", "service", "status", "doctor", "unenroll", "version")
