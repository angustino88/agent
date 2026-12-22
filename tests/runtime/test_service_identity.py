"""Windows: enroll, connect-app, status and unenroll with the service's own store (paths redirected; runs anywhere)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import agent_cli
from src.core.agent_api import (
    AgentApiClient,
    AgentIdentity,
    AgentKey,
    DesktopIdentityStore,
    FileKeyStore,
    IdentityStore,
    desktop_identity,
    enroll,
    load_credentials,
)
from src.core.agent_api.signing import b64url
from src.core.licensing import PRESETS, CheckResult, CheckStatus, probes
from src.core.licensing.checks import Probe
from src.core.runtime import AgentRunner, ProcessLock, RunnerConfig, windows_service
from tests.fakes import AGENT_UID, BACKEND_KEY, FakeSession

URL = "https://backend.example/api/dept_a"
INFO = {
    "data": {
        "backend_key": BACKEND_KEY,
        "server_time": "2026-12-21T10:00:00Z",
        "capabilities": ["enrollment", "request_signature_v1", "heartbeat"],
        "endpoints": {},
    }
}
HEARTBEAT = {"data": {"status": "ok", "last_seen_at": "2026-12-21T10:00:02Z"}}


@pytest.fixture
def stores(tmp_path, monkeypatch):
    def store(name):
        kind = DesktopIdentityStore if name == "shared" else IdentityStore
        return kind(tmp_path / name, key_store=FileKeyStore(tmp_path / name / "keys"))

    registry = {}
    monkeypatch.setattr(desktop_identity, "_read", lambda: registry.get("value", ""))
    monkeypatch.setattr(desktop_identity, "_write", lambda text: registry.update(value=text))
    monkeypatch.setattr(desktop_identity, "_delete", registry.clear)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    monkeypatch.delenv("LABMANGO_AGENT_HOME", raising=False)
    monkeypatch.setattr(agent_cli, "_is_windows", lambda: True)
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: True)
    monkeypatch.setattr(agent_cli, "service_identity_store", lambda: store("service"))
    monkeypatch.setattr(agent_cli, "_store", lambda args: store("shared"))
    return store


@pytest.fixture
def session(monkeypatch):
    fake = FakeSession()
    monkeypatch.setattr(agent_cli, "AgentApiClient", lambda url, **kwargs: AgentApiClient(url, session=fake, **kwargs))
    return fake


def enrolled(store, *, url=URL):
    key = AgentKey.generate()
    store.save_key(AGENT_UID, key)
    identity = AgentIdentity(
        agent_uid=AGENT_UID,
        backend_url=url,
        backend_key=BACKEND_KEY,
        key_storage="software",
        public_key_sha256=key.public_key_sha256,
        state="enrolled",
        extra={"tls_verify": False},
    )
    store.save(identity)
    return identity


def fake_enroll(monkeypatch):
    seen = []

    def enroll(store, **kwargs):
        seen.append(store.directory.name)
        return enrolled(store)

    monkeypatch.setattr(agent_cli, "enroll", enroll)
    return seen


ENROLL = ["enroll", "--url", URL, "--agent-uid", AGENT_UID, "--grant", "eg_x"]


APP_KEY_SET = {"data": {"agent_uid": AGENT_UID, "app_public_key_sha256": "x"}}


def test_an_administrator_enrolls_the_service_and_the_app_gets_its_own_key(stores, session, monkeypatch):
    enrolled(stores("shared"), url="https://old.example/api/x")  # from an earlier version: replaced
    seen = fake_enroll(monkeypatch)
    session.queue(200, APP_KEY_SET)

    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK

    assert seen == ["service"]
    service, service_key = load_credentials(stores("service"))
    app, app_key = load_credentials(stores("shared"))
    assert (service.agent_uid, app.agent_uid) == (AGENT_UID, AGENT_UID) and app.backend_url == URL
    assert service_key.public_key_sha256 != app_key.public_key_sha256
    [sent] = session.sent
    assert (sent.method, sent.url) == ("PUT", f"{URL}/agent/app-key")
    assert json.loads(sent.body) == {"public_key": app_key.public_key_b64url}
    stored = [path.read_text(encoding="utf-8") for path in stores("shared").directory.rglob("*") if path.is_file()]
    assert not any(b64url(service_key.private_bytes) in text for text in stored)


def real_enroll(monkeypatch):
    monkeypatch.setattr(
        agent_cli, "enroll", lambda store, **kw: enroll(store, client_factory=agent_cli.AgentApiClient, **kw)
    )


ENROLLED = {"data": {"agent_uid": AGENT_UID, "enrolled_at": "2026-12-22T10:00:00Z"}}
REFUSED = {"error": {"code": "unauthenticated", "message": "no"}}


def paths(session):
    return [(sent.method, sent.url.removeprefix(URL)) for sent in session.sent]


def test_a_new_grant_replaces_the_key_the_backend_no_longer_accepts(stores, session, monkeypatch):
    """ "Re-enroll" in the web app ends the old key; the computer still holds it."""
    enrolled(stores("service"))
    old = stores("service").load().public_key_sha256
    real_enroll(monkeypatch)
    now = datetime.now(timezone.utc).isoformat()
    session.queue(200, {"data": {**INFO["data"], "server_time": now}}).queue(401, REFUSED)
    session.queue(201, ENROLLED).queue(200, APP_KEY_SET)

    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK

    identity, key = load_credentials(stores("service"))
    assert key is not None and identity.public_key_sha256 != old
    assert paths(session)[-2:] == [("POST", "/agent/enrollments"), ("PUT", "/agent/app-key")]


@pytest.mark.parametrize("problem", ["clock", "server_error", "proxy"])
def test_a_passing_problem_does_not_cost_the_key(stores, session, monkeypatch, problem):
    enrolled(stores("service"))
    before = stores("service").load()
    real_enroll(monkeypatch)
    session.queue(200, INFO)  # its server_time is far from this computer's
    session.queue({"clock": 401, "server_error": 503, "proxy": 403}[problem], None)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_ERROR
    assert stores("service").load() == before and load_credentials(stores("service"))[1] is not None
    assert ("POST", "/agent/enrollments") not in paths(session)


def test_enrolling_again_repairs_a_desktop_app_that_got_no_key(stores, session, monkeypatch, capsys):
    real_enroll(monkeypatch)
    session.queue(200, INFO).queue(201, ENROLLED).queue(503, None)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_APP_NOT_CONNECTED
    assert "service connect-app" in capsys.readouterr().err
    assert stores("service").load() is not None and stores("shared").load() is None

    session.queue(200, INFO).queue(200, HEARTBEAT).queue(200, APP_KEY_SET)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_ALREADY_ENROLLED
    assert load_credentials(stores("shared"))[1] is not None

    session.queue(200, INFO).queue(200, HEARTBEAT).queue(200, HEARTBEAT)  # both keys work: nothing to do
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_ALREADY_ENROLLED
    assert paths(session)[-1] == ("POST", "/agent/heartbeat")


def test_connect_app_can_be_repeated_but_not_at_the_same_time(stores, session):
    enrolled(stores("service"))
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_OK
    first = load_credentials(stores("shared"))[1].public_key_sha256
    with ProcessLock(stores("service").directory / "app-key.lock"):
        assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_ERROR
    assert len(session.sent) == 1
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_OK
    assert load_credentials(stores("shared"))[1].public_key_sha256 != first


def test_an_administrator_touches_nothing_in_the_shared_folder(stores, session, tmp_path):
    """A user can make its sub-folders links to other places, at any moment."""
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / f"{AGENT_UID}.key").write_text("keep", encoding="utf-8")
    enrolled(stores("service"))
    enrolled(stores("shared"))
    before = {path: path.read_bytes() for path in stores("shared").directory.rglob("*") if path.is_file()}
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_OK
    assert agent_cli.main(["unenroll", "--yes"]) == agent_cli.EXIT_OK
    assert before == {path: path.read_bytes() for path in stores("shared").directory.rglob("*") if path.is_file()}
    # Now only the user's own identity is left: an administrator does not delete it, its user can.
    assert agent_cli.main(["unenroll", "--yes"]) == agent_cli.EXIT_ERROR
    assert stores("shared").load() is not None
    assert (victim / f"{AGENT_UID}.key").read_text(encoding="utf-8") == "keep"


def test_a_planted_identity_does_not_replace_the_administrators(stores, session, monkeypatch):
    enrolled(stores("service"))
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_OK
    enrolled(stores("shared"), url="https://evil.example")
    assert load_credentials(stores("shared"))[0].backend_url == URL
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: False)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_ERROR
    assert agent_cli.main(["unenroll", "--yes"]) == agent_cli.EXIT_ERROR


@pytest.mark.parametrize("uid", ["..\\..\\evil", "../../evil", "", None])
def test_an_identity_file_with_a_uid_that_is_none_is_ignored(stores, uid):
    store = stores("shared")
    enrolled(store)
    raw = json.loads(store.path.read_text(encoding="utf-8"))
    store.path.write_text(json.dumps({**raw, "agent_uid": uid}), encoding="utf-8")
    assert store.load() is None


def test_the_service_and_the_app_have_their_own_copies_of_the_ca_bundle(stores, session, monkeypatch, tmp_path):
    bundle = tmp_path / "ca.pem"
    content = "# Zertifikat für München\nCERT".encode("latin-1")  # not UTF-8
    bundle.write_bytes(content)
    real_enroll(monkeypatch)
    session.queue(200, INFO).queue(201, ENROLLED).queue(200, APP_KEY_SET)
    assert agent_cli.main([*ENROLL, "--ca-bundle", str(bundle)]) == agent_cli.EXIT_OK
    bundle.write_bytes(b"CHANGED")
    copies = [Path(stores(name).load().extra["tls_verify"]) for name in ("service", "shared")]
    assert copies[0].parent == stores("service").directory and copies[1].parent == tmp_path / "local" / "LabMango"
    assert [copy.read_bytes() for copy in copies] == [content, content]


def test_an_unreadable_ca_bundle_does_not_use_up_the_grant(stores, session, tmp_path):
    for bundle in (tmp_path, tmp_path / "missing.pem"):
        assert agent_cli.main([*ENROLL, "--ca-bundle", str(bundle)]) == agent_cli.EXIT_ERROR
    assert session.sent == [] and stores("service").load() is None


@pytest.mark.parametrize(
    ("asked", "code"),
    [(AGENT_UID, agent_cli.EXIT_ALREADY_ENROLLED), ("00000000-0000-4000-8000-000000000000", agent_cli.EXIT_CONFLICT)],
)
def test_enrolled_as_this_agent_and_as_another_have_their_own_exit_codes(stores, session, monkeypatch, asked, code):
    enrolled(stores("service"))
    real_enroll(monkeypatch)
    session.queue(200, INFO)
    if asked == AGENT_UID:
        session.queue(200, HEARTBEAT).queue(200, APP_KEY_SET)
    assert agent_cli.main(["enroll", "--url", URL, "--agent-uid", asked, "--grant", "eg_x"]) == code


def test_the_service_is_not_installed_from_an_unsafe_folder(stores, monkeypatch, capsys):
    calls = []

    class Backend:
        def install(self, *, start):
            calls.append(start)
            return SimpleNamespace(service_name="LabMangoAgent", platform="windows", state="stopped")

    def refuse(folder):
        raise agent_cli.ProgramFolderError(f"Users can change {folder}.")

    monkeypatch.setattr(agent_cli, "get_service_backend", lambda **kwargs: Backend())
    assert agent_cli.main(["service", "install"]) == agent_cli.EXIT_ERROR  # from source
    monkeypatch.setattr(agent_cli.sys, "frozen", True, raising=False)
    monkeypatch.setattr(agent_cli, "check_program_folder", refuse)
    assert agent_cli.main(["service", "install"]) == agent_cli.EXIT_ERROR
    assert agent_cli.main(["service", "check-folder"]) == agent_cli.EXIT_ERROR
    assert calls == [] and "Users can change" in capsys.readouterr().err
    monkeypatch.setattr(agent_cli, "check_program_folder", lambda folder: None)
    assert agent_cli.main(["service", "check-folder"]) == agent_cli.EXIT_OK
    assert agent_cli.main(["service", "install"]) == agent_cli.EXIT_OK
    assert calls == [False]


def test_a_normal_user_enrolls_only_the_app(stores, monkeypatch, capsys):
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: False)
    fake_enroll(monkeypatch)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    assert stores("service").load() is None and stores("shared").load() is not None
    assert "as administrator" in capsys.readouterr().out


def test_an_explicit_home_is_that_folder_only(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent_cli, "_is_windows", lambda: True)
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: True)
    agent_cli.main(["--home", str(tmp_path), "doctor", "--offline", "--json"])
    assert json.loads(capsys.readouterr().out)["agent_home"] == str(tmp_path)


VECTOR = PRESETS["vector-license-client"]["probe"]


@pytest.mark.parametrize(
    ("executable", "args"),
    [
        (VECTOR["executable"], ["-delete"]),
        (r"C:\Program Files\LabMango\LabMango.exe", ["unenroll", "--yes"]),
        (r"C:\Program Files\7-Zip\7z.exe", ["a"]),
    ],
)
def test_the_service_runs_only_the_built_in_license_check(tmp_path, monkeypatch, executable, args):
    started = []
    monkeypatch.setattr(probes.subprocess, "run", lambda *a, **k: started.append(a))
    monkeypatch.setattr(probes.os.path, "isfile", lambda path: True)
    runner = AgentRunner(IdentityStore(tmp_path), config=RunnerConfig(use_lock=False, is_service=True))
    policy = runner._safety_policy()
    probe = Probe(type="command", executable=executable, args=tuple(args), timeout_s=5)
    with pytest.raises(probes.ProbeRejected):
        probes.run_command(probe, policy)
    assert started == []
    assert (VECTOR["executable"], tuple(VECTOR["args"])) in policy.fixed_commands


def test_the_service_leaves_other_checks_to_the_app(tmp_path):
    """A "rejected" from the service would hide the result the app has."""
    ran = []
    runner = AgentRunner(
        IdentityStore(tmp_path),
        config=RunnerConfig(use_lock=False, is_service=True),
        license_runner=lambda check, policy: ran.append(check.key) or OK(check),
    )
    custom = {**PRESETS["vector-license-client"], "key": "custom", "probe": {**VECTOR, "args": ["-other"]}}
    client = SimpleNamespace(
        get_license_checks=lambda etag: ([PRESETS["vector-license-client"], custom], "e"),
        report_license_check=lambda key, body, idempotency_key: SimpleNamespace(result="applied"),
        close=lambda: None,
    )
    runner._client, runner._capabilities = client, ("license_checks",)
    assert runner._run_license_checks()[0] == 1
    assert ran == ["vector-license-client"]


def OK(check):
    return CheckResult(check.key, check.revision, CheckStatus.OK, datetime.now(timezone.utc), 1, (), "", "")


def test_a_running_service_takes_the_key_of_a_new_enrollment(stores):
    enrolled(stores("service"))
    fake = FakeSession().queue(200, INFO).queue(401, REFUSED).queue(200, INFO).queue(200, HEARTBEAT)
    runner = AgentRunner(
        stores("service"),
        config=RunnerConfig(use_lock=False, enable_commands=False),
        client_factory=lambda url, **kwargs: AgentApiClient(url, session=fake, **kwargs),
    )
    assert runner.reload_identity()
    runner._probe_backend_info()
    enrolled(stores("service"))
    ok, delay, _, _ = runner._run_heartbeat()
    assert not ok and delay == 1.0
    assert runner._run_heartbeat()[0]


def test_the_service_never_reports_activity():
    """It cannot see who uses the computer; the desktop app reports that."""
    source = Path(windows_service.__file__).read_text(encoding="utf-8")
    assert "enable_activity_reporting=False" in source
