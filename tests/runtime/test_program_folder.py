from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from src.core import program_folder
from src.core.program_folder import DELETE, EVERYONE, SYSTEM, USERS, Ace, ProgramFolderError, users_rights

MODIFY = 0x001301BF
AUTHENTICATED = "S-1-5-11"
on_windows_ci = pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("CI"), reason="changes rights below C:\\; needs a Windows CI run"
)


def test_rights_of_users_leave_out_administrators_inherited_only_and_denied_entries():
    assert users_rights([Ace(True, 0, 0x001F01FF, SYSTEM), Ace(True, 0x0B, MODIFY, AUTHENTICATED)]) == 0
    assert users_rights([Ace(True, 0, MODIFY, AUTHENTICATED)]) & DELETE
    denied = [Ace(False, 0, DELETE, EVERYONE), Ace(True, 0, MODIFY, AUTHENTICATED)]
    assert not users_rights(denied) & DELETE
    # A denial for one group says nothing about the others.
    assert users_rights([Ace(False, 0, DELETE, USERS), Ace(True, 0, MODIFY, AUTHENTICATED)]) & DELETE
    assert users_rights([Ace(True, 0, 0x10000000, USERS)]) & DELETE


@pytest.fixture
def central():
    folder = Path(os.environ["SystemDrive"] + "\\", f"LabMangoCi_{uuid.uuid4().hex[:8]}")
    app = folder / "LabMango"
    (app / "_internal").mkdir(parents=True)
    (app / Path(sys.executable).name).write_bytes(b"program")
    (app / "_internal" / "library.dll").write_bytes(b"library")
    grant(folder, f"*{AUTHENTICATED}:(OI)(CI)M")
    yield folder
    subprocess.run(["cmd", "/c", "rd", "/s", "/q", str(folder)], capture_output=True)


def grant(folder: Path, entry: str) -> None:
    subprocess.run(["icacls", str(folder), "/grant", entry], check=True, capture_output=True)


def rights(path: Path) -> int:
    return users_rights(program_folder._security(path)[1])


@on_windows_ci
def test_a_central_folder_stays_usable_and_the_program_in_it_is_locked(central):
    app = central / "LabMango"
    grant(app / "_internal" / "library.dll", f"*{USERS}:F")
    assert rights(app) & DELETE and rights(central) & DELETE

    assert any(str(central) in change for change in program_folder.protect_program_folder(app))

    read_and_run = 0x001200A9
    for path in (app, app / "_internal", app / "_internal" / "library.dll", app / Path(sys.executable).name):
        assert rights(path) == read_and_run, path
        assert program_folder._security(path)[0] == program_folder.ADMINISTRATORS
    assert not rights(central) & DELETE and rights(central) & 0x2  # other tools can still be added
    other = central / "OtherTool"
    other.mkdir()
    assert rights(other) & DELETE  # and changed
    assert len(program_folder.protect_program_folder(app)) == 1  # a second run finds the parent done


@on_windows_ci
def test_unsafe_places_are_refused(central, tmp_path):
    app = central / "LabMango"
    with pytest.raises(ProgramFolderError, match="other programs or folders"):
        program_folder.protect_program_folder(central)
    grant(central, f"*{AUTHENTICATED}:(OI)(CI)F")
    with pytest.raises(ProgramFolderError, match="full control"):
        program_folder.protect_program_folder(app)
    link = central / "link"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(app)], check=True, capture_output=True)
    with pytest.raises(ProgramFolderError, match="link"):
        program_folder.protect_program_folder(link)
    with pytest.raises(ProgramFolderError, match="local disk"):
        program_folder.protect_program_folder(Path(r"\\server\share\LabMango"))
