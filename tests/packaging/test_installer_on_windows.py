"""The Chocolatey scripts run for real, with Program Files and ProgramData moved to a temporary folder.

They write HKLM\\SOFTWARE\\LabMango\\Agent, so this runs only on a CI computer.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from prj.config.builder.extension.setup_file_generator import generate_setup_file

TOOLS = Path(__file__).resolve().parents[2] / "prj" / "config" / "nuget" / "tools"
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not os.environ.get("CI"), reason="needs a Windows CI run")
TOKENS = {
    "PACKAGE_ID": "labmango",
    "APP_NAME": "LabMangoCiTest",
    "APP_DISPLAY_NAME": "Lab Mango CI Test",
    "SERVICE_NAME": "LabMangoCiTestAgent",
    "ZIP_NAME": "app.zip",
    "VERSION": "0.0.1",
}
STUBS = """
$Env:ProgramFiles = '{programs}'; ${{Env:ProgramFiles(x86)}} = $null; $Env:ProgramW6432 = $null
$Env:ProgramData = '{data}'
function Get-PackageParameters {{ return @{{ {params} }} }}
function Install-ChocolateyPath {{ }}
function Install-BinFile {{ }}
function Uninstall-BinFile {{ }}
. '{script}'
"""


@pytest.fixture
def run(tmp_path):
    programs, data, tools = tmp_path / "Program Files", tmp_path / "ProgramData", tmp_path / "tools"
    for folder in (programs, data / "LabMangoCiTest" / "agent", tools):
        folder.mkdir(parents=True)
    for name in ("chocolateyinstall.ps1", "chocolateyuninstall.ps1"):
        text = (TOOLS / name).read_text(encoding="utf-8-sig")
        for token, value in TOKENS.items():
            text = text.replace("{{" + token + "}}", value)
        (tools / name).write_text(text, encoding="utf-8-sig")
    with zipfile.ZipFile(tools / "app.zip", "w") as archive:
        archive.write(Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", "LabMangoCiTest.exe")

    def execute(script: str, params: str = "") -> subprocess.CompletedProcess:
        wrapper = tmp_path / "run.ps1"
        wrapper.write_text(
            STUBS.format(programs=programs, data=data, params=params, script=tools / script), encoding="utf-8-sig"
        )
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
            capture_output=True,
            text=True,
            timeout=180,
            env={name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"},
        )

    yield execute, programs / "LabMangoCiTest", data / "LabMangoCiTest"
    subprocess.run(["reg", "delete", r"HKLM\\SOFTWARE\\LabMangoCiTest", "/f"], capture_output=True)


QUIET = "Mode='None'; NoDesktopShortcut=$true; NoStartMenuShortcut=$true"


def test_a_planted_manifest_changes_nothing(run, tmp_path):
    execute, target, data = run
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    planted = {"installPath": str(victim), "mode": "Service", "desktopLink": str(victim / "keep.txt")}
    (data / "install_manifest.json").write_text(json.dumps(planted), encoding="utf-8")

    installed = execute("chocolateyinstall.ps1", QUIET)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    assert (target / "LabMangoCiTest.exe").is_file()
    assert not list(target.parent.glob("*_stage_*"))

    removed = execute("chocolateyuninstall.ps1")
    assert removed.returncode == 0, removed.stdout + removed.stderr
    assert not target.exists()
    assert (victim / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_an_upgrade_and_uninstall_find_an_allowed_custom_path(run, tmp_path):
    execute, target, _ = run
    custom = tmp_path / "Lab Tools" / "LabMango"
    refused = execute("chocolateyinstall.ps1", f"{QUIET}; InstallPath='{custom}'")
    assert refused.returncode != 0 and not custom.exists()
    allowed = execute("chocolateyinstall.ps1", f"{QUIET}; InstallPath='{custom}'; AllowCustomPath=$true")
    assert allowed.returncode == 0, allowed.stdout + allowed.stderr
    upgraded = execute("chocolateyinstall.ps1", "NoDesktopShortcut=$true; NoStartMenuShortcut=$true")
    assert upgraded.returncode == 0, upgraded.stdout + upgraded.stderr
    assert (custom / "LabMangoCiTest.exe").is_file() and not target.exists()
    assert execute("chocolateyuninstall.ps1").returncode == 0
    assert not custom.exists()


def test_a_lab_pc_gets_the_app_and_the_service_and_an_upgrade_keeps_a_chosen_mode(run):
    execute, _, _ = run
    links = "NoDesktopShortcut=$true; NoStartMenuShortcut=$true"
    fresh = execute("chocolateyinstall.ps1", links)
    assert fresh.returncode == 0 and "mode=Both" in fresh.stdout, fresh.stdout + fresh.stderr
    chosen = execute("chocolateyinstall.ps1", f"{links}; Mode='Desktop'")
    assert "mode=Desktop" in chosen.stdout, chosen.stdout + chosen.stderr
    assert "mode=Desktop" in execute("chocolateyinstall.ps1", links).stdout


def test_other_folders_are_not_emptied(run, tmp_path):
    execute, _, _ = run
    other = tmp_path / "documents"
    other.mkdir()
    (other / "keep.txt").write_text("keep", encoding="utf-8")
    result = execute("chocolateyinstall.ps1", f"{QUIET}; InstallPath='{other}'; AllowCustomPath=$true")
    assert result.returncode != 0 and (other / "keep.txt").exists()
    result = execute("chocolateyuninstall.ps1", f"InstallPath='{other}'")
    assert result.returncode == 0 and (other / "keep.txt").exists()


def test_purge_does_not_follow_links(run, tmp_path):
    execute, _, data = run
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    link = data / "agent" / "keys"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(victim)], check=True, capture_output=True)
    result = execute("chocolateyuninstall.ps1", "PurgeState=$true")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (data / "agent").exists() and (victim / "keep.txt").exists()


def test_the_exit_code_of_the_agent_reaches_the_script(run):
    execute, _, _ = run
    params = f"{QUIET}; EnrollUrl='https://x.example'; AgentUid='u'; Grant='eg_x'"
    result = execute("chocolateyinstall.ps1", params)  # whoami.exe refuses these arguments with exit code 1
    assert result.returncode != 0
    assert "exit code 1" in " ".join((result.stdout + result.stderr).split())


def test_an_interrupted_copy_is_repaired_in_the_default_folder(run):
    execute, target, _ = run
    target.mkdir()
    (target / "half.dll").write_text("half", encoding="utf-8")  # the program itself is missing
    result = execute("chocolateyinstall.ps1", QUIET)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (target / "LabMangoCiTest.exe").is_file() and not (target / "half.dll").exists()


@pytest.mark.parametrize("mode", ["desktop", "service"])
def test_setup_refuses_a_folder_outside_program_files(tmp_path, mode):
    app = tmp_path / "Lab Mango (x86)" / "LabMangoCiTest"
    generate_setup_file("LabMangoCiTest", app / "_internal", service_name="LabMangoCiTestAgent")
    (app / "LabMangoCiTest.exe").write_bytes(b"not a program")

    def setup(program_files: Path, *arguments: str) -> str:
        # Set by the script itself: Windows gives a new process its own values of these variables.
        wrapper = tmp_path / "run.bat"
        wrapper.write_text(
            "\n".join(
                (
                    "@echo off",
                    f'set "ProgramFiles={program_files}"',
                    'set "ProgramFiles(x86)="',
                    'set "ProgramW6432="',
                    f'call "{app / "_internal" / "setup.bat"}" {" ".join(arguments)} --quiet',
                )
            ),
            encoding="utf-8",
        )
        done = subprocess.run(["cmd", "/d", "/c", str(wrapper)], capture_output=True, text=True, timeout=60)
        assert "Configuring LabMangoCiTest" in done.stdout, done.stdout + done.stderr
        return done.stdout

    refused = "Refusing to set up a program outside Program Files"
    assert refused in setup(tmp_path / "Program Files", "install", "--mode", mode)
    assert refused in setup(tmp_path / "Lab Mango (x86)" / "Lab", "install", "--mode", mode)
    # Accepted, then stopped: the program is none. Only the service mode, which leaves no scheduled task behind.
    if mode == "service":
        assert refused not in setup(tmp_path / "lab mango (X86)", "install", "--mode", mode)
        assert refused not in setup(tmp_path / "x", "install", "--mode", mode, "--allow-custom-path")
