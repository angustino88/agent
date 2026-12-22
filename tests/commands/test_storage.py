"""Command files belong to the service, in a folder no user can write; nothing is taken over from elsewhere."""

from __future__ import annotations

import json
from types import SimpleNamespace

from src.core import winsys
from src.core.agent_api import enrollment
from src.core.agent_api.identity import FileKeyStore, IdentityStore, default_agent_home, service_identity_store
from src.core.commands.keys import PinnedCommandKeys
from src.core.commands.storage import commands_dir
from src.core.runtime import AgentRunner, RunnerConfig
from src.core.runtime import runner as runner_module
from tests.commands.helpers import BACKEND_KEY, KEY_ID, SIGNER, public_text

KEYS = [{"key_id": KEY_ID, "public_key": public_text(SIGNER)}]


def test_the_service_home_lies_in_the_system_profile(monkeypatch):
    monkeypatch.setattr(winsys, "system_directory", lambda: "/win/System32")
    home = winsys.service_home()
    assert home.parts[-6:] == ("config", "systemprofile", "AppData", "Local", "LabMango", "agent")
    assert str(home).startswith("/win/System32")


def test_environment_variables_do_not_move_the_service_home(monkeypatch, tmp_path):
    before = winsys.service_home()
    monkeypatch.setenv("LABMANGO_AGENT_HOME", str(tmp_path))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    assert default_agent_home() == tmp_path
    assert winsys.service_home() == before
    store = service_identity_store()
    assert store.directory == before and isinstance(store.key_store, FileKeyStore)


def test_system_tools_are_named_in_full():
    assert winsys.system_tool("sc.exe").endswith("System32/sc.exe") or winsys.system_tool("sc.exe").endswith(
        "System32\\sc.exe"
    )


def test_key_files_outside_the_commands_folder_are_ignored(tmp_path):
    planted = {"keys": KEYS, "source": "installer"}
    (tmp_path / "command_keys.json").write_text(json.dumps(planted), encoding="utf-8")
    AgentRunner(IdentityStore(tmp_path), config=RunnerConfig(use_lock=False, enable_commands=True))
    assert PinnedCommandKeys(commands_dir(tmp_path)).load() == {}


def test_pins_belong_to_one_backend(tmp_path):
    assert PinnedCommandKeys(tmp_path, backend_key="dept_a").pin(KEYS, source="tls_fetch")
    assert set(PinnedCommandKeys(tmp_path, backend_key="dept_a").load()) == {KEY_ID}
    other = PinnedCommandKeys(tmp_path, backend_key="dept_b")
    assert other.load() == {}
    assert other.pin(KEYS, source="tls_fetch")  # another backend's pin does not block this one's
    assert PinnedCommandKeys(tmp_path, backend_key="dept_a").load() == {}


def test_an_installer_file_without_a_backend_is_accepted(tmp_path):
    (tmp_path / "command_keys.json").write_text(json.dumps({"keys": KEYS}), encoding="utf-8")
    assert set(PinnedCommandKeys(tmp_path, backend_key=BACKEND_KEY).load()) == {KEY_ID}


def _runner(tmp_path, **config):
    return AgentRunner(IdentityStore(tmp_path), config=RunnerConfig(use_lock=False, **config))


def test_commands_run_only_under_the_windows_service_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_module, "supports_commands", lambda: True)
    assert _runner(tmp_path, is_service=True)._commands_enabled is True
    assert _runner(tmp_path)._commands_enabled is False
    assert _runner(tmp_path, enable_commands=True)._commands_enabled is True
    monkeypatch.setattr(runner_module, "supports_commands", lambda: False)
    assert _runner(tmp_path, is_service=True)._commands_enabled is False


def test_enrollment_continues_when_the_keys_cannot_be_written(tmp_path, monkeypatch):
    def refuse(self, keys, **kw):
        raise PermissionError("access denied")

    monkeypatch.setattr(PinnedCommandKeys, "pin", refuse)
    warnings = []
    logger = SimpleNamespace(warning=lambda message, *args: warnings.append(message % args))
    enrollment._pin_command_keys(
        IdentityStore(tmp_path), ({"key_id": "k"},), backend_key="dept_a", verify=True, logger=logger
    )
    assert "access denied" in warnings[0]


def test_only_program_files_counts_as_protected(tmp_path, monkeypatch):
    for name in ("ProgramFiles(x86)", "ProgramW6432"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    assert winsys.is_protected_program(tmp_path / "Program Files" / "LabMango" / "LabMango.exe")
    assert not winsys.is_protected_program(tmp_path / "Program Files Fake" / "LabMango.exe")
    assert not winsys.is_protected_program(tmp_path / "labmango-agent" / "LabMango.exe")
