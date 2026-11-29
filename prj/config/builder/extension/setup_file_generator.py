"""Generate the bundled ``setup.bat`` script from the template during builds.

Substitutes all ``{{TOKEN}}`` placeholders, validates that no unresolved tokens remain, and writes
Windows CRLF (``\\r\\n``) line endings so ``cmd.exe`` parses labels and blocks reliably.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

SETUP_FILE_NAME = "setup.bat"
SETUP_TEMPLATE_PATH = Path(__file__).resolve().parent / SETUP_FILE_NAME
DEFAULT_SERVICE_NAME = "LabMangoAgent"

_UNRESOLVED_RE = re.compile(r"\{\{[^{}]+\}\}")


def generate_setup_file(
    app_name: str,
    dest_dir: str | os.PathLike[str],
    *,
    app_display_name: str | None = None,
    app_version: str = "0.0.0",
    service_name: str | None = None,
    template_path: str | os.PathLike[str] | None = None,
) -> Path:
    """Render ``setup.bat`` into *dest_dir* with strict token substitution and CRLF endings."""
    src_path = Path(template_path) if template_path is not None else SETUP_TEMPLATE_PATH
    content = src_path.read_text(encoding="utf-8")

    display = app_display_name or app_name
    svc_name = service_name or (DEFAULT_SERVICE_NAME if app_name.lower() == "labmango" else f"{app_name}Agent")
    tokens = {
        "{{APP_NAME}}": app_name,
        "{{APP_DISPLAY_NAME}}": display,
        "{{APP_VERSION}}": str(app_version),
        "{{SERVICE_NAME}}": svc_name,
    }
    for placeholder, value in tokens.items():
        content = content.replace(placeholder, value)

    # Backwards compatibility if a custom template still uses bare APP_NAME assignment.
    if "set app_name=APP_NAME" in content:
        content = content.replace("set app_name=APP_NAME", f"set app_name={app_name}")

    unresolved = sorted(set(_UNRESOLVED_RE.findall(content)))
    if unresolved:
        raise ValueError(f"Unresolved placeholder(s) in {src_path.name}: {', '.join(unresolved)}")

    # Normalize to Windows CRLF for cmd.exe compatibility.
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    dest_path = Path(dest_dir) / SETUP_FILE_NAME
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(dest_path, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(normalized)
    return dest_path