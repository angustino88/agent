"""Windows: enroll, adopt, status and unenroll with the service's own store (paths redirected; runs anywhere)."""

from __future__ import annotations

import json

import pytest

from src import agent_cli
from src.core.agent_api import AgentApiClient, AgentIdentity, AgentKey, FileKeyStore, IdentityStore, load_credentials
from src.core.licensing.probes import ProbeRejected, SafetyPolicy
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
        return IdentityStore(tmp_path / name, key_store=FileKeyStore(tmp_path / name / "keys"))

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


def test_an_administrator_enrolls_the_service_and_the_app_gets_a_copy(stores, monkeypatch):
    assert_enrolled = fake_enroll(monkeypatch)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    assert assert_enrolled == ["service"]
    for name in ("service", "shared"):
        identity, key = load_credentials(stores(name))
        assert identity.agent_uid == AGENT_UID and key is not None


def test_a_normal_user_enrolls_only_the_app(stores, monkeypatch, capsys):
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: False)
    fake_enroll(monkeypatch)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    assert stores("service").load() is None and stores("shared").load() is not None
    assert "as administrator" in capsys.readouterr().out


ADOPT = ["service", "adopt", "--url", URL]


def test_adopt_takes_uid_and_key_but_not_the_shared_url_or_tls_setting(stores, session):
    enrolled(stores("shared"), url="https://evil.example/api/x")
    session.queue(200, INFO).queue(200, HEARTBEAT)

    assert agent_cli.main(ADOPT) == agent_cli.EXIT_OK

    identity, key = load_credentials(stores("service"))
    assert identity.backend_url == URL and identity.backend_key == BACKEND_KEY
    assert identity.extra == {"tls_verify": True}
    assert key is not None
    assert all(sent.url.startswith(URL) for sent in session.sent)
    assert not (stores("service").directory / "commands").exists()


def test_adopt_keeps_nothing_when_the_server_refuses_the_key(stores, session):
    enrolled(stores("shared"))
    session.queue(200, INFO).queue(401, {"error": {"code": "unauthenticated", "message": "no"}})
    assert agent_cli.main(ADOPT) == agent_cli.EXIT_ERROR
    assert stores("service").load() is None


@pytest.mark.parametrize(
    ("argv", "code"),
    [
        (["service", "adopt", "--url", "http://backend.example/api/dept_a"], agent_cli.EXIT_ERROR),
        ([*ADOPT, "--agent-uid", "00000000-0000-4000-8000-000000000000"], agent_cli.EXIT_CONFLICT),
    ],
)
def test_adopt_refuses_http_and_another_agent(stores, session, argv, code):
    enrolled(stores("shared"))
    assert agent_cli.main(argv) == code
    assert session.sent == [] and stores("service").load() is None


def test_adopt_needs_an_administrator_and_runs_once(stores, session, monkeypatch):
    enrolled(stores("service"))
    enrolled(stores("shared"))
    assert agent_cli.main(ADOPT) == agent_cli.EXIT_CONFLICT
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: False)
    assert agent_cli.main(ADOPT) == agent_cli.EXIT_ERROR


def test_unenroll_as_administrator_clears_both(stores):
    enrolled(stores("service"))
    enrolled(stores("shared"))
    assert agent_cli.main(["unenroll", "--yes"]) == agent_cli.EXIT_OK
    assert stores("service").load() is None and stores("shared").load() is None


def test_an_explicit_home_is_that_folder_only(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent_cli, "_is_windows", lambda: True)
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: True)
    agent_cli.main(["--home", str(tmp_path), "doctor", "--offline", "--json"])
    assert json.loads(capsys.readouterr().out)["agent_home"] == str(tmp_path)


def test_programs_can_be_barred_from_a_folder_files_are_read_from(tmp_path):
    programs, data = tmp_path / "programs", tmp_path / "data"
    policy = SafetyPolicy(
        allowed_roots=(str(programs), str(data)), allow_configured_paths=True, executable_roots=(str(programs),)
    )
    assert policy.check_path(str(data / "license.lic"))
    assert policy.check_path(str(programs / "tool.exe"), executable=True)
    with pytest.raises(ProbeRejected):
        policy.check_path(str(data / "tool.exe"), executable=True)
