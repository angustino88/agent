"""Trusted command files live in <agent_home>/commands, locked to SYSTEM and Administrators on Windows."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

from src.core.commands import storage
from src.core.commands.keys import PinnedCommandKeys
from src.core.commands.storage import commands_dir, lock_argv, prepare_commands_dir
from src.core.runtime import AgentRunner, RunnerConfig
from src.core.agent_api.identity import IdentityStore


class Icacls:
    """Records icacls calls; fails the call whose position is ``fail_at``."""

    def __init__(self, fail_at=None, raise_os_error=False):
        self.calls = []
        self.fail_at = fail_at
        self.raise_os_error = raise_os_error

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        if self.raise_os_error:
            raise FileNotFoundError("icacls")
        return SimpleNamespace(returncode=5 if len(self.calls) - 1 == self.fail_at else 0)


def test_the_lock_keeps_users_out_of_commands_and_away_from_the_folder(tmp_path):
    home_owner, home_acl, owner, acl = lock_argv(tmp_path)

    assert home_owner[2:4] == ["/setowner", "*S-1-5-32-544"]
    assert "/inheritance:r" in home_acl and "*S-1-5-32-545:(OI)(CI)M" in home_acl
    assert not any(grant.endswith("F") and "545" in grant for grant in home_acl)  # Users never get full control
    assert owner[1] == str(tmp_path / "commands") and "/T" in owner
    assert acl[1] == str(tmp_path / "commands")
    assert [a for a in acl if a.startswith("*")] == ["*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"]


def test_windows_locks_then_moves_older_files_in(tmp_path):
    (tmp_path / "command_keys.json").write_text('{"keys": []}', encoding="utf-8")
    (tmp_path / "command_journal.json").write_text("{}", encoding="utf-8")
    icacls = Icacls()

    assert prepare_commands_dir(tmp_path, windows=True, run=icacls) is True

    assert icacls.calls[:4] == lock_argv(tmp_path)
    assert icacls.calls[4] == storage.reset_children_argv(tmp_path / "commands")
    assert (tmp_path / "commands" / "command_keys.json").read_text(encoding="utf-8") == '{"keys": []}'
    assert (tmp_path / "commands" / "command_journal.json").is_file()
    assert not (tmp_path / "command_keys.json").exists()


def test_a_failed_lock_refuses_and_moves_nothing(tmp_path):
    (tmp_path / "command_keys.json").write_text("{}", encoding="utf-8")
    for icacls in (Icacls(fail_at=2), Icacls(raise_os_error=True)):
        assert prepare_commands_dir(tmp_path, windows=True, run=icacls) is False
    assert (tmp_path / "command_keys.json").is_file()
    assert not (tmp_path / "commands" / "command_keys.json").exists()


def test_a_file_already_in_the_folder_is_never_overwritten(tmp_path):
    folder = commands_dir(tmp_path)
    folder.mkdir()
    (folder / "command_keys.json").write_text("new", encoding="utf-8")
    (tmp_path / "command_keys.json").write_text("old", encoding="utf-8")

    assert prepare_commands_dir(tmp_path, windows=False) is True

    assert (folder / "command_keys.json").read_text(encoding="utf-8") == "new"
    assert (tmp_path / "command_keys.json").read_text(encoding="utf-8") == "old"


def test_elsewhere_no_icacls_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    assert prepare_commands_dir(tmp_path, windows=False) is True
    assert commands_dir(tmp_path).is_dir()


def _runner(tmp_path, **config):
    return AgentRunner(IdentityStore(tmp_path), config=RunnerConfig(use_lock=False, **config))


def test_commands_run_only_under_the_windows_service_by_default(tmp_path, monkeypatch):
    from src.core.runtime import runner as runner_module

    monkeypatch.setattr(runner_module, "supports_commands", lambda: True)
    assert _runner(tmp_path, is_service=True)._commands_enabled is True
    assert _runner(tmp_path)._commands_enabled is False
    assert _runner(tmp_path, enable_commands=True)._commands_enabled is True
    monkeypatch.setattr(runner_module, "supports_commands", lambda: False)
    assert _runner(tmp_path, is_service=True)._commands_enabled is False


def test_the_runner_turns_commands_off_when_the_folder_cannot_be_locked(tmp_path, monkeypatch):
    from src.core.runtime import runner as runner_module

    monkeypatch.setattr(runner_module, "prepare_commands_dir", lambda home, logger=None: False)
    runner = _runner(tmp_path, enable_commands=True)
    runner._prepare_commands()
    assert runner._commands_enabled is False


def test_enrollment_pins_into_the_folder_and_survives_a_locked_one(tmp_path, monkeypatch):
    from src.core.agent_api import enrollment

    store = IdentityStore(tmp_path)
    pinned = []
    monkeypatch.setattr(PinnedCommandKeys, "pin", lambda self, keys, **kw: pinned.append(self.path))
    enrollment._pin_command_keys(store, ({"key_id": "k"},), verify=True, logger=None)
    assert pinned == [tmp_path / "commands" / "command_keys.json"]

    def refuse(self, keys, **kw):
        raise PermissionError("access denied")

    monkeypatch.setattr(PinnedCommandKeys, "pin", refuse)
    warnings = []
    logger = SimpleNamespace(warning=lambda message, *args: warnings.append(message % args))
    enrollment._pin_command_keys(store, ({"key_id": "k"},), verify=True, logger=logger)
    assert "access denied" in warnings[0]
