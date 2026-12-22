"""Gives the program a folder that no ordinary user can change or replace, wherever it is installed.

The Windows service runs as SYSTEM and administrators run the program too, so whoever can change it controls the
computer. The folder may lie in a place that users share, such as ``C:\\pacman\\LabMango``:

- The installer calls ``prepare_program_folder`` from a protected copy of the program *before* any file goes there. It
  creates the folder with its final rights in one step, so there is no moment in which a user could put something in.
- A user who can rename or delete ``C:\\pacman`` could put another folder in its place. That right is taken away on the
  folders above; users keep working in them. Where that is not enough, the install is refused with the reason.
- ``check_program_folder`` only looks. Setup and ``service install`` call it, so a program that was unpacked into a
  folder users can write to is never set up: locking it then would keep whatever they had put in before.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
from pathlib import Path
from typing import Iterable, NamedTuple

from .winsys import is_elevated, system_tool

SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
USERS = "S-1-5-32-545"
EVERYONE = "S-1-1-0"
_TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
_CREATOR_OWNER, _OWNER_RIGHTS = "S-1-3-0", "S-1-3-4"  # as good as the owner, who is checked
_TRUSTED_OWNERS = frozenset({SYSTEM, ADMINISTRATORS, _TRUSTED_INSTALLER})
_TRUSTED = _TRUSTED_OWNERS | {_CREATOR_OWNER, _OWNER_RIGHTS}

DELETE = 0x00010000
_CONTROL = 0x00000040 | 0x00040000 | 0x00080000  # delete children, change the rights, take ownership
_WRITE = 0x00000002 | 0x00000004 | 0x00000010 | 0x00000100  # data, append, attributes
_ANY_CHANGE = _CONTROL | _WRITE | DELETE
_GENERIC_ALL, _GENERIC_WRITE = 0x10000000, 0x40000000
_INHERIT_ONLY = 0x08
_ALLOW_KINDS = (0, 5, 9, 11)
_LOCAL_DISK = 3
_ALREADY_EXISTS = 183
_SHARING_VIOLATION = 32

# Administrators own it; they and SYSTEM may do everything, users may read and start. Nothing is inherited.
_FOLDER_RIGHTS = "O:BAG:BAD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
# Setup writes the path into a batch file and a scheduled task, where these have a meaning of their own.
_REFUSED_CHARACTERS = re.compile(r'[&!%^"<>|?*\x00-\x1f]')


class ProgramFolderError(Exception):
    """The folder is not safe; the message says why and what to do."""


class Ace(NamedTuple):
    is_allow: bool
    flags: int
    mask: int
    sid: str


def users_rights(aces: Iterable[Ace], *, ignore_denials: bool = False) -> int:
    """What accounts other than administrators and Windows may do with the folder itself.

    Entries count in their order, as Windows reads them: a denial that comes after an allowing entry takes nothing
    away. Only a denial for everyone counts, because the others leave somebody out.
    """
    denied = granted = 0
    for ace in aces:
        if ace.flags & _INHERIT_ONLY:
            continue
        mask = ace.mask
        if mask & _GENERIC_ALL:
            mask = 0xFFFFFFFF
        elif mask & _GENERIC_WRITE:
            mask |= _WRITE
        if not ace.is_allow:
            denied |= mask if ace.sid == EVERYONE and not ignore_denials else 0
        elif ace.sid not in _TRUSTED:
            granted |= mask & ~denied
    return granted


def prepare_program_folder(path: str | Path, *, program: str) -> list[str]:
    """Create the program folder so that only administrators can change or replace it, or accept the one of an earlier
    install. ``program`` is the name of the program file. Returns what was changed on the folders above.
    """
    folder = _real_folder(path)
    changes: list[str] = []
    found = os.listdir(folder) if folder.exists() else None
    if found:
        others = sorted(name for name in found if name.lower() not in (program.lower(), "_internal"))
        others = [name for name in others if not name.lower().startswith(f"{Path(program).stem.lower()}.bak")]
        if others:
            raise ProgramFolderError(
                f"{folder} also holds other files ({', '.join(others[:3])}). Give the program a folder of its own, "
                f"such as {folder / Path(program).stem}."
            )
    for parent in reversed(folder.parents):
        if parent.parent != parent and not parent.exists():
            parent.mkdir(exist_ok=True)
        changes += _protect_parent(parent)
    if not found:
        if found is not None:
            folder.rmdir()  # empty, but with the rights of whoever made it
        _create_locked(folder)
    check_program_folder(folder)  # sees it when anything was swapped meanwhile
    return changes


def check_program_folder(path: str | Path) -> None:
    """Raise ``ProgramFolderError`` if a user could change or replace the folder or anything in it. Changes nothing."""
    folder = _real_folder(path)
    for parent in folder.parents:
        owner, aces = _security(parent)
        wanted = _CONTROL if parent.parent == parent else _CONTROL | DELETE  # nobody can rename a disk
        if users_rights(aces) & wanted or not _is_trusted_owner(owner):
            raise ProgramFolderError(f"Users can replace {parent}, and with it the program in {folder}.")
    _check_locked(folder)
    for root, folders, files in os.walk(folder):
        for name in (*folders, *files):
            _check_locked(Path(root, name))


def _check_locked(path: Path) -> None:
    if _is_link(path):
        raise ProgramFolderError(f"{path} is a link to another place.")
    owner, aces = _security(path)
    if users_rights(aces) & _ANY_CHANGE or not _is_trusted_owner(owner):
        raise ProgramFolderError(f"Users can change {path}.")


def _real_folder(path: str | Path) -> Path:
    text = str(path).rstrip("\\")
    if not re.match(r"^[A-Za-z]:\\[^\\]", text):
        raise ProgramFolderError(
            f"{path} is not a folder on a local disk; give a full path such as C:\\Tools\\LabMango."
        )
    if _REFUSED_CHARACTERS.search(text):
        raise ProgramFolderError(f'{path} contains one of & ! % ^ " < > | ? *; choose another name.')
    folder = Path(os.path.abspath(text))
    if ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) != _LOCAL_DISK:  # type: ignore[attr-defined]
        raise ProgramFolderError(f"{folder} is not on a local disk; the service cannot run from there.")
    real = os.path.realpath(folder)
    if os.path.normcase(real) != os.path.normcase(folder):  # a link, a substituted drive or a short name
        raise ProgramFolderError(f"{folder} leads to {real}; give that path if it is the right one.")
    return folder


def _protect_parent(parent: Path) -> list[str]:
    owner, aces = _security(parent)
    if parent.parent == parent:
        if users_rights(aces) & _CONTROL:
            raise ProgramFolderError(f"Users have full control of the disk {parent}; install on another one.")
        return []
    if not _is_trusted_owner(owner):
        raise ProgramFolderError(
            f"{parent} belongs to an account that is not an administrator and can always change its rights. "
            f'Make administrators the owner (icacls "{parent}" /setowner *{ADMINISTRATORS}), restart the computer '
            f"and install again."
        )
    if users_rights(aces) & _CONTROL:
        raise ProgramFolderError(
            f"Users have full control of {parent}, so they could replace the program. Give them at most Modify there "
            f"(Properties, Security), restart the computer and install again."
        )
    changes = []
    if users_rights(aces) & DELETE:
        # Administrators can still do both: they have the right on the folder above.
        _icacls(parent, "/deny", f"*{EVERYONE}:(DE)")
        changes.append(f"Users cannot rename or delete {parent} itself any more. What is in it is not affected.")
    if owner not in _TRUSTED_OWNERS:  # one administrator's account, which also runs programs without those rights
        _icacls(parent, "/setowner", f"*{ADMINISTRATORS}")
        changes.append(f"Administrators own {parent} now.")
    owner, aces = _security(parent)
    if owner not in _TRUSTED_OWNERS or users_rights(aces) & (_CONTROL | DELETE):
        raise ProgramFolderError(f"The rights on {parent} could not be set; users can still replace it.")
    if users_rights(aces, ignore_denials=True) & DELETE and _is_open_for_deletion(parent):
        raise ProgramFolderError(
            f"A running program opened {parent} before it was protected and could still replace it. Restart the "
            f"computer and install again."
        )
    return changes


def _create_locked(folder: Path) -> None:
    import pywintypes  # type: ignore[import-not-found]
    import win32file  # type: ignore[import-not-found]
    import win32security  # type: ignore[import-not-found]

    attributes = pywintypes.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        _FOLDER_RIGHTS, win32security.SDDL_REVISION_1
    )
    try:
        win32file.CreateDirectoryW(str(folder), attributes)
    except pywintypes.error as error:
        if error.winerror == _ALREADY_EXISTS:
            raise ProgramFolderError(f"{folder} exists already; remove it or choose another folder.") from error
        raise ProgramFolderError(f"{folder} could not be created: {error.strerror}") from error


def _is_open_for_deletion(folder: Path) -> bool:
    """Whether some program holds the folder open with the right to delete or rename it: that outlives a denial."""
    import pywintypes  # type: ignore[import-not-found]
    import win32con  # type: ignore[import-not-found]
    import win32file  # type: ignore[import-not-found]

    try:
        win32file.CreateFileW(
            str(folder),
            win32con.GENERIC_READ,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,  # not shared for deletion
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_BACKUP_SEMANTICS,
            None,
        ).Close()
    except pywintypes.error as error:
        if error.winerror == _SHARING_VIOLATION:
            return True
        raise ProgramFolderError(f"{folder} could not be opened: {error.strerror}") from error
    return False


def _is_link(path: Path) -> bool:
    return bool(getattr(os.lstat(path), "st_file_attributes", 0) & 0x400)  # any reparse point: symlink, junction


def _is_trusted_owner(sid: str) -> bool:
    return sid in _TRUSTED_OWNERS or sid == _elevated_user() or sid in _administrator_accounts()


def _elevated_user() -> str | None:
    """Who runs this with administrator rights: possibly a member through a domain group, which the list leaves out."""
    import win32api  # type: ignore[import-not-found]
    import win32con  # type: ignore[import-not-found]
    import win32security  # type: ignore[import-not-found]

    if not is_elevated():
        return None
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    return win32security.ConvertSidToStringSid(win32security.GetTokenInformation(token, win32security.TokenUser)[0])


def _administrator_accounts() -> set[str]:
    """Accounts that are direct members of this computer's Administrators group."""
    import win32net  # type: ignore[import-not-found]
    import win32security  # type: ignore[import-not-found]

    name = win32security.LookupAccountSid(None, win32security.ConvertStringSidToSid(ADMINISTRATORS))[0]
    accounts, resume = set(), 0
    while True:
        members, _total, resume = win32net.NetLocalGroupGetMembers(None, name, 0, resume)
        accounts |= {win32security.ConvertSidToStringSid(member["sid"]) for member in members}
        if not resume:
            return accounts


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
        return owner, [Ace(True, 0, _GENERIC_ALL, EVERYONE)]
    aces = []
    for index in range(dacl.GetAceCount()):
        ace = dacl.GetAce(index)
        (kind, flags), mask, sid = ace[0], ace[1], ace[-1]
        aces.append(Ace(kind in _ALLOW_KINDS, flags, mask & 0xFFFFFFFF, win32security.ConvertSidToStringSid(sid)))
    return owner, aces


def _icacls(path: Path, *arguments: str) -> None:
    done = subprocess.run(
        [system_tool("icacls.exe"), str(path), *arguments],
        capture_output=True,
        timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).decode("mbcs" if os.name == "nt" else "utf-8", "replace").strip()
        raise ProgramFolderError(f"The rights on {path} could not be set: {detail[:300]}")


__all__ = ["Ace", "ProgramFolderError", "check_program_folder", "prepare_program_folder", "users_rights"]
