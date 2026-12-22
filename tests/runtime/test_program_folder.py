"""The program folder on real Windows, attacked by an ordinary user of the computer."""

from __future__ import annotations

import contextlib
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from src.core import program_folder
from src.core.program_folder import (
    DELETE,
    EVERYONE,
    SYSTEM,
    USERS,
    Ace,
    ProgramFolderError,
    check_program_folder,
    prepare_program_folder,
    users_rights,
)

MODIFY = 0x001301BF
FULL = 0x001F01FF
AUTHENTICATED = "S-1-5-11"
PROGRAM = "LabMango.exe"
on_windows_ci = pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("CI"), reason="makes folders and a user; needs a Windows CI run"
)


def test_rights_of_users_leave_out_administrators_inherited_only_and_denied_entries():
    assert users_rights([Ace(True, 0, FULL, SYSTEM), Ace(True, 0x0B, MODIFY, AUTHENTICATED)]) == 0
    assert users_rights([Ace(True, 0, MODIFY, AUTHENTICATED)]) & DELETE
    denied = [Ace(False, 0, DELETE, EVERYONE), Ace(True, 0, MODIFY, AUTHENTICATED)]
    assert not users_rights(denied) & DELETE
    # A denial for one group says nothing about the others.
    assert users_rights([Ace(False, 0, DELETE, USERS), Ace(True, 0, MODIFY, AUTHENTICATED)]) & DELETE
    assert users_rights([Ace(True, 0, 0x10000000, USERS)]) & DELETE
    assert users_rights([Ace(True, 0, FULL, "S-1-5-21-1")], {SYSTEM, "S-1-5-21-1"}) == 0


def test_a_denial_after_the_entry_that_allows_takes_nothing_away():
    assert users_rights([Ace(True, 0, FULL, USERS), Ace(False, 0, 0xFFFFFFFF, EVERYONE)]) == FULL


@pytest.mark.parametrize(
    "path",
    [
        "C:\\",
        "C:",
        "LabMango",
        r"\\server\share\LabMango",
        r"C:\a&b",
        r"C:\a!b",
        r"C:\%TEMP%",
        'C:\\a"b',
        r"C:\a[1]",
        r"C:\a;b",
    ],
)
def test_paths_that_setup_could_misread_are_refused(path):
    with pytest.raises(ProgramFolderError):
        prepare_program_folder(path, program=PROGRAM)


@pytest.fixture
def central():
    """A shared tool folder as Windows makes it below ``C:\\``: every signed-in user may change it."""
    folder = Path(os.environ["SystemDrive"] + "\\", f"LabMangoCi_{uuid.uuid4().hex[:8]}")
    folder.mkdir()
    grant(folder, f"*{AUTHENTICATED}:(OI)(CI)M")
    yield folder
    subprocess.run(["cmd", "/c", "rd", "/s", "/q", str(folder)], capture_output=True)


@pytest.fixture(scope="module")
def as_user():
    """Run a block as an ordinary user, who is a member of Users only."""
    import win32con
    import win32security

    name, password = f"ci{uuid.uuid4().hex[:8]}", f"Aa1!{secrets.token_hex(5)}"
    subprocess.run(["net", "user", name, password, "/add"], check=True, capture_output=True)
    token = win32security.LogonUser(
        name, ".", password, win32con.LOGON32_LOGON_INTERACTIVE, win32con.LOGON32_PROVIDER_DEFAULT
    )

    @contextlib.contextmanager
    def impersonate():
        win32security.ImpersonateLoggedOnUser(token)
        try:
            yield
        finally:
            win32security.RevertToSelf()

    impersonate.name = name  # type: ignore[attr-defined]
    yield impersonate
    token.Close()
    subprocess.run(["net", "user", name, "/delete"], capture_output=True)


def grant(folder: Path, entry: str) -> None:
    subprocess.run(["icacls", str(folder), "/grant", entry], check=True, capture_output=True)


def install(app: Path) -> None:
    """What the installer does after the folder is prepared."""
    (app / "_internal").mkdir(exist_ok=True)
    (app / PROGRAM).write_bytes(b"program")
    (app / "_internal" / "library.dll").write_bytes(b"library")


@on_windows_ci
def test_a_user_cannot_change_or_replace_the_program_but_keeps_the_shared_folder(central, as_user):
    app = central / "Tools" / "LabMango"  # "Tools" does not exist either
    changes = prepare_program_folder(app, program=PROGRAM)
    assert any(str(central) in change for change in changes)
    install(app)
    check_program_folder(app)

    attacks = {
        "replace the program": lambda: (app / PROGRAM).write_bytes(b"evil"),
        "delete the program": lambda: (app / PROGRAM).unlink(),
        "change a library": lambda: (app / "_internal" / "library.dll").write_bytes(b"evil"),
        "add a library beside it": lambda: (app / "version.dll").write_bytes(b"evil"),
        "add a library inside": lambda: (app / "_internal" / "evil.dll").write_bytes(b"evil"),
        "move the program folder": lambda: app.rename(central / "moved"),
        "move the folder above": lambda: app.parent.rename(central / "moved"),
        "move the shared folder": lambda: central.rename(f"{central}_moved"),
    }
    with as_user():
        for attack, run in attacks.items():
            with pytest.raises(PermissionError):
                run()
                pytest.fail(f"a user could {attack}")
        assert (app / PROGRAM).read_bytes() == b"program"  # and start it
        other = central / "OtherTool"
        other.mkdir()
        (other / "tool.txt").write_text("1")
        other.rename(central / "Renamed")  # other tools work as before
    assert prepare_program_folder(app, program=PROGRAM) == []  # an upgrade accepts the folder and repeats nothing
    assert (app / PROGRAM).read_bytes() == b"program"


@on_windows_ci
def test_a_program_unpacked_into_a_shared_folder_is_refused(central, as_user):
    app = central / "LabMango"
    app.mkdir()
    install(app)
    with pytest.raises(ProgramFolderError, match="Users can"):
        check_program_folder(app)
    with pytest.raises(ProgramFolderError):
        prepare_program_folder(app, program=PROGRAM)
    assert (app / PROGRAM).read_bytes() == b"program"


@on_windows_ci
def test_a_file_a_user_owns_in_the_locked_folder_is_found(central, as_user):
    app = central / "LabMango"
    prepare_program_folder(app, program=PROGRAM)
    install(app)
    library = app / "_internal" / "library.dll"
    subprocess.run(["icacls", str(library), "/setowner", as_user.name], check=True, capture_output=True)
    with pytest.raises(ProgramFolderError, match="library.dll"):
        check_program_folder(app)


@on_windows_ci
def test_a_shared_folder_made_by_a_user_is_refused(central, as_user):
    with as_user():
        theirs = central / "Tools"
        theirs.mkdir()
    with pytest.raises(ProgramFolderError, match="not an administrator"):
        prepare_program_folder(theirs / "LabMango", program=PROGRAM)
    assert not (theirs / "LabMango").exists()


@on_windows_ci
def test_an_administrator_through_a_domain_group_can_install(central, monkeypatch):
    monkeypatch.setattr(program_folder, "_administrator_accounts", set)  # not in the computer's own list
    app = central / "LabMango"
    subprocess.run(["icacls", str(central), "/setowner", os.environ["USERNAME"]], check=True, capture_output=True)
    assert any("own" in change for change in prepare_program_folder(app, program=PROGRAM))
    install(app)
    check_program_folder(app)


@on_windows_ci
def test_full_control_for_users_above_is_refused(central):
    grant(central, f"*{AUTHENTICATED}:(OI)(CI)F")
    with pytest.raises(ProgramFolderError, match="full control"):
        prepare_program_folder(central / "LabMango", program=PROGRAM)


@on_windows_ci
def test_a_program_that_already_holds_the_shared_folder_for_deletion_is_found(central, as_user):
    import win32con
    import win32file

    with as_user():
        held = win32file.CreateFileW(
            str(central),
            win32con.DELETE,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE,
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_BACKUP_SEMANTICS,
            None,
        )
    try:
        for _ in range(2):  # trying again does not make it safe
            with pytest.raises(ProgramFolderError, match="Restart the computer"):
                prepare_program_folder(central / "LabMango", program=PROGRAM)
    finally:
        held.Close()
    prepare_program_folder(central / "LabMango", program=PROGRAM)


@on_windows_ci
def test_a_folder_shared_with_everyone_stays_usable_and_cannot_be_replaced(central, as_user):
    subprocess.run(["icacls", str(central), "/remove", f"*{AUTHENTICATED}"], check=True, capture_output=True)
    subprocess.run(["icacls", str(central), "/inheritance:d"], check=True, capture_output=True)
    grant(central, f"*{EVERYONE}:(OI)(CI)M")
    app = central / "LabMango"
    prepare_program_folder(app, program=PROGRAM)
    install(app)
    check_program_folder(app)
    with as_user():
        (central / "tool.txt").write_text("1")
        (central / "tool.txt").unlink()
        with pytest.raises(PermissionError):
            central.rename(f"{central}_moved")


@on_windows_ci
def test_a_handle_from_before_the_rights_were_reduced_is_found(central, as_user):
    import win32con
    import win32file

    share = win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE
    with as_user():
        held = win32file.CreateFileW(
            str(central),
            win32con.DELETE,
            share,
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_BACKUP_SEMANTICS,
            None,
        )
    try:
        subprocess.run(["icacls", str(central), "/inheritance:r"], check=True, capture_output=True)
        for sid, rights in ((SYSTEM, "F"), (program_folder.ADMINISTRATORS, "F"), (USERS, "RX")):
            grant(central, f"*{sid}:(OI)(CI){rights}")
        subprocess.run(["icacls", str(central), "/remove", f"*{AUTHENTICATED}"], check=True, capture_output=True)
        with pytest.raises(ProgramFolderError, match="Restart the computer"):
            prepare_program_folder(central / "LabMango", program=PROGRAM)
    finally:
        held.Close()


@on_windows_ci
def test_the_account_of_an_administrator_may_have_full_control(central):
    grant(central, f"{os.environ['USERNAME']}:(OI)(CI)F")
    prepare_program_folder(central / "LabMango", program=PROGRAM)


@on_windows_ci
@pytest.mark.parametrize("sees_link", [True, False])
def test_a_folder_that_became_a_link_meanwhile_is_found(central, monkeypatch, sees_link):
    """An empty folder can be made a link; at worst just after its path was resolved."""
    shared, victim = central / "Tools", central / "victim"
    victim.mkdir()
    create = program_folder._create_locked

    def swap_first(folder):
        shared.rmdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(shared), str(victim)], check=True, capture_output=True)
        if not sees_link:
            monkeypatch.setattr(program_folder.os.path, "realpath", lambda path: str(path))
        create(folder)

    monkeypatch.setattr(program_folder, "_create_locked", swap_first)
    with pytest.raises(ProgramFolderError, match="leads to"):
        prepare_program_folder(shared / "LabMango", program=PROGRAM)


@on_windows_ci
def test_nothing_above_the_program_can_be_replaced_while_it_is_checked(central):
    app = central / "Tools" / "LabMango"
    app.mkdir(parents=True)
    with program_folder._open(app), pytest.raises(PermissionError):
        central.rename(f"{central}_moved")


@on_windows_ci
def test_a_substituted_drive_is_refused(central):
    subprocess.run(["subst", "Q:", str(central)], check=True, capture_output=True)
    try:
        with pytest.raises(ProgramFolderError, match="leads to"):
            prepare_program_folder(r"Q:\LabMango", program=PROGRAM)
    finally:
        subprocess.run(["subst", "Q:", "/d"], check=True, capture_output=True)


@on_windows_ci
def test_links_and_folders_with_other_files_are_refused(central):
    (central / "OtherTool").mkdir()
    with pytest.raises(ProgramFolderError, match="folder of its own"):
        prepare_program_folder(central, program=PROGRAM)
    link = central / "link"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(central / "OtherTool")], check=True, capture_output=True
    )
    with pytest.raises(ProgramFolderError, match="leads to"):
        prepare_program_folder(link / "LabMango", program=PROGRAM)
    assert not (central / "OtherTool" / "LabMango").exists()


@on_windows_ci
def test_a_folder_below_program_files_needs_no_change():
    app = Path(os.environ["ProgramFiles"]) / f"LabMangoCi_{uuid.uuid4().hex[:8]}"
    try:
        assert prepare_program_folder(app, program=PROGRAM) == []
        install(app)
        check_program_folder(app)
        grant(app / "_internal", f"*{USERS}:M")
        with pytest.raises(ProgramFolderError):
            check_program_folder(app)
    finally:
        subprocess.run(["cmd", "/c", "rd", "/s", "/q", str(app)], capture_output=True)
