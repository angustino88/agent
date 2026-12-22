"""Makes the folder the Windows service runs from safe, wherever the program was installed.

The service runs as SYSTEM, so whoever can change its program controls the computer. Below Program Files Windows sees
to that; a folder such as ``C:\\pacman\\LabMango`` is writable by every signed-in user. ``protect_program_folder`` lets
users only read and start the program there. The folders above matter too: a user who can rename or delete
``C:\\pacman`` can put another one in its place. There only that right is taken away; users keep working in them.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable, NamedTuple

from .winsys import is_protected_program, system_tool

SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
USERS = "S-1-5-32-545"
EVERYONE = "S-1-1-0"
_TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
_CREATOR_OWNER, _OWNER_RIGHTS = "S-1-3-0", "S-1-3-4"  # as good as the owner, who is checked
_TRUSTED = frozenset({SYSTEM, ADMINISTRATORS, _TRUSTED_INSTALLER, _CREATOR_OWNER, _OWNER_RIGHTS})
_TRUSTED_OWNERS = frozenset({SYSTEM, ADMINISTRATORS, _TRUSTED_INSTALLER})

DELETE = 0x00010000
DELETE_CHILD = 0x00000040
WRITE_DAC = 0x00040000
WRITE_OWNER = 0x00080000
GENERIC_ALL = 0x10000000
_WRITE = 0x00000002 | 0x00000004 | 0x00000010 | 0x00000100 | 0x40000000  # data, append, attributes, generic write
_CONTROL = DELETE_CHILD | WRITE_DAC | WRITE_OWNER
_INHERIT_ONLY = 0x08
_LOCAL_DISK = 3


class ProgramFolderError(Exception):
    """The folder cannot be made safe; the message says what to do."""


class Ace(NamedTuple):
    is_allow: bool
    flags: int
    mask: int
    sid: str


def users_rights(aces: Iterable[Ace]) -> int:
    """What accounts other than administrators and Windows may do with the folder itself."""
    entries = [ace for ace in aces if not ace.flags & _INHERIT_ONLY]
    denied = granted = 0
    for ace in entries:
        if not ace.is_allow and ace.sid == EVERYONE:
            denied |= ace.mask
    for ace in entries:
        if ace.is_allow and ace.sid not in _TRUSTED:
            granted |= 0xFFFFFFFF if ace.mask & GENERIC_ALL else ace.mask
    return granted & ~denied


def protect_program_folder(folder: Path) -> list[str]:
    """Let only administrators change ``folder``, and nobody else replace it. Returns what was changed, for the user."""
    folder = Path(os.path.abspath(folder))
    if is_protected_program(folder / "program"):
        return []
    _check_place(folder)
    changes = [change for parent in reversed(folder.parents) for change in _protect_parent(parent)]
    _lock(folder)
    return [*changes, f"Only administrators can change {folder} now."]


def _check_place(folder: Path) -> None:
    if folder.parent == folder:
        raise ProgramFolderError(f"{folder} is a whole disk; put the program in a folder of its own.")
    if str(folder).startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) != _LOCAL_DISK:  # type: ignore[attr-defined]
        raise ProgramFolderError(f"{folder} is not on a local disk; the service cannot run from there.")
    for path in (folder, *folder.parents):
        if _is_link(path):
            raise ProgramFolderError(f"{path} is a link to another place; install in a real folder.")
    program = Path(sys.executable).name.lower()
    others = [
        entry.name
        for entry in folder.iterdir()
        if entry.name.lower() not in (program, "_internal")
        and (entry.is_dir() or entry.suffix.lower() in (".exe", ".dll", ".bat", ".cmd", ".ps1"))
    ]
    if others:
        raise ProgramFolderError(
            f"{folder} also holds other programs or folders ({', '.join(sorted(others)[:3])}); put the program in a folder of its own."
        )


def _protect_parent(parent: Path) -> list[str]:
    is_disk = parent.parent == parent
    owner, aces = _security(parent)
    rights = users_rights(aces)
    if rights & _CONTROL:
        raise ProgramFolderError(
            f"Users have full control of {parent}, so they could replace the service's program. Give them at most "
            f"Modify there (Properties, Security), or install in another folder."
        )
    if is_disk:
        return []  # nobody can rename or delete a disk
    changes = []
    if owner not in _TRUSTED_OWNERS:
        _icacls(parent, "/setowner", f"*{ADMINISTRATORS}")
        changes.append(f"Administrators own {parent} now; its rights could be changed by its earlier owner.")
    if rights & DELETE:
        # Administrators can still do both: they have the right on the folder above.
        _icacls(parent, "/deny", f"*{EVERYONE}:(DE)")
        changes.append(f"Users cannot rename or delete {parent} itself any more. What is in it is not affected.")
    return changes


def _lock(folder: Path) -> None:
    _icacls(folder, "/setowner", f"*{ADMINISTRATORS}")
    _icacls(folder, "/reset")
    _icacls(
        folder,
        "/inheritance:r",
        "/grant:r",
        f"*{SYSTEM}:(OI)(CI)F",
        f"*{ADMINISTRATORS}:(OI)(CI)F",
        f"*{USERS}:(OI)(CI)RX",
    )
    # From here on no user can add anything; what is already there may still belong to one.
    for root, folders, files in os.walk(folder):
        for name in (*folders, *files):
            if _is_link(Path(root, name)):
                raise ProgramFolderError(f"{Path(root, name)} is a link to another place; install the program again.")
    _icacls(folder / "*", "/setowner", f"*{ADMINISTRATORS}", "/T", "/L", "/Q")
    _icacls(folder / "*", "/reset", "/T", "/L", "/Q")
    owner, aces = _security(folder)
    if owner not in _TRUSTED_OWNERS or users_rights(aces) & (_CONTROL | _WRITE | DELETE):
        raise ProgramFolderError(f"The rights on {folder} could not be set; users can still change it.")


def _is_link(path: Path) -> bool:
    return bool(getattr(os.lstat(path), "st_file_attributes", 0) & 0x400)  # any reparse point: symlink, junction


def _security(path: Path) -> tuple[str, list[Ace]]:
    try:
        return _read_security(path)
    except Exception as error:  # pywin32 has its own error type, and none for entries it does not know
        raise ProgramFolderError(f"The rights on {path} could not be read: {error}") from error


def _read_security(path: Path) -> tuple[str, list[Ace]]:
    import win32security  # type: ignore[import-not-found]

    wanted = win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION
    descriptor = win32security.GetNamedSecurityInfo(str(path), win32security.SE_FILE_OBJECT, wanted)
    owner = win32security.ConvertSidToStringSid(descriptor.GetSecurityDescriptorOwner())
    dacl = descriptor.GetSecurityDescriptorDacl()
    if dacl is None:  # no list at all: everybody may do everything
        return owner, [Ace(True, 0, GENERIC_ALL, EVERYONE)]
    aces = []
    for index in range(dacl.GetAceCount()):
        ace = dacl.GetAce(index)
        (kind, flags), mask, sid = ace[0], ace[1], ace[-1]
        aces.append(Ace(kind in (0, 5, 9, 11), flags, mask & 0xFFFFFFFF, win32security.ConvertSidToStringSid(sid)))
    return owner, aces


def _icacls(path: Path, *arguments: str) -> None:
    done = subprocess.run(
        [system_tool("icacls.exe"), str(path), *arguments],
        capture_output=True,
        timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).decode("mbcs" if os.name == "nt" else "utf-8", "replace").strip()
        raise ProgramFolderError(f"The rights on {path} could not be set: {detail[:300]}")


__all__ = ["Ace", "ProgramFolderError", "protect_program_folder", "users_rights"]
