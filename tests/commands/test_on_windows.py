"""The parts only Windows can answer: real cmd and PowerShell, real rights on the service's folder."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from src.core import winsys
from src.core.agent_api import desktop_identity
from src.core.agent_api.identity import AgentIdentity, FileKeyStore
from src.core.agent_api.signing import AgentKey
from src.core.commands.os_hooks import run_command_line
from tests.fakes import AGENT_UID

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


def test_cmd_runs_the_line_as_typed():
    result = run_command_line("cmd", 'echo "a b" & echo c^&d & exit /b 3', 60)
    assert result["exit_code"] == 3 and not result["is_timed_out"]
    assert [line.strip() for line in result["stdout"].splitlines()] == ['"a b"', "c&d"]


def test_cmd_keeps_stderr_apart():
    result = run_command_line("cmd", "dir C:\\no-such-folder-here", 60)
    assert result["exit_code"] != 0 and result["stderr"].strip()


def test_powershell_quotes_lines_and_unicode():
    result = run_command_line("powershell", '$x = "é ü 漢"\nWrite-Output "$x \'q\'"\nexit 4', 120)
    assert result["exit_code"] == 4, result
    assert result["stdout"].strip().lstrip("\ufeff") == "é ü 漢 'q'"


def test_a_timeout_kills_the_children_too():
    started = time.monotonic()
    result = run_command_line("cmd", "echo early & ping -n 60 127.0.0.1 > nul", 5)
    assert result["is_timed_out"] and "early" in result["stdout"]
    assert time.monotonic() - started < 40


def test_a_background_program_does_not_hold_up_the_result():
    started = time.monotonic()
    result = run_command_line("cmd", "start /b ping -n 40 127.0.0.1 & echo done", 60)
    assert "done" in result["stdout"] and not result["is_timed_out"]
    assert time.monotonic() - started < 30


def test_users_cannot_write_to_the_service_folder_or_above_it():
    """Rights are checked by SID, so the test does not depend on the language of Windows."""
    folder = winsys.service_home()
    existing = [path for path in folder.parents if path.exists() and len(path.parts) > 1]
    assert existing, folder
    script = (
        "$bad = 'S-1-1-0','S-1-5-11','S-1-5-32-545','S-1-5-4';"
        "$write = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,"
        "ChangePermissions,TakeOwnership';"
        "foreach ($p in $args) { foreach ($r in (Get-Acl -LiteralPath $p).GetAccessRules($true, $true,"
        " [Security.Principal.SecurityIdentifier])) {"
        " if ($r.AccessControlType -eq 'Allow' -and $bad -contains $r.IdentityReference.Value"
        ' -and ($r.FileSystemRights -band $write)) { "$p $($r.IdentityReference.Value) $($r.FileSystemRights)" } } }'
    )
    quoted = ",".join("'" + str(path) + "'" for path in existing if _below_windows(path))
    done = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script.replace("$args", f"@({quoted})")],
        capture_output=True,
        text=True,
        timeout=120,
        # PowerShell 7 (the CI shell) leaves its own module path here, which Windows PowerShell cannot load from.
        env={name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"},
    )
    assert done.returncode == 0 and not done.stderr.strip(), done.stderr
    assert done.stdout.strip() == ""


def _below_windows(path: Path) -> bool:
    return str(path).lower().startswith(str(Path(winsys.system_directory()).parent).lower())


def _rights(path: str, provider: str = "") -> set[str]:
    done = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"(Get-Item -LiteralPath '{provider}{path}').GetAccessControl().GetAccessRules($true, $true,"
            " [Security.Principal.SecurityIdentifier]) | % { $_.IdentityReference.Value + ' ' +"
            " [string]($_.FileSystemRights) + [string]($_.RegistryRights) }",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env={name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"},
    )
    assert done.returncode == 0 and not done.stderr.strip(), done.stderr
    return {line.strip() for line in done.stdout.splitlines() if line.strip()}


def test_only_administrators_get_rights_on_the_service_key(tmp_path):
    FileKeyStore(tmp_path / "keys", for_service=True).save(AGENT_UID, AgentKey.generate())
    rights = _rights(tmp_path / "keys" / f"{AGENT_UID}.key")
    assert {line.split()[0] for line in rights} == {"S-1-5-18", "S-1-5-32-544"}


def test_users_can_read_but_not_change_the_desktop_apps_identity(monkeypatch):
    monkeypatch.setattr(desktop_identity, "REGISTRY_KEY", r"SOFTWARE\LabMangoCiTest\DesktopApp")
    key = AgentKey.generate()
    identity = AgentIdentity(AGENT_UID, "https://b.example", "b", "software", key.public_key_sha256, state="enrolled")
    try:
        desktop_identity.save_managed(identity, key)
        assert desktop_identity.load_managed()[0] == identity
        rights = _rights(desktop_identity.REGISTRY_KEY, "HKLM:\\")
        assert {line for line in rights if line.startswith("S-1-5-32-545")} == {"S-1-5-32-545 ReadKey"}
        assert not any(line.startswith(("S-1-1-0", "S-1-5-11", "S-1-5-4 ")) for line in rights)
    finally:
        desktop_identity.clear_managed()
    assert desktop_identity.load_managed() is None
