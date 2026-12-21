"""Where the agent keeps what it trusts for commands, and who may change it.

The service runs as SYSTEM, so a file it trusts for commands must not be writable by a signed-in user: with
write access to the pinned keys a user could sign their own commands, and SYSTEM would run them. These files
live in ``<agent_home>/commands``:

* ``command_keys.json``: pinned verify keys (``keys.py``);
* ``command_checkpoint.json`` and ``command_journal.json``: the command being carried out and the recent ones
  (``executor.py``).

On Windows the folder is limited to SYSTEM and Administrators, with inheritance, so files written later (atomic
writes create a temporary file in the folder) get the same rights. The rest of the agent home stays writable by
users, because the desktop app, running as the signed-in user, writes there; but no user can delete or rename
the ``commands`` folder, so it cannot be swapped for one they control (see ``lock_argv``).

Files from before this folder existed are moved into it once the folder is locked.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

COMMANDS_DIR = "commands"
TRUSTED_FILES = ("command_keys.json", "command_checkpoint.json", "command_journal.json")

# Well-known SIDs, so the grants work whatever the language of Windows.
SYSTEM_SID = "*S-1-5-18"
ADMINISTRATORS_SID = "*S-1-5-32-544"
USERS_SID = "*S-1-5-32-545"

Runner = Callable[..., Any]


def commands_dir(agent_home: str | os.PathLike) -> Path:
    return Path(agent_home) / COMMANDS_DIR


def lock_argv(agent_home: Path) -> list[list[str]]:
    """``icacls`` calls, in order, that must all succeed.

    1. The agent home: owned by Administrators; SYSTEM and Administrators full control, Users modify, nothing
       inherited from above. Users can still write the desktop app's files, but Modify has no "delete
       subfolders and files", so no user can rename or replace the ``commands`` folder, and a user who created
       the home no longer owns it.
    2. ``commands``: owned by Administrators (with everything inside); only SYSTEM and Administrators, inherited
       by files written later.
    """
    folder = commands_dir(agent_home)
    return [
        ["icacls", str(agent_home), "/setowner", ADMINISTRATORS_SID, "/C", "/Q"],
        [
            "icacls",
            str(agent_home),
            "/inheritance:r",
            "/grant:r",
            f"{SYSTEM_SID}:(OI)(CI)F",
            "/grant:r",
            f"{ADMINISTRATORS_SID}:(OI)(CI)F",
            "/grant:r",
            f"{USERS_SID}:(OI)(CI)M",
            "/C",
            "/Q",
        ],
        ["icacls", str(folder), "/setowner", ADMINISTRATORS_SID, "/T", "/C", "/Q"],
        [
            "icacls",
            str(folder),
            "/inheritance:r",
            "/grant:r",
            f"{SYSTEM_SID}:(OI)(CI)F",
            "/grant:r",
            f"{ADMINISTRATORS_SID}:(OI)(CI)F",
            "/Q",
        ],
    ]


def reset_children_argv(folder: Path) -> list[str]:
    """Files already in ``folder`` drop their own entries and inherit the folder's. Fails harmlessly when empty."""
    return ["icacls", str(folder / "*"), "/reset", "/T", "/C", "/Q"]


def prepare_commands_dir(
    agent_home: str | os.PathLike,
    *,
    windows: Optional[bool] = None,
    run: Runner = subprocess.run,
    logger: Any = None,
) -> bool:
    """Create ``<agent_home>/commands``, lock it on Windows, then move older trusted files into it.

    Returns False when the folder could not be locked on Windows (the caller then refuses commands); legacy files
    are not moved in that case. Safe to call at every start.
    """
    windows = os.name == "nt" if windows is None else windows
    folder = commands_dir(agent_home)
    folder.mkdir(parents=True, exist_ok=True)
    if windows and not _lock(Path(agent_home), run=run, logger=logger):
        return False
    for name in TRUSTED_FILES:
        legacy, target = Path(agent_home) / name, folder / name
        if legacy.is_file() and not target.exists():
            try:
                os.replace(legacy, target)
            except OSError as error:
                _log(logger, "warning", "[Commands] Could not move %s into %s: %s", legacy, folder, error)
    if windows:
        # Moved files keep the rights they had; make them inherit the folder's.
        _run_quietly(reset_children_argv(folder), run=run)
    return True


def _lock(agent_home: Path, *, run: Runner, logger: Any) -> bool:
    for argv in lock_argv(agent_home):
        result = _run_quietly(argv, run=run)
        code = None if result is None else getattr(result, "returncode", None)
        if code != 0:
            _log(
                logger,
                "error",
                "[Commands] Could not lock %s (%s exited %s); commands are refused.",
                agent_home,
                " ".join(argv[2:4]),
                code,
            )
            return False
    return True


def _run_quietly(argv: Sequence[str], *, run: Runner) -> Any:
    try:
        return run(list(argv), capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _log(logger: Any, level: str, message: str, *args: Any) -> None:
    if logger is not None:
        getattr(logger, level)(message, *args)
