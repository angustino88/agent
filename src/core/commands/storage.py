"""Where the agent keeps what it trusts for commands: ``<agent home>/commands``.

* ``command_keys.json``: pinned verify keys (``keys.py``);
* ``command_checkpoint.json`` and ``command_journal.json``: the command being carried out and the recent ones
  (``executor.py``).

Commands run only under the Windows service, whose home no user can write (``winsys.service_home``). Nothing is
ever taken over from another folder: a key somebody else could have written is not trusted.
"""

from __future__ import annotations

import os
from pathlib import Path

COMMANDS_DIR = "commands"


def commands_dir(agent_home: str | os.PathLike) -> Path:
    return Path(agent_home) / COMMANDS_DIR
