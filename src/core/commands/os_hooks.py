"""Operating-system hooks for commands (Windows only, design D6).

Kept behind plain callables so the executor stays testable on any OS. None of them runs a shell or takes a
command line from the backend. Session actions (log off, lock, message) go through the Windows Terminal Services
API (``wtsapi32``), because the agent runs as a service in session 0 and cannot act in the user's session
directly.
"""

from __future__ import annotations

import ctypes
import logging
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

MAX_NOTIFY_CHARS = 200  # shutdown.exe /c allows 512; the backend allows 200
DEFAULT_NOTIFY = "Lab Mango: IT restarts this computer in {delay} seconds. Save your work."
DEFAULT_NOTIFY_BY_ACTION = {
    "restart": DEFAULT_NOTIFY,
    "shutdown": "Lab Mango: IT shuts this computer down in {delay} seconds. Save your work.",
    "logoff": "Lab Mango: IT signs you out of this computer in {delay} seconds. Save your work.",
}
# Exit code that makes the Windows service manager restart the agent (service recovery, service.py).
RESTART_EXIT_CODE = 75
MAX_PROCESSES = 500
_PROCESS_STARTED = datetime.now(timezone.utc)

# wtsapi32 constants
_WTS_CURRENT_SERVER = 0
_NO_SESSION = 0xFFFFFFFF
_WTS_USER_NAME = 5
_WTS_CONNECT_STATE = 8
_WTS_DISCONNECTED = 4
_MB_WARNING = 0x00000030 | 0x00010000 | 0x00040000  # MB_ICONWARNING | MB_SETFOREGROUND | MB_TOPMOST


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    code: str = ""
    detail: str = ""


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


def notify_text(message: str, delay_seconds: int, action: str = "restart") -> str:
    text = _CONTROL.sub(" ", message or "").strip()[:MAX_NOTIFY_CHARS]
    return text or DEFAULT_NOTIFY_BY_ACTION.get(action, DEFAULT_NOTIFY).format(delay=delay_seconds)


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


def shutdown_windows(delay_seconds: int, message: str) -> tuple[bool, str]:
    """Schedule a power-off with the Windows warning dialog. ``(started, detail)``; never runs a shell."""
    command = [
        "shutdown.exe",
        "/s",
        "/t",
        str(int(delay_seconds)),
        "/c",
        notify_text(message, delay_seconds, "shutdown"),
        "/d",
        "p:4:1",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"shutdown.exe failed to start: {type(error).__name__}"
    if result.returncode != 0:
        return False, f"shutdown.exe exit {result.returncode}: {(result.stderr or result.stdout).strip()[:200]}"
    return True, ""


# --------------------------------------------------------------------------- console session (wtsapi32)


def _wts() -> Any:
    return ctypes.windll.wtsapi32  # type: ignore[attr-defined]


def console_session_id() -> Optional[int]:
    """The session shown on the physical console, or None when there is none."""
    session = ctypes.windll.kernel32.WTSGetActiveConsoleSessionId()  # type: ignore[attr-defined]
    return None if session == _NO_SESSION else int(session)


def _query(session: int, info_class: int) -> Optional[ctypes.c_void_p]:
    buffer = ctypes.c_void_p()
    size = ctypes.c_ulong()
    ok = _wts().WTSQuerySessionInformationW(
        _WTS_CURRENT_SERVER, session, info_class, ctypes.byref(buffer), ctypes.byref(size)
    )
    return buffer if ok else None


def session_user(session: int) -> str:
    buffer = _query(session, _WTS_USER_NAME)
    if buffer is None:
        return ""
    try:
        return ctypes.wstring_at(buffer.value or 0) if buffer.value else ""
    finally:
        _wts().WTSFreeMemory(buffer)


def session_is_disconnected(session: int) -> bool:
    buffer = _query(session, _WTS_CONNECT_STATE)
    if buffer is None or not buffer.value:
        return False
    try:
        return ctypes.c_int.from_address(buffer.value).value == _WTS_DISCONNECTED
    finally:
        _wts().WTSFreeMemory(buffer)


def warn_console_user(text: str, timeout_seconds: int) -> ActionResult:
    """Show a message box in the console session without waiting for an answer."""
    if sys.platform != "win32":
        return ActionResult(False, "unsupported_platform")
    session = console_session_id()
    if session is None or not session_user(session):
        return ActionResult(True, "nobody_signed_in")
    title = "Lab Mango"
    response = ctypes.c_ulong()
    ok = _wts().WTSSendMessageW(
        _WTS_CURRENT_SERVER,
        session,
        ctypes.c_wchar_p(title),
        len(title) * 2,
        ctypes.c_wchar_p(text),
        len(text) * 2,
        _MB_WARNING,
        int(timeout_seconds),
        ctypes.byref(response),
        False,
    )
    return ActionResult(bool(ok), "" if ok else "message_failed", "" if ok else _last_error())


def logoff_console() -> ActionResult:
    """Log off the console session and confirm that nobody is signed in on it afterwards."""
    if sys.platform != "win32":
        return ActionResult(False, "unsupported_platform")
    session = console_session_id()
    if session is None or not session_user(session):
        return ActionResult(True, "nobody_signed_in")
    if not _wts().WTSLogoffSession(_WTS_CURRENT_SERVER, session, True):
        return ActionResult(False, "logoff_failed", _last_error())
    after = console_session_id()
    if after is not None and session_user(after):
        return ActionResult(False, "user_still_signed_in")
    return ActionResult(True)


def lock_console() -> ActionResult:
    """Disconnect the console session: Windows shows the lock screen and the user's programs keep running."""
    if sys.platform != "win32":
        return ActionResult(False, "unsupported_platform")
    session = console_session_id()
    if session is None or not session_user(session):
        return ActionResult(True, "nobody_signed_in")
    if not _wts().WTSDisconnectSession(_WTS_CURRENT_SERVER, session, True):
        return ActionResult(False, "lock_failed", _last_error())
    if not session_is_disconnected(session):
        return ActionResult(False, "session_still_active")
    return ActionResult(True)


def _last_error() -> str:
    try:
        return f"Windows error {ctypes.GetLastError()}"  # type: ignore[attr-defined]
    except AttributeError:
        return ""


# --------------------------------------------------------------------------- the agent's own process


def process_started_at() -> datetime:
    """When this agent process started (UTC)."""
    try:
        import psutil  # type: ignore[import-not-found]

        return datetime.fromtimestamp(psutil.Process().create_time(), tz=timezone.utc)
    except Exception:
        return _PROCESS_STARTED


def exit_for_service_restart(delay_seconds: float = 2.0) -> ActionResult:
    """Exit shortly, without telling the service manager we stopped, so its recovery action starts us again.

    Only meaningful under the Windows service host, whose install sets ``sc failure ... restart/5000``.
    """

    def _exit() -> None:
        logging.shutdown()
        os._exit(RESTART_EXIT_CODE)

    timer = threading.Timer(delay_seconds, _exit)
    timer.daemon = True
    timer.start()
    return ActionResult(True)


# --------------------------------------------------------------------------- read actions


def read_log_tail(path: Path, lines: int, max_chars: int = 200_000) -> dict[str, Any]:
    """The last ``lines`` lines of a text file, at most ``max_chars`` characters. Reads from the end only."""
    chunk = 64 * 1024
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        end = handle.tell()
        data = b""
        position = end
        while position > 0 and data.count(b"\n") <= lines and len(data) < max_chars * 4:
            step = min(chunk, position)
            position -= step
            handle.seek(position)
            data = handle.read(step) + data
    text = data.decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    if position > 0 and all_lines:
        all_lines = all_lines[1:]  # the first one is probably cut
    tail = all_lines[-lines:]
    truncated = position > 0 or len(all_lines) > lines
    while tail and sum(len(line) + 1 for line in tail) > max_chars:
        tail = tail[1:]
        truncated = True
    return {"lines": tail, "is_truncated": truncated}


def list_processes(max_count: int = MAX_PROCESSES, sample_seconds: float = 0.5) -> dict[str, Any]:
    """Running processes like Task Manager's list: no command lines (they can hold secrets). Needs psutil."""
    import psutil  # type: ignore[import-not-found]

    processes = list(psutil.process_iter(["pid", "name", "username", "create_time", "memory_info"]))
    for process in processes:
        try:
            process.cpu_percent(None)
        except Exception:
            pass
    time.sleep(sample_seconds)
    cpus = psutil.cpu_count() or 1
    rows = []
    for process in processes:
        info = process.info
        try:
            cpu = process.cpu_percent(None) / cpus
        except Exception:
            cpu = 0.0
        memory = info.get("memory_info")
        created = info.get("create_time")
        rows.append(
            {
                "pid": int(info.get("pid") or 0),
                "name": str(info.get("name") or "")[:128],
                "user": str(info.get("username") or "")[:128],
                "cpu_percent": round(cpu, 1),
                "memory_mb": round((memory.rss if memory else 0) / 1048576, 1),
                "started_at": (
                    datetime.fromtimestamp(created, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if created else None
                ),
            }
        )
    rows.sort(key=lambda row: (-row["cpu_percent"], -row["memory_mb"], row["pid"]))
    return {"processes": rows[:max_count], "is_truncated": len(rows) > max_count}
