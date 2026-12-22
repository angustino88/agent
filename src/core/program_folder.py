"""Gives the program a folder that no ordinary user can change or replace, wherever it is installed.

The Windows service runs as SYSTEM and administrators run the program too, so whoever can change it controls the
computer. The folder may lie in a place that users share, such as ``D:\\Tools\\LabMango``:

- The installer calls ``prepare_program_folder`` from a protected copy of the program *before* any file goes there. It
  creates the folder with its final rights in one step, so there is no moment in which a user could put something in.
- A user who can rename or delete ``D:\\Tools`` could put another folder in its place. That right is taken away on the
  folders above; users keep working in them. Where that is not enough, the install is refused with the reason.
- An empty folder can be turned into a link by everyone who may write to it. So rights are read and set through open
  handles that do not follow links, after the program folder in it exists and is held open: a folder with something in
  it cannot become a link, and none above a folder that is held open can be renamed.
- ``check_program_folder`` only looks. Setup and ``service install`` call it, so a program that was unpacked into a
  folder users can write to is never set up: locking it then would keep whatever they had put in before.
"""

from __future__ import annotations

import ctypes
import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, NamedTuple

from .winsys import is_elevated

SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
USERS = "S-1-5-32-545"
EVERYONE = "S-1-1-0"
_TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
_CREATOR_OWNER, _OWNER_RIGHTS = "S-1-3-0", "S-1-3-4"  # as good as the owner, who is checked
_TRUSTED_OWNERS = frozenset({SYSTEM, ADMINISTRATORS, _TRUSTED_INSTALLER})
_TRUSTED = _TRUSTED_OWNERS | {_CREATOR_OWNER, _OWNER_RIGHTS}

DELETE = 0x00010000
_READ_CONTROL, _WRITE_DAC, _WRITE_OWNER = 0x00020000, 0x00040000, 0x00080000
_LIST = 0x00000001
_CONTROL = 0x00000040 | 0x00040000 | 0x00080000  # delete children, change the rights, take ownership
_WRITE = 0x00000002 | 0x00000004 | 0x00000010 | 0x00000100  # data, append, attributes
_ANY_CHANGE = _CONTROL | _WRITE | DELETE
_GENERIC_ALL, _GENERIC_WRITE = 0x10000000, 0x40000000
_INHERIT_ONLY = 0x08
_ALLOW_KINDS = (0, 5, 9, 11)
_LOCAL_DISK = 3
_ALREADY_EXISTS = 183
_SHARING_VIOLATION = 32
_OPEN_LINK_ITSELF = 0x00200000  # FILE_FLAG_OPEN_REPARSE_POINT

# Administrators own it; they and SYSTEM may do everything, users may read and start. Nothing is inherited.
_FOLDER_RIGHTS = "O:BAG:BAD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
# These have a meaning of their own in a batch file, the scheduled task, PowerShell or PATH.
_REFUSED_CHARACTERS = re.compile(r'[&!%^"<>|?*;`\[\]\x00-\x1f]')


class ProgramFolderError(Exception):
    """The folder is not safe; the message says why and what to do."""


class Ace(NamedTuple):
    is_allow: bool
    flags: int
    mask: int
    sid: str


def users_rights(aces: Iterable[Ace], trusted: Iterable[str] = _TRUSTED) -> int:
    """What accounts other than the trusted ones (administrators and Windows) may do with the folder itself.

    Entries count in their order, as Windows reads them: a denial that comes after an allowing entry takes nothing
    away. Only a denial for everyone counts, because the others leave somebody out.
    """
    denied = granted = 0
    trusted = frozenset(trusted)
    for ace in aces:
        if ace.flags & _INHERIT_ONLY:
            continue
        mask = ace.mask
        if mask & _GENERIC_ALL:
            mask = 0xFFFFFFFF
        elif mask & _GENERIC_WRITE:
            mask |= _WRITE
        if not ace.is_allow:
            denied |= mask if ace.sid == EVERYONE else 0
        elif ace.sid not in trusted:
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
    with _open(folder) as held:  # from here on nothing above it can be renamed or become a link
        _check_locked(folder, held)
        for parent in folder.parents:
            with _open(parent, _READ_CONTROL) as handle:
                owner, aces = _security(parent, handle)
            wanted = _CONTROL if parent.parent == parent else _CONTROL | DELETE  # nobody can rename a disk
            if _users_rights(aces) & wanted or not _is_trusted_owner(owner):
                raise ProgramFolderError(f"Users can replace {parent}, and with it the program in {folder}.")
        for root, folders, files in os.walk(folder):
            for name in (*folders, *files):
                item = Path(root, name)
                with _open(item, _READ_CONTROL) as handle:
                    _check_locked(item, handle)


def _check_locked(path: Path, handle: Any) -> None:
    owner, aces = _security(path, handle)
    if _users_rights(aces) & _ANY_CHANGE or not _is_trusted_owner(owner):
        raise ProgramFolderError(f"Users can change {path}.")


def _real_folder(path: str | Path) -> Path:
    text = str(path).rstrip("\\")
    if not re.match(r"^[A-Za-z]:\\[^\\]", text):
        raise ProgramFolderError(
            f"{path} is not a folder on a local disk; give a full path such as C:\\Tools\\LabMango."
        )
    if _REFUSED_CHARACTERS.search(text):
        raise ProgramFolderError(f'{path} contains one of & ! % ^ " < > | ? * ; ` [ ]; choose another name.')
    folder = Path(os.path.abspath(text))
    if ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) != _LOCAL_DISK:  # type: ignore[attr-defined]
        raise ProgramFolderError(f"{folder} is not on a local disk; the service cannot run from there.")
    real = os.path.realpath(folder)
    if os.path.normcase(real) != os.path.normcase(folder):  # a link, a substituted drive or a short name
        raise ProgramFolderError(f"{folder} leads to {real}; give that path if it is the right one.")
    return folder


def _protect_parent(parent: Path) -> list[str]:
    is_disk = parent.parent == parent
    with _open(parent, _READ_CONTROL) as handle:
        owner, aces = _security(parent, handle)
    if _users_rights(aces) & _CONTROL:
        raise ProgramFolderError(
            f"Users have full control of the disk {parent}; install on another one."
            if is_disk
            else f"Accounts that are not administrators have full control of {parent}, so they could replace the "
            f"program. Give them at most Modify there (Properties, Security), restart the computer and install again."
        )
    if is_disk:
        return []
    if not _is_trusted_owner(owner):
        raise ProgramFolderError(
            f"{parent} belongs to an account that is not an administrator and can always change its rights. "
            f'Make administrators the owner (icacls "{parent}" /setowner *{ADMINISTRATORS}), restart the computer '
            f"and install again."
        )
    changes = []
    if _users_rights(aces) & DELETE:
        with _open(parent, _READ_CONTROL | _WRITE_DAC) as handle:
            _security(parent, handle)  # still the same folder and no link
            _deny_deletion(handle)
        # Administrators can still do both: they have the right on the folder above.
        changes.append(f"Users cannot rename or delete {parent} itself any more. What is in it is not affected.")
    if owner not in _TRUSTED_OWNERS:  # one administrator's account, which also runs programs without those rights
        with _open(parent, _READ_CONTROL | _WRITE_OWNER) as handle:
            _security(parent, handle)
            _set_owner(handle)
        changes.append(f"Administrators own {parent} now.")
    with _open(parent, _READ_CONTROL) as handle:
        owner, aces = _security(parent, handle)
    if owner not in _TRUSTED_OWNERS or _users_rights(aces) & (_CONTROL | DELETE):
        raise ProgramFolderError(f"The rights on {parent} could not be set; users can still replace it.")
    if _is_open_for_deletion(parent):
        raise ProgramFolderError(
            f"A running program has {parent} open and could still replace it. Restart the computer and install again."
        )
    return changes


def _deny_deletion(handle: Any) -> None:
    """Put a denial for everyone before the other entries. Not with icacls: that also takes DELETE out of an entry that
    allows everyone something in the whole tree, and writes the rights of everything below again.
    """
    import win32security  # type: ignore[import-not-found]

    part = win32security.DACL_SECURITY_INFORMATION
    text = win32security.ConvertSecurityDescriptorToStringSecurityDescriptor(
        win32security.GetKernelObjectSecurity(handle, part), win32security.SDDL_REVISION_1, part
    )
    flags, entries = re.match(r"D:([A-Z]*)(.*)", text, re.S).groups()  # type: ignore[union-attr]
    if "AI" in flags and "AR" not in flags:
        flags = f"AR{flags}"  # Windows keeps "inherits automatically" only when it is asked to
    changed = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"D:{flags}(D;;SD;;;WD){entries}", win32security.SDDL_REVISION_1
    )
    win32security.SetKernelObjectSecurity(handle, part, changed)


def _set_owner(handle: Any) -> None:
    import win32security  # type: ignore[import-not-found]

    owner = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor("O:BA", win32security.SDDL_REVISION_1)
    win32security.SetKernelObjectSecurity(handle, win32security.OWNER_SECURITY_INFORMATION, owner)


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
    try:
        with _open(folder):
            return False
    except _InUse:
        return True


class _InUse(ProgramFolderError):
    pass


@contextmanager
def _open(path: Path, access: int = _READ_CONTROL | _LIST) -> Iterator[Any]:
    """The file or folder itself, never where a link leads. With ``_LIST`` it cannot be renamed or deleted meanwhile,
    and opening fails if a program already may do that."""
    import pywintypes  # type: ignore[import-not-found]
    import win32con  # type: ignore[import-not-found]
    import win32file  # type: ignore[import-not-found]

    try:
        handle = win32file.CreateFileW(
            str(path),
            access,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,  # not shared for deletion
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_BACKUP_SEMANTICS | _OPEN_LINK_ITSELF,
            None,
        )
    except pywintypes.error as error:
        if error.winerror == _SHARING_VIOLATION:
            raise _InUse(f"A running program has {path} open and could replace it. Restart the computer.") from error
        raise ProgramFolderError(f"{path} could not be opened: {error.strerror}") from error
    try:
        yield handle
    finally:
        handle.Close()


def _is_trusted_owner(sid: str) -> bool:
    return sid in _TRUSTED_OWNERS or sid == _elevated_user() or sid in _administrator_accounts()


def _users_rights(aces: list[Ace]) -> int:
    """``users_rights`` without the accounts of administrators, for example the one who made the folder."""
    if not users_rights(aces) & _ANY_CHANGE:  # the usual case, without asking Windows for the accounts
        return 0
    return users_rights(aces, _TRUSTED | _administrator_accounts() | {_elevated_user() or SYSTEM})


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


def _security(path: Path, handle: Any) -> tuple[str, list[Ace]]:
    """Owner and entries of what ``handle`` holds, which must be ``path`` itself."""
    import win32file  # type: ignore[import-not-found]
    import win32timezone  # type: ignore[import-not-found]  # noqa: F401  win32file loads it; named here for the build

    try:
        if win32file.GetFileInformationByHandle(handle)[0] & 0x400:  # any reparse point: symlink, junction
            raise ProgramFolderError(f"{path} is a link to another place.")
        real = win32file.GetFinalPathNameByHandle(handle, 0).removeprefix("\\\\?\\")
        if os.path.normcase(real) != os.path.normcase(path):
            raise ProgramFolderError(f"{path} leads to {real}.")
        return _read_security(handle)
    except ProgramFolderError:
        raise
    except Exception as error:  # pywin32 has its own error type, and none for entries it does not know
        raise ProgramFolderError(f"The rights on {path} could not be read: {error}") from error


def _read_security(handle: Any) -> tuple[str, list[Ace]]:
    import win32security  # type: ignore[import-not-found]

    wanted = win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION
    descriptor = win32security.GetKernelObjectSecurity(handle, wanted)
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


__all__ = ["Ace", "ProgramFolderError", "check_program_folder", "prepare_program_folder", "users_rights"]
