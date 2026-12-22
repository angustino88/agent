"""The Chocolatey scripts and setup.bat run for real on Windows, in a shared folder directly below ``C:\\``.

Program Files and ProgramData are moved there too. The scripts write ``HKLM\\SOFTWARE\\LabMangoCiTest``, a service and a
scheduled task, so this runs only on a CI computer.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path

import pytest

from prj.config.builder.extension.setup_file_generator import generate_setup_file
from src.core.program_folder import ADMINISTRATORS, _open, _security

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "prj" / "config" / "nuget" / "tools"
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not os.environ.get("CI"), reason="needs a Windows CI run")
APP, SERVICE = "LabMangoCiTest", "LabMangoCiTestAgent"
RUN_KEY = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
TOKENS = {
    "PACKAGE_ID": "labmango",
    "APP_NAME": APP,
    "APP_DISPLAY_NAME": "Lab Mango CI Test",
    "SERVICE_NAME": SERVICE,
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
# A real .exe that runs this repository's agent as if it were the built program.
PROGRAM = r"""
using System; using System.Diagnostics;
class Program {
  static int Main(string[] a) {
    if (Array.IndexOf(a, "run-windows-service") >= 0) return 1;  // no real service: Windows need not wait for it
    if (Environment.GetEnvironmentVariable("CI_CRASH_ON") == (a.Length > 1 ? a[1] : "")) return -1073741515;
    var self = Process.GetCurrentProcess().MainModule.FileName;
    var line = "\"LAUNCHER\" \"" + self + "\"";
    foreach (var x in a) line += " \"" + x + "\"";
    var i = new ProcessStartInfo(@"PYTHON", line) { UseShellExecute = false };
    using (var p = Process.Start(i)) { p.WaitForExit(); return p.ExitCode; }
  }
}
"""
LAUNCHER = """
import sys
sys.path.insert(0, {root!r})
import pywintypes, win32file, win32net, win32security  # they look for their DLLs elsewhere in a built program
sys.frozen, sys.executable = True, sys.argv[1]
from src.agent_cli import main
sys.exit(main(sys.argv[2:]))
"""


def powershell(script: Path, **extra) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
        capture_output=True,
        text=True,
        timeout=180,  # with the module path of PowerShell 7, which CI runs in, as an administrator may
        **extra,
    )


def execute_quietly(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


def is_service() -> bool:
    return execute_quietly("sc", "query", SERVICE).returncode == 0


@pytest.fixture(scope="session")
def program(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("program")
    launcher = folder / "launcher.py"
    launcher.write_text(LAUNCHER.format(root=str(ROOT)), encoding="utf-8")
    source = PROGRAM.replace("LAUNCHER", str(launcher).replace("\\", "\\\\")).replace("PYTHON", sys.executable)
    (folder / "program.cs").write_text(source, encoding="utf-8")
    target = folder / f"{APP}.exe"
    build = folder / "build.ps1"
    build.write_text(
        f"Add-Type -Path '{folder / 'program.cs'}' -OutputAssembly '{target}' -OutputType ConsoleApplication",
        encoding="utf-8",
    )
    environment = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    built = powershell(build, env=environment)
    assert target.is_file(), built.stdout + built.stderr
    return target


@pytest.fixture
def base():
    """Below ``C:\\``, where every signed-in user may change it: the situation of a central tool folder."""
    folder = Path(os.environ["SystemDrive"] + "\\", f"LabMangoCi_{uuid.uuid4().hex[:8]}")
    folder.mkdir()
    execute_quietly("icacls", str(folder), "/grant", "*S-1-5-11:(OI)(CI)M")
    yield folder
    execute_quietly("sc", "delete", SERVICE)
    deadline = time.monotonic() + 40  # Windows keeps it while a start is still pending
    while is_service() and time.monotonic() < deadline:
        time.sleep(0.5)
    execute_quietly("schtasks", "/delete", "/tn", APP, "/f")
    execute_quietly("reg", "delete", RUN_KEY, "/v", APP, "/f")
    execute_quietly("reg", "delete", rf"HKLM\SOFTWARE\{APP}", "/f")
    execute_quietly("cmd", "/c", "rd", "/s", "/q", str(folder))


@pytest.fixture
def run(base, program):
    programs, data, tools = base / "Program Files", base / "ProgramData", base / "tools"
    for folder in (programs, data / APP / "agent", tools):
        folder.mkdir(parents=True)
    generate_setup_file(APP, tools / "bundle", service_name=SERVICE)
    with zipfile.ZipFile(tools / "app.zip", "w") as archive:
        archive.write(program, f"{APP}.exe")
        archive.write(tools / "bundle" / "setup.bat", "_internal/setup.bat")
    digest = hashlib.sha256((tools / "app.zip").read_bytes()).hexdigest()
    for name in ("chocolateyinstall.ps1", "chocolateyuninstall.ps1"):
        text = (TOOLS / name).read_text(encoding="utf-8")
        for token, value in {**TOKENS, "ZIP_SHA256": digest}.items():
            text = text.replace("{{" + token + "}}", value)
        (tools / name).write_text(text, encoding="utf-8")  # as in the package: no byte order mark
    assert execute_quietly("reg", "query", rf"HKLM\SOFTWARE\{APP}\Agent").returncode != 0, "left by an earlier test"

    def execute(script: str, params: str = "", **environment: str) -> subprocess.CompletedProcess:
        wrapper = base / "run.ps1"
        wrapper.write_text(
            STUBS.format(programs=programs, data=data, params=params, script=tools / script), encoding="utf-8-sig"
        )
        return powershell(wrapper, env={**os.environ, **environment})

    return execute, programs / APP, data / APP


INSTALL, UNINSTALL = "chocolateyinstall.ps1", "chocolateyuninstall.ps1"
LINKS = "NoDesktopShortcut=$true; NoStartMenuShortcut=$true"
QUIET = f"Mode='None'; {LINKS}"


def ok(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def refused(result: subprocess.CompletedProcess) -> str:
    assert result.returncode != 0, result.stdout
    return " ".join((result.stdout + result.stderr).split())


def test_a_planted_manifest_changes_nothing(run, base):
    execute, target, data = run
    victim = base / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    planted = {"installPath": str(victim), "mode": "Service", "desktopLink": str(victim / "keep.txt")}
    (data / "install_manifest.json").write_text(json.dumps(planted), encoding="utf-8")
    ok(execute(INSTALL, QUIET))
    assert (target / f"{APP}.exe").is_file()
    assert not list(target.parent.glob("*_stage_*"))
    ok(execute(UNINSTALL))
    assert not target.exists()
    assert (victim / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_the_default_install_in_a_shared_folder_upgrade_and_uninstall(run, base):
    execute, target, _ = run
    custom = base / "Lab Tools" / "LabMango"
    # Not "Both" with its immediate start: this stand-in program is no real Windows service.
    installed = ok(execute(INSTALL, f"{LINKS}; Mode='Both'; InstallPath='{custom}'"))
    assert f"cannot rename or delete {base} itself" in installed, installed
    assert is_service()
    for path in (custom, *custom.rglob("*")):
        with _open(path) as handle:
            assert _security(path, handle)[0] == ADMINISTRATORS
    assert execute_quietly("schtasks", "/query", "/tn", APP).returncode == 0
    (custom / "_internal" / "old.dll").write_text("old", encoding="utf-8")
    upgraded = execute(INSTALL, LINKS)  # finds path and mode; the start of the stand-in service fails
    assert "mode=Both" in upgraded.stdout, upgraded.stdout + upgraded.stderr
    assert (custom / f"{APP}.exe").is_file() and not (custom / "_internal" / "old.dll").exists()
    assert not target.exists()
    ok(execute(UNINSTALL))
    assert not custom.exists() and not is_service()
    assert execute_quietly("schtasks", "/query", "/tn", APP).returncode != 0
    assert execute_quietly("reg", "query", RUN_KEY, "/v", APP).returncode != 0


def test_the_mode_is_kept_and_a_second_path_is_refused(run, base):
    execute, _, _ = run
    ok(execute(INSTALL, f"{LINKS}; Mode='Desktop'"))
    assert "mode=Desktop" in ok(execute(INSTALL, LINKS))
    assert "already installed in" in refused(execute(INSTALL, f"{LINKS}; InstallPath='{base / 'second'}'"))


@pytest.mark.parametrize("content", ["keep.txt", f"{APP}.exe"])
def test_folders_with_other_files_are_not_touched(run, base, content):
    execute, _, _ = run
    other = base / "documents"
    other.mkdir()
    (other / content).write_text("keep", encoding="utf-8")
    assert "cannot be used" in refused(execute(INSTALL, f"{QUIET}; InstallPath='{other}'"))
    ok(execute(UNINSTALL))
    assert (other / content).read_text(encoding="utf-8") == "keep"


def test_tools_added_to_the_program_folder_later_survive(run, base):
    execute, _, _ = run
    shared = base / "Central"
    ok(execute(INSTALL, f"{QUIET}; InstallPath='{shared}'"))
    (shared / "OtherTool").mkdir()
    assert "cannot be used" in refused(execute(INSTALL, LINKS))
    ok(execute(UNINSTALL))
    assert (shared / "OtherTool").is_dir() and not (shared / f"{APP}.exe").exists()


@pytest.mark.parametrize("path", ["C:", "C:\\", r"\\server\share\x", "LabMango"])
def test_paths_that_are_no_folder_are_refused(run, path):
    execute, _, _ = run
    assert "not a folder on a local disk" in refused(execute(INSTALL, f"{QUIET}; InstallPath='{path}'"))


def test_a_refused_upgrade_starts_the_installed_service_again(run, base):
    execute, _, _ = run
    own = base / "Central"
    ok(execute(INSTALL, f"{LINKS}; Mode='Service'; InstallPath='{own}'"))
    (own / "OtherTool").mkdir()
    assert "starting its service again" in refused(execute(INSTALL, LINKS))
    assert (own / f"{APP}.exe").is_file()


def test_the_program_stays_while_windows_still_has_the_service(run):
    import win32service

    execute, target, _ = run
    ok(execute(INSTALL, f"{LINKS}; Mode='Service'"))
    manager = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_CONNECT)
    held = win32service.OpenService(manager, SERVICE, win32service.SERVICE_QUERY_STATUS)  # as services.msc does
    try:
        assert "did not remove the service" in refused(execute(UNINSTALL))
        assert (target / f"{APP}.exe").is_file()
    finally:
        win32service.CloseServiceHandle(held)
        win32service.CloseServiceHandle(manager)
    ok(execute(UNINSTALL))
    assert not target.exists()


def test_purge_does_not_follow_links(run, base):
    execute, _, data = run
    victim = base / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    link = data / "agent" / "keys"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(victim)], check=True, capture_output=True)
    ok(execute(UNINSTALL, "PurgeState=$true"))
    assert not (data / "agent").exists() and (victim / "keep.txt").exists()


def test_a_failed_enrollment_stops_the_install_and_a_second_try_starts_the_service(run):
    execute, target, _ = run
    params = f"{LINKS}; EnrollUrl='https://x.invalid'; AgentUid='{uuid.uuid4()}'; Grant='eg_x'"
    assert "enrollment failed with exit code" in refused(execute(INSTALL, params))
    assert (target / f"{APP}.exe").is_file() and not is_service()
    assert "--start" in execute(INSTALL, LINKS).stdout


def test_an_interrupted_copy_is_repaired(run):
    execute, target, _ = run
    ok(execute(INSTALL, QUIET))
    (target / f"{APP}.exe").unlink()
    (target / "_internal" / "half.dll").write_text("half", encoding="utf-8")
    ok(execute(INSTALL, QUIET))
    assert (target / f"{APP}.exe").is_file() and not (target / "_internal" / "half.dll").exists()


# ---------------------------------------------------------------- setup.bat


@pytest.fixture
def unpacked(base, program):
    """The ZIP unpacked by hand in a folder that only administrators can change."""
    from src.core.program_folder import prepare_program_folder

    app = base / "Lab Mango (x86)" / APP
    prepare_program_folder(app, program=f"{APP}.exe")
    generate_setup_file(APP, app / "_internal", service_name=SERVICE)
    (app / f"{APP}.exe").write_bytes(program.read_bytes())
    return app


def setup(app: Path, *arguments: str, **environment: str) -> subprocess.CompletedProcess:
    script = str(app / "_internal" / "setup.bat")
    return subprocess.run(
        [script, *arguments, "--quiet"], capture_output=True, text=True, timeout=60, env={**os.environ, **environment}
    )


def test_setup_registers_both_parts_and_removes_them(unpacked):
    for _ in range(2):  # a second run finds this same copy and repeats
        ok(setup(unpacked, "install"))
    task = execute_quietly("schtasks", "/query", "/tn", APP, "/xml").stdout
    assert str(unpacked / f"{APP}.exe") in task and "HighestAvailable" not in task
    assert is_service()
    ok(setup(unpacked, "uninstall"))
    assert not is_service() and execute_quietly("schtasks", "/query", "/tn", APP).returncode != 0


@pytest.mark.parametrize("mode", ["desktop", "service", "both"])
def test_setup_refuses_a_folder_users_can_change(unpacked, mode):
    execute_quietly("icacls", str(unpacked), "/grant", "*S-1-5-32-545:(OI)(CI)M")
    done = setup(unpacked, "install", "--mode", mode)
    assert done.returncode == 4 and "Users can change" in done.stderr, done.stdout + done.stderr
    assert not is_service() and execute_quietly("schtasks", "/query", "/tn", APP).returncode != 0


def test_a_program_that_crashes_is_not_reported_as_installed(unpacked):
    done = setup(unpacked, "install", CI_CRASH_ON="install")
    assert done.returncode == 1 and "Service installation failed" in done.stdout, done.stdout + done.stderr
    assert execute_quietly("schtasks", "/query", "/tn", APP).returncode != 0  # the service comes first


def test_setup_does_not_run_beside_another_copy(unpacked):
    execute_quietly("reg", "add", RUN_KEY, "/v", APP, "/d", rf'"C:\old\{APP}.exe"', "/f")
    done = setup(unpacked, "install")
    assert done.returncode == 3 and "already set up from another folder" in done.stdout, done.stdout + done.stderr
