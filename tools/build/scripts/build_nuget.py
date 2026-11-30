#!/usr/bin/env python3
"""Build and validate the Chocolatey / NuGet package (``.nupkg``) for Lab Mango.

Steps
-----
1. Locate the built application ZIP artifact (``<AppName>-<version>.zip``).
2. Verify the archive contains ``<AppName>.exe`` and bundled ``setup.bat``, and compute its SHA-256.
3. Stage ``labmango.nuspec`` and ``tools/**``, substituting all ``{{TOKEN}}`` placeholders
   (including ``{{ZIP_SHA256}}``, ``{{ZIP_NAME}}``, ``{{SERVICE_NAME}}``, ``{{GIT_COMMIT}}``,
   ``{{BUILD_DATE}}``) and failing fast if ANY unresolved placeholder remains in any text file.
4. Pack into ``<package_id>.<version>.nupkg`` via ``choco pack`` (default on Windows) or a
   standards-compliant Python OPC `.nupkg` packer (``--pack-tool python`` or ``auto`` fallback).
5. Clean up the staging directory regardless of success or failure.

Usage
-----
  python tools/build/scripts/build_nuget.py
  python tools/build/scripts/build_nuget.py --validate-only
  python tools/build/scripts/build_nuget.py --pack-tool auto --out prj/build/app
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape as xml_escape

_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parents[2]
for _p in (str(_ROOT_DIR), str(_SCRIPT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from prj.config.builder.build_config import BuildConfig  # noqa: E402
from prj.config.version.version_config import VersionConfig  # noqa: E402
import report  # noqa: E402

DIST_DIR = _ROOT_DIR / "prj" / "build" / "app"
NUGET_CONFIG_DIR = _ROOT_DIR / "prj" / "config" / "nuget"
NUGET_TOOLS_SRC = NUGET_CONFIG_DIR / "tools"

_TEXT_EXTS = frozenset({".ps1", ".bat", ".txt", ".md", ".nuspec", ".xml"})
_UNRESOLVED_TOKEN_RE = re.compile(r"\{\{[^{}]+\}\}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


def _find_nuspec(nuget_config_dir: Path) -> Path:
    candidates = sorted(nuget_config_dir.glob("*.nuspec"))
    if not candidates:
        raise FileNotFoundError(
            f"No .nuspec file found in {nuget_config_dir}. Add a <appname>.nuspec to prj/config/nuget/ first."
        )
    return candidates[0]


def _find_zip(dist_dir: Path, app_name: str, version: str) -> Path:
    expected = dist_dir / f"{app_name}-{version}.zip"
    if expected.exists():
        return expected

    zips = sorted(dist_dir.glob("*.zip"))
    if not zips:
        raise FileNotFoundError(
            f"No ZIP artifact found in {dist_dir}. Run the software build (05_build.bat / 06_rebuild.bat) first."
        )
    return zips[-1]


def validate_zip_archive(zip_path: Path, app_name: str, *, require_setup: bool = True) -> list[str]:
    """Validate that the ZIP contains the application executable (and optionally setup.bat)."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = [n.replace("\\", "/") for n in zf.namelist()]

    lower_names = {n.lower() for n in names}
    exe_name = f"{app_name}.exe".lower()
    has_exe = any(n == exe_name or n.endswith(f"/{exe_name}") for n in lower_names)
    if not has_exe:
        raise ValueError(f"ZIP archive {zip_path.name} is missing expected executable '{app_name}.exe'.")

    if require_setup:
        has_setup = any(n == "setup.bat" or n.endswith("/setup.bat") for n in lower_names)
        if not has_setup:
            raise ValueError(
                f"ZIP archive {zip_path.name} is missing bundled 'setup.bat' (expected under _internal/setup.bat)."
            )
    return names


def _copy_with_tokens(src: Path, dst: Path, tokens: dict[str, str]) -> None:
    """Copy *src* tree to *dst*, substituting ``{{TOKEN}}`` placeholders in all text files.

    Fails fast if any ``{{...}}`` placeholder remains unresolved in any rendered text file.
    """
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in _TEXT_EXTS:
            content = src.read_text(encoding="utf-8")
            for placeholder, value in tokens.items():
                content = content.replace(placeholder, value)
            unresolved = sorted(set(_UNRESOLVED_TOKEN_RE.findall(content)))
            if unresolved:
                raise ValueError(f"Unresolved token(s) in {src.name}: {', '.join(unresolved)}")
            newline = "\r\n" if src.suffix.lower() in {".ps1", ".bat"} else "\n"
            normalized = content.replace("\r\n", "\n").replace("\r", "\n")
            with dst.open("w", encoding="utf-8", newline=newline) as handle:
                handle.write(normalized)
        else:
            shutil.copy2(str(src), str(dst))
        return

    dst.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.iterdir()):
        _copy_with_tokens(item, dst / item.name, tokens)


def _pack_opc_nupkg(staging_dir: Path, nuspec_path: Path, out_path: Path) -> Path:
    """Create a standards-compliant OPC NuGet ``.nupkg`` archive using Python's ``zipfile``.

    Produces the required ``[Content_Types].xml`` and ``_rels/.rels`` entries alongside the
    ``.nuspec`` and ``tools/`` payload so packages can be built and inspected on any OS.
    """
    nuspec_name = nuspec_path.name
    content_types = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />\n'
        '  <Default Extension="nuspec" ContentType="application/octet" />\n'
        '  <Default Extension="ps1" ContentType="application/octet" />\n'
        '  <Default Extension="bat" ContentType="application/octet" />\n'
        '  <Default Extension="txt" ContentType="application/octet" />\n'
        '  <Default Extension="md" ContentType="application/octet" />\n'
        '  <Default Extension="zip" ContentType="application/octet" />\n'
        '  <Default Extension="exe" ContentType="application/octet" />\n'
        "</Types>\n"
    )
    rels = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Type="http://schemas.microsoft.com/packaging/2010/07/manifest" '
        f'Target="/{xml_escape(nuspec_name)}" Id="R1" />\n'
        "</Relationships>\n"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", rels.encode("utf-8"))
        for file_path in sorted(staging_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(staging_dir).as_posix()
                zf.write(file_path, arcname=arcname)
    return out_path


def _resolve_pack_tool(requested: str) -> str:
    req = requested.lower()
    if req == "auto":
        return "choco" if shutil.which("choco") else "python"
    if req in ("choco", "python"):
        return req
    raise ValueError(f"Unsupported --pack-tool '{requested}'. Expected: auto, choco, python.")


def build_tokens(
    *,
    app_name: str,
    version: str,
    zip_name: str,
    zip_sha256: str,
    git_commit: str,
    build_date: str,
) -> dict[str, str]:
    display_name = getattr(BuildConfig, "APP_DISPLAY_NAME", app_name)
    package_id = getattr(BuildConfig, "NUGET_PACKAGE_ID", app_name.lower())
    service_name = getattr(BuildConfig, "SERVICE_NAME", f"{app_name}Agent")
    notes = getattr(VersionConfig, "CHANGELOG", [])
    release_notes = "\n".join(f"      - {xml_escape(str(note))}" for note in notes) if notes else "      Maintenance release"

    return {
        "{{APP_NAME}}": app_name,
        "{{APP_DISPLAY_NAME}}": display_name,
        "{{PACKAGE_ID}}": package_id,
        "{{PACKAGE_AUTHORS}}": xml_escape(str(getattr(BuildConfig, "NUGET_AUTHORS", "Package Authors"))),
        "{{APP_DESCRIPTION}}": xml_escape(str(getattr(BuildConfig, "NUGET_DESCRIPTION", display_name))),
        "{{VERSION}}": version,
        "{{RELEASE_NOTES}}": release_notes,
        "{{PACKAGE_TAGS}}": xml_escape(str(getattr(BuildConfig, "NUGET_TAGS", app_name.lower()))),
        "{{REQUIRE_LICENSE_ACCEPTANCE}}": str(
            getattr(BuildConfig, "NUGET_REQUIRE_LICENSE_ACCEPTANCE", False)
        ).lower(),
        "{{PACKAGE_COPYRIGHT}}": xml_escape(str(getattr(BuildConfig, "NUGET_COPYRIGHT", ""))),
        "{{SERVICE_NAME}}": service_name,
        "{{ZIP_NAME}}": zip_name,
        "{{ZIP_SHA256}}": zip_sha256,
        "{{GIT_COMMIT}}": git_commit,
        "{{BUILD_DATE}}": build_date,
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def build_nuget(
    *,
    zip_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    nuget_config_dir: Optional[Path] = None,
    pack_tool: str = "auto",
    validate_only: bool = False,
    require_setup: bool = True,
) -> Optional[Path]:
    version = str(VersionConfig.APP_VERSION)
    app_name = str(BuildConfig.APP_NAME)
    package_id = str(getattr(BuildConfig, "NUGET_PACKAGE_ID", app_name.lower()))

    dist_dir = Path(output_dir) if output_dir is not None else DIST_DIR
    config_dir = Path(nuget_config_dir) if nuget_config_dir is not None else NUGET_CONFIG_DIR
    tools_src = config_dir / "tools"

    print()
    report.box_top("NUGET PACKAGE")
    report.box_blank()
    report.box_row("Application", f"{report.BOLD}{app_name}{report.RST}")
    report.box_row("Package ID", f"{report.CYN}{package_id}{report.RST}")
    report.box_row("Version", f"{report.GRN}{report.BOLD}{version}{report.RST}")
    report.box_blank()
    report.box_bot()

    zip_file = Path(zip_path) if zip_path is not None else _find_zip(dist_dir, app_name, version)
    nuspec_src = _find_nuspec(config_dir)

    validate_zip_archive(zip_file, app_name, require_setup=require_setup)
    zip_sha256 = _sha256_file(zip_file)
    packaged_zip_name = f"{app_name}-{version}.zip"
    git_commit = _git_short_sha(_ROOT_DIR)
    build_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    report.section("Input artifacts")
    report.info(f"ZIP     {report.DIM}{zip_file.name}{report.RST}")
    report.info(f"SHA-256 {report.DIM}{zip_sha256}{report.RST}")
    report.info(f"Nuspec  {report.DIM}{nuspec_src.name}{report.RST}")

    staging_dir = dist_dir / "_nuget_staging"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    package_path: Optional[Path] = None
    try:
        tokens = build_tokens(
            app_name=app_name,
            version=version,
            zip_name=packaged_zip_name,
            zip_sha256=zip_sha256,
            git_commit=git_commit,
            build_date=build_date,
        )
        tools_dst = staging_dir / "tools"
        _copy_with_tokens(tools_src, tools_dst, tokens)
        shutil.copy2(str(zip_file), str(tools_dst / packaged_zip_name))

        nuspec_dst = staging_dir / f"{package_id}.nuspec"
        _copy_with_tokens(nuspec_src, nuspec_dst, tokens)

        report.section("Packaging")
        report.info(f"Rendered and validated templates into {report.DIM}{nuspec_dst.name}{report.RST}")
        report.info(f"Embedded archive as {report.DIM}{packaged_zip_name}{report.RST}")

        if validate_only:
            report.ok("Validation-only mode succeeded (no .nupkg written).")
            return None

        resolved_tool = _resolve_pack_tool(pack_tool)
        expected_nupkg = dist_dir / f"{package_id}.{version}.nupkg"

        if resolved_tool == "choco":
            report.info("Running `choco pack`")
            result = subprocess.run(
                ["choco", "pack", nuspec_dst.name, "--out", str(dist_dir)],
                cwd=str(staging_dir),
                check=False,
            )
            if result.returncode != 0:
                report.fail("Chocolatey package creation failed.")
                sys.exit(result.returncode)
            package_path = expected_nupkg if expected_nupkg.exists() else None
            if package_path is None:
                pkgs = sorted(dist_dir.glob("*.nupkg"))
                package_path = pkgs[-1] if pkgs else None
            if package_path is None:
                report.fail("Chocolatey completed, but no .nupkg was found in the build output.")
                sys.exit(1)
        else:
            report.info("Packing standards-compliant OPC .nupkg via Python packer")
            package_path = _pack_opc_nupkg(staging_dir, nuspec_dst, expected_nupkg)
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    nupkg_sha256 = _sha256_file(package_path)
    report.section("Result")
    report.ok(f"Created {report.BOLD}{package_path.name}{report.RST}")
    report.info(f"SHA-256 {report.DIM}{nupkg_sha256}{report.RST}")
    report.hint(str(package_path.resolve()))
    print()
    return package_path


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build and validate the Lab Mango Chocolatey/NuGet package.")
    parser.add_argument("--zip", dest="zip_path", type=Path, help="Explicit path to application ZIP archive")
    parser.add_argument("--out", dest="output_dir", type=Path, help="Output directory for the generated .nupkg")
    parser.add_argument(
        "--pack-tool",
        choices=("auto", "choco", "python"),
        default="auto",
        help="Packer backend: auto (choco if installed, else python OPC packer), choco, or python",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate archive contents and template token rendering without writing a .nupkg",
    )
    parser.add_argument(
        "--allow-missing-setup",
        action="store_true",
        help="Do not fail if setup.bat is absent from the ZIP archive",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    build_nuget(
        zip_path=args.zip_path,
        output_dir=args.output_dir,
        pack_tool=args.pack_tool,
        validate_only=args.validate_only,
        require_setup=not args.allow_missing_setup,
    )
