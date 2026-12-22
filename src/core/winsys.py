"""Windows locations and rights the agent depends on, resolved without the search path.

A tool started by bare name is looked for in the program's own folder (and, for an interactive run, the current
folder) before System32, so every system tool the agent runs as SYSTEM or as an administrator is named in full.
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path


def system_directory() -> str:
    """``C:\\Windows\\System32``, asked from Windows itself rather than from an environment variable."""
    if sys.platform == "win32":
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer)):
            return buffer.value
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")


def system_tool(name: str) -> str:
    return os.path.join(system_directory(), name)


def is_elevated() -> bool:
    """Whether this process has administrator rights (Windows). False when unknown."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def is_protected_program(path: str | Path) -> bool:
    """Whether ``path`` lies below Program Files, where by default only administrators can change files. A folder
    made directly under ``C:\\`` is writable by every signed-in user."""
    target = os.path.normcase(os.path.realpath(path))
    roots = [os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
    return any(
        target.startswith(os.path.normcase(os.path.realpath(root)).rstrip("\\/") + os.sep) for root in roots if root
    )


def is_link_free(folder: str | Path, *, below: str | Path) -> bool:
    """Whether no folder from ``below`` down to ``folder`` is a link or junction. An administrator must not write
    through one that a user has put into a folder users can write."""
    folder, below = os.path.abspath(folder), os.path.abspath(below)
    expected = os.path.normpath(os.path.join(os.path.realpath(below), os.path.relpath(folder, below)))
    return os.path.normcase(os.path.realpath(folder)) == os.path.normcase(expected)


def service_home(app_name: str = "LabMango") -> Path:
    """State folder of the Windows service: its identity, key, pinned command keys, checkpoints and logs.

    It lies in the profile of the SYSTEM account. Windows creates that profile, and no folder above it can be
    changed, renamed or created by a user, so a signed-in user can neither edit what the service trusts nor put
    files or links there first. ``%PROGRAMDATA%\\<app>\\agent`` gives none of that: any user may create it. That
    folder belongs to the desktop app; the service neither reads nor writes it.
    """
    return Path(system_directory()) / "config" / "systemprofile" / "AppData" / "Local" / app_name / "agent"


__all__ = ["is_elevated", "is_link_free", "is_protected_program", "service_home", "system_directory", "system_tool"]
