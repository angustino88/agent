import hashlib
import importlib.util
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from prj.config.builder.build_config import BuildConfig
from prj.config.builder.build_extension import BuildExtension
from prj.config.builder.extension.setup_file_generator import generate_setup_file
from prj.config.version.version_config import VersionConfig

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_build_nuget_module():
    script_path = REPO_ROOT / "tools" / "build" / "scripts" / "build_nuget.py"
    spec = importlib.util.spec_from_file_location("build_nuget_under_test", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_generate_setup_file_produces_hardened_crlf_batch_script(tmp_path):
    out_path = generate_setup_file(
        "LabMango",
        tmp_path,
        app_display_name="Lab Mango",
        app_version="2.7.0",
        service_name="LabMangoAgent",
    )
    assert out_path == tmp_path / "setup.bat"
    raw = out_path.read_bytes()
    assert b"\r\n" in raw
    text = raw.decode("utf-8")

    # No leftover template placeholders
    assert "{{" not in text and "}}" not in text

    # Extract the echoed Task Scheduler XML block, unescape cmd.exe carets (^<, ^>, ^?), and parse it as real XML.
    xml_lines: list[str] = []
    in_xml = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("echo ^<?xml"):
            in_xml = True
        if in_xml:
            payload = stripped.removeprefix("echo ").replace("^<", "<").replace("^>", ">").replace("^?", "?")
            xml_lines.append(payload)
            if stripped.endswith("^</Task^>"):
                break
    assert xml_lines, "Task Scheduler XML block not found in setup.bat"
    xml_doc = "\n".join(xml_lines)
    assert xml_doc.startswith('<?xml version="1.0"?>')  # schtasks refuses a file that names UTF-8
    assert "UTF-16" not in xml_doc

    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    root = ET.fromstring(xml_doc)
    assert root.findtext("t:Settings/t:ExecutionTimeLimit", namespaces=ns) == "PT0S"
    assert root.findtext("t:Settings/t:DisallowStartIfOnBatteries", namespaces=ns) == "false"
    assert root.findtext("t:Settings/t:StopIfGoingOnBatteries", namespaces=ns) == "false"
    assert root.findtext("t:Settings/t:MultipleInstancesPolicy", namespaces=ns) == "IgnoreNew"
    assert root.find("t:Triggers/t:LogonTrigger", namespaces=ns) is not None
    state_changes = {el.text for el in root.findall("t:Triggers/t:SessionStateChangeTrigger/t:StateChange", ns)}
    assert state_changes == {"ConsoleConnect", "RemoteConnect"}

    assert r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run" in text
    assert r'"\"%EXEC_FILE%\""' in text

    # CLI modes + legacy -1 compatibility + Windows Service hook + unattended quiet mode
    assert '"-1"' in text
    assert '"uninstall"' in text
    assert '"--mode"' in text
    assert 'set "MODE=both"' in text  # remote commands need the service
    assert '"--service"' in text
    assert '"--quiet"' in text
    assert "service install" in text
    assert "service uninstall" in text
    assert 'set "SERVICE_NAME=LabMangoAgent"' in text


def test_generate_setup_file_fails_on_unresolved_placeholder(tmp_path):
    bad_template = tmp_path / "bad_setup.bat"
    bad_template.write_text("echo {{APP_NAME}} {{UNKNOWN_TOKEN}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="UNKNOWN_TOKEN"):
        generate_setup_file("LabMango", tmp_path / "out", template_path=bad_template)


def test_build_extension_after_generates_setup_bat(tmp_path):
    ext = BuildExtension(str(tmp_path), "LabMango", "2.7.0", [])
    ext.after()
    generated = tmp_path / "setup.bat"
    assert generated.exists()
    content = generated.read_text(encoding="utf-8")
    assert 'set "APP_NAME=LabMango"' in content
    assert 'set "APP_VERSION=2.7.0"' in content


def test_build_nuget_end_to_end_packs_valid_opc_nupkg_with_sha256(tmp_path):
    build_nuget_mod = _load_build_nuget_module()
    version = str(VersionConfig.APP_VERSION)
    app_name = str(BuildConfig.APP_NAME)
    package_id = str(BuildConfig.NUGET_PACKAGE_ID)

    # Create a realistic built application ZIP containing LabMango.exe and _internal/setup.bat
    bundle_dir = tmp_path / "bundle"
    internal_dir = bundle_dir / "_internal"
    internal_dir.mkdir(parents=True)
    (bundle_dir / f"{app_name}.exe").write_bytes(b"MZ-fake-exe-payload")
    generate_setup_file(app_name, internal_dir, app_display_name=BuildConfig.APP_DISPLAY_NAME, app_version=version)

    zip_path = tmp_path / f"{app_name}-{version}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(bundle_dir).as_posix())

    expected_sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    out_dir = tmp_path / "dist"

    nupkg_path = build_nuget_mod.build_nuget(
        zip_path=zip_path,
        output_dir=out_dir,
        pack_tool="python",
    )

    assert nupkg_path is not None and nupkg_path.exists()
    assert nupkg_path.name == f"{package_id}.{version}.nupkg"
    assert not (out_dir / "_nuget_staging").exists()

    with zipfile.ZipFile(nupkg_path, "r") as pkg:
        names = set(pkg.namelist())
        assert "[Content_Types].xml" in names
        assert "_rels/.rels" in names
        assert f"{package_id}.nuspec" in names
        assert f"tools/{app_name}-{version}.zip" in names
        assert "tools/chocolateybeforemodify.ps1" in names
        assert "tools/chocolateyinstall.ps1" in names
        assert "tools/chocolateyuninstall.ps1" in names
        assert "tools/VERIFICATION.txt" in names
        assert "tools/LICENSE.txt" in names

        # Validate rendered nuspec XML
        nuspec_xml = pkg.read(f"{package_id}.nuspec").decode("utf-8")
        assert "{{" not in nuspec_xml
        root = ET.fromstring(nuspec_xml)
        ns = {"n": "http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd"}
        assert root.findtext("n:metadata/n:id", namespaces=ns) == package_id
        assert root.findtext("n:metadata/n:version", namespaces=ns) == version

        # Validate chocolateyinstall.ps1 has SHA-256, zero unresolved tokens, no stale copy-paste
        install_ps1 = pkg.read("tools/chocolateyinstall.ps1").decode("utf-8")
        assert "{{" not in install_ps1
        assert expected_sha256 in install_ps1
        assert "Binary Viewer" not in install_ps1
        assert "HexView" not in install_ps1
        assert "Install-BinFile" in install_ps1
        assert "LABMANGO_AGENT_GRANT" in install_ps1

        # Validate chocolateybeforemodify.ps1 stops service & process
        before_ps1 = pkg.read("tools/chocolateybeforemodify.ps1").decode("utf-8")
        assert "{{" not in before_ps1
        assert "Stop-Service" in before_ps1
        assert "LabMangoAgent" in before_ps1

        # Validate chocolateyuninstall.ps1 recovers manifest and cleans shim/service
        uninstall_ps1 = pkg.read("tools/chocolateyuninstall.ps1").decode("utf-8")
        assert "{{" not in uninstall_ps1
        assert r"HKLM:\SOFTWARE\$appName\Agent" in uninstall_ps1
        assert "Uninstall-BinFile" in uninstall_ps1
        assert "setup.bat" not in uninstall_ps1  # nothing from the program folder is run

        # Validate VERIFICATION.txt contains real checksum & no template boilerplate
        verification = pkg.read("tools/VERIFICATION.txt").decode("utf-8")
        assert expected_sha256 in verification
        assert "DELETE ABOVE THIS LINE" not in verification


def test_build_nuget_rejects_zip_missing_exe_or_setup(tmp_path):
    build_nuget_mod = _load_build_nuget_module()

    empty_zip = tmp_path / "LabMango-2.7.0.zip"
    with zipfile.ZipFile(empty_zip, "w") as zf:
        zf.writestr("README.txt", "nothing here")

    with pytest.raises(ValueError, match="LabMango.exe"):
        build_nuget_mod.validate_zip_archive(empty_zip, "LabMango")

    no_setup_zip = tmp_path / "LabMango-2.7.0-nosetup.zip"
    with zipfile.ZipFile(no_setup_zip, "w") as zf:
        zf.writestr("LabMango.exe", b"MZ")

    with pytest.raises(ValueError, match="setup.bat"):
        build_nuget_mod.validate_zip_archive(no_setup_zip, "LabMango", require_setup=True)


def test_build_config_excludes_tkinter_runtime_hook():
    """PySide6 app must exclude tkinter/_tkinter so pyi_rth__tkinter is never bundled."""
    excluded = set(BuildConfig.EXCLUDE)
    assert "tkinter" in excluded
    assert "_tkinter" in excluded


def test_the_package_scripts_are_plain_ascii():
    """Windows PowerShell reads a script without a byte order mark in the old code page, where a long dash ends a string."""
    for script in (Path(__file__).resolve().parents[2] / "prj" / "config" / "nuget" / "tools").glob("*.ps1"):
        assert script.read_bytes().isascii(), script.name
