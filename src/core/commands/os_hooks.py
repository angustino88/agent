"""Operating-system hooks for commands: the boot time and the restart itself.

Kept behind two callables so the executor stays testable on any OS. Only Windows restarts (design D6).
"""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Optional

MAX_NOTIFY_CHARS = 200  # shutdown.exe /c allows 512; the backend allows 200
DEFAULT_NOTIFY = "Lab Mango: IT restarts this computer in {delay} seconds. Save your work."
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def supports_commands() -> bool:
    return sys.platform == "win32"


def boot_time() -> Optional[datetime]:
    """When this computer last booted (UTC, whole seconds), or None when unknown."""
    try:
        import psutil  # type: ignore[import-not-found]

        return datetime.fromtimestamp(int(psutil.boot_time()), tz=timezone.utc)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            uptime_ms = ctypes.windll.kernel32.GetTickCount64  # type: ignore[attr-defined]
            uptime_ms.restype = ctypes.c_ulonglong
            return datetime.fromtimestamp(int(time.time() - uptime_ms() / 1000.0), tz=timezone.utc)
        except Exception:
            return None
    return None


def notify_text(message: str, delay_seconds: int) -> str:
    text = _CONTROL.sub(" ", message or "").strip()[:MAX_NOTIFY_CHARS]
    return text or DEFAULT_NOTIFY.format(delay=delay_seconds)


def restart_windows(delay_seconds: int, message: str) -> tuple[bool, str]:
    """Schedule a restart with the Windows warning dialog. ``(started, detail)``; never runs a shell."""
    command = [
        "shutdown.exe",
        "/r",
        "/t",
        str(int(delay_seconds)),
        "/c",
        notify_text(message, delay_seconds),
        "/d",
        "p:4:1",  # planned, application: maintenance
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"shutdown.exe failed to start: {type(error).__name__}"
    if result.returncode != 0:
        return False, f"shutdown.exe exit {result.returncode}: {(result.stderr or result.stdout).strip()[:200]}"
    return True, ""
