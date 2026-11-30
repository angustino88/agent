#!/usr/bin/env python3
"""Build and package Lab Mango Agent for Linux (``.tar.gz``, plus optional ``.deb`` / ``.rpm``).

Follows ``lab-mango/docs/agent-platform/agent-cli.md``:
- Archive name: ``labmango-agent-linux-<arch>.tar.gz`` (``x64`` or ``arm64``)
- Target install layout: ``/opt/labmango-agent`` + symlink ``/usr/local/bin/labmango-agent``
- Profiles:
  - ``desktop`` (default): full PySide6 desktop + headless CLI binary from ``src/main.py``
  - ``headless``: compact Qt-free CLI & systemd daemon binary from ``src/agent_cli.py``

Usage:
  python tools/build/scripts/build_linux.py --profile desktop --formats tar
  python tools/build/scripts/build_linux.py --profile desktop --formats tar,deb,rpm
  python tools/build/scripts/build_linux.py --skip-pyinstaller --bundle-dir path/to/bundle --out dist
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parents[2]
for _p in (str(_ROOT_DIR), str(_SCRIPT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from prj.config.builder.build_config import BuildConfig  # noqa: E402
from prj.config.version.version_config import VersionConfig  # noqa: E402
import report  # noqa: E402

DIST_DIR = _ROOT_DIR / "prj" / "build" / "linux"
LINUX_CONFIG_DIR = _ROOT_DIR / "prj" / "config" / "linux"
PRIVATE_KEY_PATH = _ROOT_DIR / "prj" / "config" / "keys" / "ed25519_priv.pem"
PUBLIC_KEY_PATH = _ROOT_DIR / "prj" / "config" / "keys" / "ed25519_pub.pem"

BINARY_NAME = "labmango-agent"
_UNRESOLVED_RE = re.compile(r"\{\{[^{}]+\}\}")

_ARCH_MAP = {
    "x86_64": ("x64", "amd64"),
    "amd64": ("x64", "amd64"),
    "x64": ("x64", "amd64"),
    "aarch64": ("arm64", "arm64"),
    "arm64": ("arm64", "arm64"),
}


def detect_arch(explicit: Optional[str] = None) -> tuple[str, str]:
    """Return ``(release_arch, nfpm_arch)``, e.g. ``('x64', 'amd64')`` or ``('arm64', 'arm64')``."""
    raw = (explicit or platform.machine() or "x86_64").lower()
    if raw not in _ARCH_MAP:
        raise ValueError(f"Unsupported Linux architecture: {raw}")
    return _ARCH_MAP[raw]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_short_sha(root_dir: Path) -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                stderr=subprocess.DEVNULL,
                cwd=str(root_dir),
            )
            .decode("utf-8")
            .strip()
        )
    except Exception:
        return "dev"


def _render_template(src: Path, dst: Path, tokens: dict[str, str], *, executable: bool = False) -> Path:
    content = src.read_text(encoding="utf-8")
    for placeholder, value in tokens.items():
        content = content.replace(placeholder, value)
    unresolved = sorted(set(_UNRESOLVED_RE.findall(content)))
    if unresolved:
        raise ValueError(f"Unresolved placeholder(s) in {src.name}: {', '.join(unresolved)}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    with dst.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(normalized)
    if executable:
        os.chmod(dst, 0o755)
    return dst


def _run_pyinstaller(profile: str, work_dir: Path, dist_dir: Path) -> Path:
    import PyInstaller.__main__  # imported lazily so unit tests run without PyInstaller

    entry = _ROOT_DIR / ("src/main.py" if profile == "desktop" else "src/agent_cli.py")
    args = [
        str(entry),
        f"--name={BINARY_NAME}",
        "--onedir",
        "--contents-directory=_internal",
        "--noconfirm",
        "--clean",
        f"--paths={_ROOT_DIR}",
        f"--workpath={work_dir / 'pyi_work'}",
        f"--specpath={work_dir / 'pyi_spec'}",
        f"--distpath={dist_dir}",
        "--hidden-import=prj.config.version.version_config",
        "--hidden-import=prj.config.builder.build_config",
    ]
    if profile == "desktop":
        assets = _ROOT_DIR / "assets"
        if assets.is_dir():
            args.append(f"--add-data={assets}:assets")
        for excluded in getattr(BuildConfig, "EXCLUDE", []):
            if excluded:
                args.append(f"--exclude-module={excluded}")
    else:
        for mod in ("PySide6", "shiboken6", "tkinter", "_tkinter", "pyautogui", "numpy", "openpyxl"):
            args.append(f"--exclude-module={mod}")

    PyInstaller.__main__.run(args)
    bundle_dir = dist_dir / BINARY_NAME
    if not (bundle_dir / BINARY_NAME).is_file():
        raise RuntimeError(f"PyInstaller did not produce expected binary: {bundle_dir / BINARY_NAME}")
    return bundle_dir


def _sign_binary_if_key_present(bundle_dir: Path) -> Optional[Path]:
    if not PRIVATE_KEY_PATH.is_file() or not PUBLIC_KEY_PATH.is_file():
        return None
    from sign_package import sign_exe, verify_exe_signature

    binary_path = bundle_dir / BINARY_NAME
    internal_dir = bundle_dir / "_internal"
    sig_dir = internal_dir if internal_dir.is_dir() else bundle_dir
    sig_path = sig_dir / "package.sig"
    sign_exe(str(binary_path), str(PRIVATE_KEY_PATH), str(sig_path))
    verify_exe_signature(str(binary_path), str(PUBLIC_KEY_PATH), str(sig_path))
    return sig_path


def _create_tar_gz(bundle_dir: Path, tar_path: Path) -> Path:
    tar_path.parent.mkdir(parents=True, exist_ok=True)

    def _filter(info: tarfile.TarInfo) -> tarfile.TarInfo:
        # Normalize ownership for reproducible Linux packages.
        info.uid = 0
        info.gid = 0
        info.uname = "root"
        info.gname = "root"
        if info.name in (BINARY_NAME, "install.sh"):
            info.mode = 0o755
        elif info.isdir():
            info.mode = 0o755
        elif info.isfile():
            info.mode = 0o755 if (info.mode & stat.S_IXUSR) else 0o644
        return info

    with tarfile.open(tar_path, "w:gz") as tf:
        for item in sorted(bundle_dir.rglob("*")):
            arcname = item.relative_to(bundle_dir).as_posix()
            tf.add(item, arcname=arcname, recursive=False, filter=_filter)
    return tar_path


def _run_nfpm(
    *,
    fmt: str,
    nfpm_arch: str,
    version: str,
    staging_bundle_dir: Path,
    work_dir: Path,
    out_dir: Path,
    tokens: dict[str, str],
) -> Path:
    nfpm_bin = shutil.which("nfpm")
    if not nfpm_bin:
        raise FileNotFoundError(
            f"Requested Linux package format '{fmt}', but `nfpm` is not installed on PATH."
        )

    scripts_out = work_dir / "nfpm_scripts"
    postinstall = _render_template(
        LINUX_CONFIG_DIR / "scripts" / "postinstall.sh",
        scripts_out / "postinstall.sh",
        tokens,
        executable=True,
    )
    preremove = _render_template(
        LINUX_CONFIG_DIR / "scripts" / "preremove.sh",
        scripts_out / "preremove.sh",
        tokens,
        executable=True,
    )
    desktop_file = _render_template(
        LINUX_CONFIG_DIR / "labmango.desktop",
        work_dir / "labmango.desktop",
        {**tokens, "{{INSTALL_PREFIX}}": "/opt/labmango-agent"},
    )

    nfpm_tokens = {
        **tokens,
        "{{NFPM_ARCH}}": nfpm_arch,
        "{{STAGING_BUNDLE_DIR}}": str(staging_bundle_dir.resolve()),
        "{{STAGING_DESKTOP_FILE}}": str(desktop_file.resolve()),
        "{{POSTINSTALL_SCRIPT}}": str(postinstall.resolve()),
        "{{PREREMOVE_SCRIPT}}": str(preremove.resolve()),
    }
    nfpm_cfg = _render_template(LINUX_CONFIG_DIR / "nfpm.yaml", work_dir / "nfpm.yaml", nfpm_tokens)
    target = out_dir / f"{BINARY_NAME}_{version}_{nfpm_arch}.{fmt}"
    res = subprocess.run(
        [nfpm_bin, "package", "--config", str(nfpm_cfg), "--packager", fmt, "--target", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"nfpm {fmt} packaging failed: {(res.stderr or res.stdout).strip()}")
    return target


def build_linux(
    *,
    profile: str = "desktop",
    arch: Optional[str] = None,
    output_dir: Optional[Path] = None,
    formats: tuple[str, ...] = ("tar",),
    skip_pyinstaller: bool = False,
    bundle_dir: Optional[Path] = None,
) -> dict[str, Path]:
    """Build Linux packages and return ``{format_or_artifact: path}``."""
    if profile not in ("desktop", "headless"):
        raise ValueError(f"Unsupported profile '{profile}'. Expected: desktop or headless.")

    version = str(VersionConfig.APP_VERSION)
    app_name = str(BuildConfig.APP_NAME)
    display_name = str(getattr(BuildConfig, "APP_DISPLAY_NAME", app_name))
    rel_arch, nfpm_arch = detect_arch(arch)
    out_dir = Path(output_dir) if output_dir is not None else DIST_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = out_dir / f"_linux_work_{rel_arch}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)

    print()
    report.box_top("LINUX PACKAGE")
    report.box_blank()
    report.box_row("Application", f"{report.BOLD}{display_name}{report.RST} ({profile})")
    report.box_row("Version", f"{report.GRN}{report.BOLD}{version}{report.RST}")
    report.box_row("Arch", f"{report.CYN}{rel_arch}{report.RST} (nfpm={nfpm_arch})")
    report.box_blank()
    report.box_bot()

    artifacts: dict[str, Path] = {}
    try:
        if skip_pyinstaller:
            if bundle_dir is None or not Path(bundle_dir).is_dir():
                raise FileNotFoundError("--skip-pyinstaller requires an existing --bundle-dir.")
            staged_bundle = work_dir / BINARY_NAME
            shutil.copytree(Path(bundle_dir), staged_bundle)
            if not (staged_bundle / BINARY_NAME).is_file():
                raise FileNotFoundError(f"Bundle directory missing binary '{BINARY_NAME}': {staged_bundle}")
        else:
            staged_bundle = _run_pyinstaller(profile, work_dir, work_dir / "dist")

        os.chmod(staged_bundle / BINARY_NAME, 0o755)
        _sign_binary_if_key_present(staged_bundle)

        archive_name = f"{BINARY_NAME}-linux-{rel_arch}.tar.gz"
        git_commit = _git_short_sha(_ROOT_DIR)
        build_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tokens = {
            "{{APP_NAME}}": app_name,
            "{{APP_DISPLAY_NAME}}": display_name,
            "{{PACKAGE_ID}}": str(getattr(BuildConfig, "NUGET_PACKAGE_ID", app_name.lower())),
            "{{PACKAGE_AUTHORS}}": str(getattr(BuildConfig, "NUGET_AUTHORS", "Lab Mango")),
            "{{APP_DESCRIPTION}}": str(getattr(BuildConfig, "NUGET_DESCRIPTION", display_name)),
            "{{PACKAGE_COPYRIGHT}}": str(getattr(BuildConfig, "NUGET_COPYRIGHT", "")),
            "{{VERSION}}": version,
            "{{BINARY_NAME}}": BINARY_NAME,
            "{{GIT_COMMIT}}": git_commit,
            "{{BUILD_DATE}}": build_date,
            "{{INSTALL_PREFIX}}": "/opt/labmango-agent",
        }

        _render_template(LINUX_CONFIG_DIR / "install.sh", staged_bundle / "install.sh", tokens, executable=True)
        # Keep raw {{INSTALL_PREFIX}} placeholder in bundled desktop file so install.sh can substitute custom --prefix.
        desktop_raw = (LINUX_CONFIG_DIR / "labmango.desktop").read_text(encoding="utf-8")
        desktop_raw = desktop_raw.replace("{{APP_DISPLAY_NAME}}", display_name).replace("{{BINARY_NAME}}", BINARY_NAME)
        (staged_bundle / "labmango.desktop").write_text(desktop_raw, encoding="utf-8")
        _render_template(_ROOT_DIR / "prj" / "config" / "nuget" / "tools" / "LICENSE.txt", staged_bundle / "LICENSE.txt", tokens)

        if "tar" in formats:
            tar_path = out_dir / archive_name
            _create_tar_gz(staged_bundle, tar_path)
            tar_sha256 = _sha256_file(tar_path)
            artifacts["tar"] = tar_path

            meta = {
                "name": BINARY_NAME,
                "version": version,
                "profile": profile,
                "os": "linux",
                "arch": rel_arch,
                "released_at": build_date,
                "git_commit": git_commit,
                "filename": archive_name,
                "size_bytes": tar_path.stat().st_size,
                "checksum": {"algorithm": "sha256", "value": tar_sha256},
                "changelog": list(getattr(VersionConfig, "CHANGELOG", [])),
            }
            meta_path = out_dir / f"meta-linux-{rel_arch}.json"
            meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            artifacts["meta"] = meta_path
            report.ok(f"Created {tar_path.name} (sha256={tar_sha256[:16]}...)")

        for pkg_fmt in ("deb", "rpm"):
            if pkg_fmt in formats:
                pkg_path = _run_nfpm(
                    fmt=pkg_fmt,
                    nfpm_arch=nfpm_arch,
                    version=version,
                    staging_bundle_dir=staged_bundle,
                    work_dir=work_dir,
                    out_dir=out_dir,
                    tokens=tokens,
                )
                artifacts[pkg_fmt] = pkg_path
                report.ok(f"Created {pkg_path.name}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    return artifacts


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Linux tar.gz / deb / rpm packages for Lab Mango Agent.")
    parser.add_argument(
        "--profile",
        choices=("desktop", "headless"),
        default="desktop",
        help="desktop = full PySide6 GUI + CLI (default); headless = compact Qt-free CLI/daemon",
    )
    parser.add_argument("--arch", choices=("x64", "arm64"), help="Target architecture (default: host arch)")
    parser.add_argument("--out", dest="output_dir", type=Path, help="Output directory (default: prj/build/linux)")
    parser.add_argument(
        "--formats",
        default="tar",
        help="Comma-separated output formats from: tar,deb,rpm (default: tar)",
    )
    parser.add_argument("--skip-pyinstaller", action="store_true", help="Package an existing --bundle-dir")
    parser.add_argument("--bundle-dir", type=Path, help="Pre-built bundle directory (with --skip-pyinstaller)")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    fmts = tuple(f.strip().lower() for f in args.formats.split(",") if f.strip())
    build_linux(
        profile=args.profile,
        arch=args.arch,
        output_dir=args.output_dir,
        formats=fmts,
        skip_pyinstaller=args.skip_pyinstaller,
        bundle_dir=args.bundle_dir,
    )
