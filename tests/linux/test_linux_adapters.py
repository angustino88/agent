import importlib.util
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from src.core.licensing.probes import default_allowed_roots
from src.core.monitoring import WatchList, build_linux_usb_pnp_id, is_port_bound, scan_sysfs_usb
from src.utils import remote_desktop as rd_mod
from src.utils.remote_desktop import RemoteDesktop
from src.utils.single_instance import InstanceScope, SingleInstance

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_build_linux_module():
    script_path = REPO_ROOT / "tools" / "build" / "scripts" / "build_linux.py"
    spec = importlib.util.spec_from_file_location("build_linux_under_test", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_scan_sysfs_usb_builds_portable_and_port_bound_pnp_ids(tmp_path):
    sysfs = tmp_path / "devices"
    sysfs.mkdir()

    # 1. USB instrument with serial (portable across Windows & Linux)
    d1 = sysfs / "1-2"
    d1.mkdir()
    (d1 / "idVendor").write_text("1248\n", encoding="utf-8")
    (d1 / "idProduct").write_text("1073\n", encoding="utf-8")
    (d1 / "serial").write_text("007113-585343\n", encoding="utf-8")
    (d1 / "manufacturer").write_text("Vector\n", encoding="utf-8")
    (d1 / "product").write_text("VN1640A\n", encoding="utf-8")
    (d1 / "bDeviceClass").write_text("00\n", encoding="utf-8")

    # 2. USB device without serial (port-bound, contains '&')
    d2 = sysfs / "1-2.1"
    d2.mkdir()
    (d2 / "idVendor").write_text("046d\n", encoding="utf-8")
    (d2 / "idProduct").write_text("c52b\n", encoding="utf-8")
    (d2 / "product").write_text("Logitech Receiver\n", encoding="utf-8")
    (d2 / "bDeviceClass").write_text("00\n", encoding="utf-8")

    # 3. Entries that MUST be skipped: root hub, hub class 09, USB interface
    from src.core.monitoring.linux_usb import _is_usb_device_dir

    assert _is_usb_device_dir("1-2") is True
    assert _is_usb_device_dir("1-2.1") is True
    assert _is_usb_device_dir("usb1") is False
    assert _is_usb_device_dir("1-2:1.0") is False

    skip_entries = [("usb1", "09"), ("1-1", "09")]
    if os.name == "posix":
        # Windows NTFS forbids ':' in directory names.
        skip_entries.append(("1-2:1.0", "00"))
    for skip_name, cls in skip_entries:
        s = sysfs / skip_name
        s.mkdir()
        (s / "idVendor").write_text("1d6b\n", encoding="utf-8")
        (s / "idProduct").write_text("0002\n", encoding="utf-8")
        (s / "bDeviceClass").write_text(f"{cls}\n", encoding="utf-8")

    found = scan_sysfs_usb(sysfs)
    assert len(found) == 2

    pnp_ids = {d.pnp_id: d for d in found.values()}
    assert "USB\\VID_1248&PID_1073\\007113-585343" in pnp_ids
    vec = pnp_ids["USB\\VID_1248&PID_1073\\007113-585343"]
    assert vec.name == "Vector VN1640A"
    assert not is_port_bound(vec.pnp_id)

    port_id = build_linux_usb_pnp_id("046d", "c52b", port_path="1-2.1")
    assert port_id in pnp_ids
    assert is_port_bound(port_id)

    # Confirm WatchList matches Linux sysfs devices identically to Windows WMI devices
    wl = WatchList.from_policy(
        [
            {
                "equipment_uid": "eq-1",
                "name": "Vector VN1640A #1",
                "hardware_ids": [{"kind": "pnp_id", "value": "USB\\VID_1248&PID_1073\\007113-585343"}],
            }
        ]
    )
    matched = wl.select(found.values())
    assert len(matched) == 1 and matched[0].pnp_id == vec.pnp_id


def test_single_instance_posix_lock_blocks_second_instance(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("POSIX fcntl lock test")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    first = SingleInstance("LabMangoTestApp", scope=InstanceScope.PER_USER)
    second = SingleInstance("LabMangoTestApp", scope=InstanceScope.PER_USER)

    assert first.try_acquire() is True
    assert second.try_acquire() is False

    first.release()
    assert second.try_acquire() is True
    second.release()


def test_remote_desktop_linux_ssh_logind_ss_and_lock(monkeypatch):
    if os.name == "nt":
        pytest.skip("Linux RemoteDesktop adapter test")

    monkeypatch.setattr(rd_mod, "_netstat_rdp_lines", lambda: [])
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    monkeypatch.delenv("SSH_CLIENT", raising=False)
    monkeypatch.setenv("XDG_SESSION_ID", "42")

    # SSH_CONNECTION takes priority for client IP & connected status
    monkeypatch.setenv("SSH_CONNECTION", "10.20.30.40 51234 10.20.30.1 22")
    assert RemoteDesktop.is_connected() is True
    assert RemoteDesktop.get_client_ip() == "10.20.30.40"

    # Fallback to ss for xrdp (:3389)
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    monkeypatch.setattr(rd_mod, "_linux_loginctl_property", lambda _prop: "")
    monkeypatch.setattr(
        rd_mod,
        "_linux_ss_established_lines",
        lambda: ["0 0 10.0.0.5:3389 192.168.1.77:54321"],
    )
    assert RemoteDesktop.is_connected() is True
    assert RemoteDesktop.get_client_ip() == "192.168.1.77"

    # disconnect() and lock_workstation() call loginctl cleanly
    invoked: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        invoked.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(rd_mod.subprocess, "run", fake_run)
    RemoteDesktop.disconnect()
    RemoteDesktop.lock_workstation()
    assert ["loginctl", "terminate-session", "42"] in invoked
    assert ["loginctl", "lock-session", "42"] in invoked


def test_default_allowed_roots_returns_posix_roots_on_linux():
    if os.name == "nt":
        pytest.skip("POSIX allowed roots test")
    roots = default_allowed_roots()
    assert "/usr/bin" in roots


def test_utils_lazy_import_exposes_fingerprint_without_windows_errors():
    from src.utils.fingerprint import get_hardware_fingerprint

    assert callable(get_hardware_fingerprint)


def test_build_linux_tarball_and_shell_scripts_syntax(tmp_path):
    build_linux_mod = _load_build_linux_module()

    fake_bundle = tmp_path / "bundle"
    (fake_bundle / "_internal").mkdir(parents=True)
    fake_bin = fake_bundle / "labmango-agent"
    fake_bin.write_text('#!/usr/bin/env bash\necho \'{"version":"2.7.0"}\'\n', encoding="utf-8")
    os.chmod(fake_bin, 0o755)

    out_dir = tmp_path / "dist"
    artifacts = build_linux_mod.build_linux(
        profile="desktop",
        arch="x64",
        output_dir=out_dir,
        formats=("tar",),
        skip_pyinstaller=True,
        bundle_dir=fake_bundle,
    )

    tar_path = artifacts["tar"]
    meta_path = artifacts["meta"]
    assert tar_path.name == "labmango-agent-linux-x64.tar.gz"
    assert tar_path.exists() and meta_path.exists()

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["os"] == "linux" and meta["arch"] == "x64" and meta["profile"] == "desktop"
    assert len(meta["checksum"]["value"]) == 64

    extract_dir = tmp_path / "extracted"
    extract_dir.mkdir()
    with tarfile.open(tar_path, "r:gz") as tf:
        names = set(tf.getnames())
        assert "labmango-agent" in names
        assert "install.sh" in names
        assert "labmango.desktop" in names
        assert "LICENSE.txt" in names
        tf.extractall(extract_dir, filter="data")

    install_sh = extract_dir / "install.sh"
    script_text = install_sh.read_text(encoding="utf-8")
    assert "{{" not in script_text and "}}" not in script_text

    if os.name == "posix":
        # Validate bash syntax of rendered install.sh and package maintainer scripts
        for script in (
            install_sh,
            REPO_ROOT / "prj" / "config" / "linux" / "scripts" / "postinstall.sh",
            REPO_ROOT / "prj" / "config" / "linux" / "scripts" / "preremove.sh",
        ):
            res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            assert res.returncode == 0, f"bash -n failed for {script}: {res.stderr}"

        # End-to-end user-scope install & uninstall smoke test (mode=none)
        fake_home = tmp_path / "home"
        fake_home.mkdir()
        env = {**os.environ, "HOME": str(fake_home)}
        res_install = subprocess.run(
            ["bash", str(install_sh), "install", "--user", "--mode", "none", "--quiet"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_install.returncode == 0, res_install.stderr
        assert (fake_home / ".local" / "bin" / "labmango-agent").is_symlink()
        assert (fake_home / ".local" / "opt" / "labmango-agent" / "labmango-agent").exists()
        assert (fake_home / ".local" / "share" / "labmango" / "install_manifest.json").exists()

        res_uninstall = subprocess.run(
            ["bash", str(install_sh), "uninstall", "--user", "--purge-state", "--quiet"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_uninstall.returncode == 0, res_uninstall.stderr
        assert not (fake_home / ".local" / "opt" / "labmango-agent").exists()
        assert not (fake_home / ".local" / "bin" / "labmango-agent").exists()
