"""Commands through the real client and runner: enrollment pinning, key fetch over TLS, claim, ack, restart."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from src.core.agent_api import AgentApiClient, AgentIdentity, AgentKey, FileKeyStore, IdentityStore, enroll
from src.core.commands import PinnedCommandKeys, commands_dir, os_hooks
from src.core.runtime import AgentRunner, RunnerConfig
from src.core.winsys import system_tool
from tests.commands.helpers import KEY_ID, SIGNER, make_envelope, public_text
from tests.fakes import AGENT_UID, BACKEND_KEY, FakeSession

SERVER_TIME = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)
KEYS = [{"key_id": KEY_ID, "public_key": public_text(SIGNER)}]


def info(*capabilities):
    return {
        "data": {
            "backend_key": BACKEND_KEY,
            "server_time": "2026-12-21T10:00:00Z",
            "capabilities": ["enrollment", "request_signature_v1", "heartbeat", *capabilities],
            "endpoints": {},
        }
    }


def _factory(session):
    return lambda url, **kw: AgentApiClient(url, session=session, **{k: v for k, v in kw.items() if k != "session"})


def _store(tmp_path, *, tls_verify=True):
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
            extra={"tls_verify": tls_verify},
        )
    )
    return store


def _runner(store, session, restarts, *, boot=datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc)):
    config = RunnerConfig(
        use_lock=False,
        enable_commands=True,
        enable_license_checks=False,
        enable_state_reporting=False,
        enable_device_observations=False,
        enable_activity_reporting=False,
    )
    return AgentRunner(
        store,
        config=config,
        client_factory=_factory(session),
        clock=lambda: SERVER_TIME.timestamp() + 5,
        boot_time=lambda: boot,
        restarter=lambda delay, message: (restarts.append((delay, message)) or (True, "")),
    )


def _envelope():
    raw = make_envelope(issued=SERVER_TIME)
    raw.pop("_key")
    return raw


def _paths(session):
    """Requests other than the policy sync that ``run_once`` always attempts."""
    paths = [(sent.method, sent.url.split("/api/dept_a", 1)[-1]) for sent in session.sent]
    return [path for path in paths if path[1] != "/agent/monitoring-policy"]


def _reports(session):
    return [json.loads(sent.body) for sent in session.sent if sent.url.endswith("/actions/report")]


def test_runner_fetches_keys_over_tls_claims_acks_and_restarts(tmp_path):
    store = _store(tmp_path)
    raw = _envelope()
    cid = raw["command_id"]
    session = (
        FakeSession()
        .queue(200, info("commands_v1"))
        .queue(200, {"data": {"status": "ok", "last_seen_at": "2026-12-21T10:00:05Z", "pending_commands": 1}})
        .queue(200, {"data": KEYS})
        .queue(200, {"data": [raw]})
        .queue(200, {"data": {"command_id": cid, "status": {"value": "acked"}}})
        .queue(200, {"data": {"command_id": cid, "status": {"value": "reboot_pending"}}})
    )
    restarts: list = []

    summary = _runner(store, session, restarts).run_once()

    assert summary.heartbeat_ok
    assert _paths(session)[2:] == [
        ("GET", "/agent/command-keys"),
        ("POST", "/agent/commands/actions/claim"),
        ("POST", f"/agent/commands/{cid}/actions/report"),
        ("POST", f"/agent/commands/{cid}/actions/report"),
    ]
    assert [body["status"] for body in _reports(session)] == ["acked", "reboot_pending"]
    command_requests = [s for s in session.sent if "/agent/command" in s.url]
    assert all("X-Agent-Signature" in s.headers for s in command_requests)
    assert all("Idempotency-Key" in s.headers for s in command_requests if s.url.endswith("/actions/report"))
    assert restarts == [(30, "Restart for maintenance")]
    assert PinnedCommandKeys(commands_dir(store.directory)).source() == "tls_fetch"


def test_without_tls_nothing_is_pinned_and_the_command_is_refused(tmp_path):
    store = _store(tmp_path, tls_verify=False)
    raw = _envelope()
    session = (
        FakeSession()
        .queue(200, info("commands_v1"))
        .queue(200, {"data": {"status": "ok", "pending_commands": 1}})
        .queue(200, {"data": [raw]})
        .queue(200, {"data": {"command_id": raw["command_id"], "status": {"value": "rejected_by_agent"}}})
    )
    restarts: list = []

    _runner(store, session, restarts).run_once()

    assert ("GET", "/agent/command-keys") not in _paths(session)
    assert _reports(session) == [
        {
            "status": "rejected_by_agent",
            "result_code": "no_pinned_key",
            "detail": "no command key pinned on this computer",
        }
    ]
    assert restarts == []


def test_backend_without_the_capability_is_never_asked(tmp_path):
    store = _store(tmp_path)
    session = FakeSession().queue(200, info()).queue(200, {"data": {"status": "ok", "pending_commands": 3}})
    restarts: list = []

    _runner(store, session, restarts).run_once()

    assert _paths(session) == [("GET", "/agent/info"), ("POST", "/agent/heartbeat")] and restarts == []


def test_after_the_reboot_the_runner_reports_success(tmp_path):
    store = _store(tmp_path)
    PinnedCommandKeys(commands_dir(store.directory)).pin(KEYS, source="installer")
    raw = _envelope()
    cid = raw["command_id"]
    first = (
        FakeSession()
        .queue(200, info("commands_v1"))
        .queue(200, {"data": {"status": "ok", "pending_commands": 1}})
        .queue(200, {"data": [raw]})
        .queue(200, {"data": {}})
        .queue(200, {"data": {}})
    )
    _runner(store, first, []).run_once()

    after = (
        FakeSession()
        .queue(200, info("commands_v1"))
        .queue(200, {"data": {"status": "ok", "pending_commands": 0}})
        .queue(200, {"data": {"command_id": cid, "status": {"value": "succeeded"}}})
    )
    _runner(store, after, [], boot=SERVER_TIME + timedelta(seconds=50)).run_once()

    assert _reports(after) == [{"status": "succeeded", "boot_time": "2026-12-21T10:00:50Z"}]


def test_large_clock_offset_refuses_the_command(tmp_path):
    store = _store(tmp_path)
    PinnedCommandKeys(commands_dir(store.directory)).pin(KEYS, source="installer")
    raw = _envelope()
    skewed = dict(info("commands_v1"))
    skewed["data"] = {**skewed["data"], "server_time": "2026-12-21T09:55:00Z"}  # 5 min behind the agent
    session = (
        FakeSession()
        .queue(200, skewed)
        .queue(200, {"data": {"status": "ok", "pending_commands": 1}})
        .queue(200, skewed)  # re-probe before deciding
        .queue(200, {"data": [raw]})
        .queue(200, {"data": {}})
    )
    restarts: list = []

    _runner(store, session, restarts).run_once()

    assert [body["result_code"] for body in _reports(session)] == ["clock_untrusted"]
    assert restarts == []


# --- enrollment pins the keys it is given, only over TLS ------------------------------------------------------------


ENROLLED = {
    "data": {
        "agent_uid": AGENT_UID,
        "state": {"value": "active", "label": "Active"},
        "enrolled_at": "2026-12-21T10:00:01Z",
        "command_verify_keys": KEYS,
    }
}


@pytest.mark.parametrize(("verify", "pinned"), [(True, {KEY_ID}), ("/etc/ca.pem", {KEY_ID}), (False, set())])
def test_enrollment_pins_command_keys_only_over_tls(tmp_path, verify, pinned):
    store = IdentityStore(tmp_path / "agent", key_store=FileKeyStore(tmp_path / "agent" / "keys"))
    session = FakeSession().queue(200, info()).queue(201, ENROLLED)

    enroll(
        store,
        backend_url="https://b/api/dept_a",
        agent_uid=AGENT_UID,
        grant="eg_secret",
        agent_version="2.9.0",
        verify=verify,
        client_factory=_factory(session),
    )

    assert set(PinnedCommandKeys(commands_dir(store.directory)).load()) == pinned


# --- OS hooks -----------------------------------------------------------------------------------------------------


def test_restart_runs_shutdown_without_a_shell(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(os_hooks.subprocess, "run", fake_run)

    assert os_hooks.restart_windows(45, 'Bye "now"\r\n& calc') == (True, "")
    command, kwargs = calls[0]
    assert command == [system_tool("shutdown.exe"), "/r", "/t", "45", "/c", 'Bye "now"  & calc', "/d", "p:4:1"]
    assert "shell" not in kwargs


def test_restart_failure_is_reported(monkeypatch):
    monkeypatch.setattr(
        os_hooks.subprocess, "run", lambda command, **kw: subprocess.CompletedProcess(command, 1190, "", "pending")
    )
    assert os_hooks.restart_windows(30, "") == (False, "shutdown.exe exit 1190: pending")


def test_default_warning_text():
    assert os_hooks.notify_text("", 30) == "Lab Mango: IT restarts this computer in 30 seconds. Save your work."
    assert len(os_hooks.notify_text("x" * 900, 30)) == 200


def test_commands_work_when_the_first_info_request_failed(tmp_path):
    session = (
        FakeSession()
        .queue(503, None)
        .queue(200, {"data": {"status": "ok", "pending_commands": 1}})
        .queue(200, info("commands_v1"))
        .queue(200, {"data": KEYS})
        .queue(200, {"data": []})
    )
    _runner(_store(tmp_path), session, []).run_once()
    assert ("POST", "/agent/commands/actions/claim") in _paths(session)


def test_an_expired_command_stays_expired_when_the_computers_clock_is_set_back(tmp_path):
    raw = _envelope()
    session = FakeSession().queue(200, info("commands_v1"))
    restarts: list = []
    runner = _runner(_store(tmp_path), session, restarts)
    elapsed = [0.0]
    runner._monotonic = lambda: elapsed[0]
    assert runner.reload_identity()
    runner._probe_backend_info()
    elapsed[0] = 3600.0  # an hour later the backend cannot be asked for the time, and the wall clock still says 10:00
    session.queue(200, {"data": KEYS}).queue(503, None).queue(200, {"data": [raw]})
    runner._run_commands(1)
    assert restarts == []
    assert [body["result_code"] for body in _reports(session)] == ["expired"]


def test_text_is_sent_as_utf8_and_not_escaped(tmp_path):
    session = FakeSession().queue(200, {"data": {}})
    client = AgentApiClient("https://backend.example", session=session)
    client.request("POST", "/x", json_body={"stdout": "漢" * 10 + "\ud800"}, signed=False)
    assert json.loads(session.sent[0].body) == {"stdout": "漢" * 10 + "?"}
    assert len(session.sent[0].body) < 60
