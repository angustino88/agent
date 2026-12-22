"""Windows: enroll, adopt, status and unenroll with the service's own store (paths redirected; runs anywhere)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import agent_cli
from src.core.agent_api import (
    AgentApiClient,
    AgentIdentity,
    AgentKey,
    FileKeyStore,
    IdentityStore,
    enroll,
    load_credentials,
)
from src.core.agent_api.signing import b64url
from src.core.licensing import PRESETS, probes
from src.core.licensing.checks import Probe
from src.core.runtime import AgentRunner, RunnerConfig, windows_service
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


class OtherAccountKeystore:
    """Credential Manager belongs to an account: whatever the administrator stored, this one finds nothing."""

    storage_tier = "os_keystore"

    def load(self, agent_uid):
        return None

    def save(self, agent_uid, key):
        raise AssertionError("the app key must not go into the administrator's Credential Manager")

    def delete(self, agent_uid):
        pass


def test_another_accounts_app_finds_the_key(stores, session, monkeypatch, tmp_path):
    fake_enroll(monkeypatch)
    session.queue(200, APP_KEY_SET)
    monkeypatch.setattr(
        agent_cli, "_store", lambda args: IdentityStore(tmp_path / "shared", key_store=OtherAccountKeystore())
    )
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    _, key = load_credentials(IdentityStore(tmp_path / "shared", key_store=OtherAccountKeystore()))
    assert key is not None


def test_the_service_stays_enrolled_when_the_app_key_is_refused_and_it_can_be_repeated(
    stores, session, monkeypatch, capsys
):
    fake_enroll(monkeypatch)
    session.queue(404, None)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    assert "service connect-app" in capsys.readouterr().err
    assert stores("service").load() is not None and stores("shared").load() is None
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_OK
    assert load_credentials(stores("shared"))[1] is not None


def test_nothing_is_written_through_a_link_in_the_shared_folder(stores, session, monkeypatch, tmp_path):
    enrolled(stores("service"))
    target = tmp_path / "elsewhere"
    target.mkdir()
    stores("shared").directory.mkdir()
    try:
        (stores("shared").directory / "app_keys").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("links need a privilege here")
    assert agent_cli.main(["service", "connect-app"]) == agent_cli.EXIT_ERROR
    assert session.sent == [] and list(target.iterdir()) == []


@pytest.mark.parametrize("uid", ["..\\..\\evil", "../../evil", "", None])
def test_an_identity_file_with_a_uid_that_is_none_is_ignored(stores, uid):
    store = stores("shared")
    enrolled(store)
    raw = json.loads(store.path.read_text(encoding="utf-8"))
    store.path.write_text(json.dumps({**raw, "agent_uid": uid}), encoding="utf-8")
    assert store.load() is None


def test_the_service_keeps_its_own_copy_of_the_ca_bundle(stores, session, monkeypatch, tmp_path):
    bundle = tmp_path / "ca.pem"
    bundle.write_text("CERT", encoding="utf-8")
    fake_enroll(monkeypatch)
    session.queue(200, APP_KEY_SET)
    assert agent_cli.main([*ENROLL, "--ca-bundle", str(bundle)]) == agent_cli.EXIT_OK
    bundle.write_text("CHANGED", encoding="utf-8")
    verify = stores("service").load().extra["tls_verify"]
    assert Path(verify).parent == stores("service").directory
    assert Path(verify).read_text(encoding="utf-8") == "CERT"


@pytest.mark.parametrize(
    ("asked", "code"),
    [(AGENT_UID, agent_cli.EXIT_ALREADY_ENROLLED), ("00000000-0000-4000-8000-000000000000", agent_cli.EXIT_CONFLICT)],
)
def test_enrolled_as_this_agent_and_as_another_have_their_own_exit_codes(stores, session, monkeypatch, asked, code):
    enrolled(stores("service"))
    monkeypatch.setattr(
        agent_cli, "enroll", lambda store, **kw: enroll(store, client_factory=agent_cli.AgentApiClient, **kw)
    )
    session.queue(200, INFO)
    assert agent_cli.main(["enroll", "--url", URL, "--agent-uid", asked, "--grant", "eg_x"]) == code


def test_the_service_is_not_installed_from_a_folder_users_can_write(stores, monkeypatch, capsys):
    calls = []

    class Backend:
        def install(self, *, start):
            calls.append(start)
            return SimpleNamespace(service_name="LabMangoAgent", platform="windows", state="stopped")

    monkeypatch.setattr(agent_cli, "get_service_backend", lambda **kwargs: Backend())
    monkeypatch.setattr(agent_cli, "_is_protected_install", lambda: False)
    assert agent_cli.main(["service", "install"]) == agent_cli.EXIT_ERROR
    assert calls == [] and "outside Program Files" in capsys.readouterr().err
    assert agent_cli.main(["service", "install", "--allow-custom-path"]) == agent_cli.EXIT_OK
    assert calls == [False]


def test_a_normal_user_enrolls_only_the_app(stores, monkeypatch, capsys):
    monkeypatch.setattr(agent_cli, "is_elevated", lambda: False)
    fake_enroll(monkeypatch)
    assert agent_cli.main(ENROLL) == agent_cli.EXIT_OK
    assert stores("service").load() is None and stores("shared").load() is not None
    assert "as administrator" in capsys.readouterr().out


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


def test_the_service_never_reports_activity():
    """It cannot see who uses the computer; the desktop app reports that."""
    source = Path(windows_service.__file__).read_text(encoding="utf-8")
    assert "enable_activity_reporting=False" in source
