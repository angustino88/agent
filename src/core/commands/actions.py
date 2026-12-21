"""The operating-system side of each typed action, bundled so the executor can be tested with fakes.

The backend chooses an action by name and sends checked parameters (lab-mango ``ACTION_RULES``). Every action is
fixed code in the agent except ``run_command``, which runs the signed command line it carries (owner decision D13).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from . import os_hooks
from .os_hooks import ActionResult

PowerAction = Callable[[int, str], tuple[bool, str]]


@dataclass(frozen=True)
class OsActions:
    restart: Optional[PowerAction] = None
    shutdown: Optional[PowerAction] = None
    warn_user: Optional[Callable[[str, int], ActionResult]] = None
    logoff: Optional[Callable[[], ActionResult]] = None
    lock: Optional[Callable[[], ActionResult]] = None
    restart_agent: Optional[Callable[[], ActionResult]] = None  # None unless the service manager restarts us
    process_started_at: Callable[[], datetime] = os_hooks.process_started_at
    collect_logs: Optional[Callable[[int], dict[str, Any]]] = None
    list_processes: Optional[Callable[[], dict[str, Any]]] = None
    run_command: Optional[Callable[[str, str, int], dict[str, Any]]] = None  # (shell, command_line, timeout)


def default_os_actions(
    *,
    restarter: Optional[PowerAction] = os_hooks.restart_windows,
    log_file: Optional[Path] = None,
    is_service: bool = False,
) -> OsActions:
    """The real actions on Windows. Off Windows only the read actions exist (commands are off there by default)."""
    windows = sys.platform == "win32"

    def collect_logs(lines: int) -> dict[str, Any]:
        if log_file is None:
            raise FileNotFoundError("agent log file is not configured")
        return os_hooks.read_log_tail(Path(log_file), lines)

    return OsActions(
        restart=restarter,
        shutdown=os_hooks.shutdown_windows if windows else None,
        warn_user=os_hooks.warn_console_user if windows else None,
        logoff=os_hooks.logoff_console if windows else None,
        lock=os_hooks.lock_console if windows else None,
        restart_agent=os_hooks.exit_for_service_restart if windows and is_service else None,
        collect_logs=collect_logs if log_file is not None else None,
        list_processes=os_hooks.list_processes,
        run_command=os_hooks.run_command_line if windows else None,
    )


__all__ = ["ActionResult", "OsActions", "default_os_actions"]
