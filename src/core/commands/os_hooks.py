"""Operating-system hooks for commands (Windows only, design D6).

Kept behind plain callables so the executor stays testable on any OS. Only ``run_command_line`` runs a command
line from the backend: the signed ``run_command`` action (owner decision D13), as the agent service account. Session actions (log off, lock, message) go through the Windows Terminal Services
API (``wtsapi32``), because the agent runs as a service in session 0 and cannot act in the user's session
directly.
"""

from __future__ import annotations

import ctypes
import json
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

from ..winsys import system_directory, system_tool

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
        system_tool("shutdown.exe"),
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
        system_tool("shutdown.exe"),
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


def _json_chars(value: Any) -> int:
    """Size of ``value`` as the backend's database counts it: JSON with a space after each ``,`` and ``:``."""
    return len(json.dumps(value, ensure_ascii=False))


def read_log_tail(path: Path, lines: int, max_chars: int = 200_000) -> dict[str, Any]:
    """The last ``lines`` lines of a text file, at most ``max_chars`` characters as JSON (quotes and backslashes
    count double there). Reads from the end only. NUL characters (a log cut by a power loss) are dropped."""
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
    text = data.decode("utf-8", errors="replace").replace("\x00", "")
    all_lines = text.splitlines()
    if position > 0 and all_lines:
        all_lines = all_lines[1:]  # the first one is probably cut
    tail = all_lines[-lines:]
    truncated = position > 0 or len(all_lines) > lines
    size, keep = 0, len(tail)
    while keep > 0:
        size += _json_chars(tail[keep - 1]) + 2  # ", "
        if size > max_chars:
            truncated = True
            break
        keep -= 1
    tail = tail[keep:]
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
    kept = rows[:max_count]
    while kept and _json_chars(kept) > MAX_OUTPUT_JSON_CHARS:
        kept = kept[: len(kept) * 3 // 4]
    return {"processes": kept, "is_truncated": len(rows) > len(kept)}


# --------------------------------------------------------------------------- run_command (owner decision D13)

MAX_STREAM_BYTES = 256 * 1024  # read at most this much of each stream; the rest is drained and dropped
MAX_OUTPUT_JSON_CHARS = 200_000  # the backend stores at most 262 144 characters of result JSON
KILL_WAIT_SECONDS = 5.0
_CREATE_NO_WINDOW = 0x08000000


def command_argv(shell: str, command_line: str) -> tuple[str | list[str], str]:
    """The Windows process to start for ``command_line`` and the encoding of its output.

    cmd: ``cmd.exe /d /s /c "<line>"``. With ``/s`` cmd strips exactly the outer quotes and runs the rest as
    typed, so the line needs no escaping (a list would be quoted for C programs, which cmd does not follow).
    PowerShell: ``-EncodedCommand`` (UTF-16LE, base64) carries the script with no quoting at all, and the script
    first switches the console to UTF-8 so its output decodes reliably.
    """
    system = system_directory()
    if shell == "cmd":
        return f'"{os.path.join(system, "cmd.exe")}" /d /s /c "{command_line}"', "oem"
    if shell == "powershell":
        import base64

        script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n$ProgressPreference = 'SilentlyContinue'\n"
        encoded = base64.b64encode((script + command_line).encode("utf-16-le")).decode("ascii")
        executable = os.path.join(system, "WindowsPowerShell", "v1.0", "powershell.exe")
        return [
            executable,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded,
        ], "utf-8"
    raise ValueError(f"unknown shell {shell!r}")


def run_process(
    argv: str | list[str],
    timeout_seconds: float,
    *,
    encoding: str = "utf-8",
    max_stream_bytes: int = MAX_STREAM_BYTES,
    max_json_chars: int = MAX_OUTPUT_JSON_CHARS,
) -> dict[str, Any]:
    """Run one process with no input, wait at most ``timeout_seconds``, and return its bounded output.

    On timeout the process and everything it started are killed. Never raises for the command's own failure;
    an exception means the process could not be started.
    """
    flags = _CREATE_NO_WINDOW if sys.platform == "win32" else 0
    started = time.monotonic()
    process = subprocess.Popen(  # noqa: S603 - the command line is the signed, operator-approved command (D13)
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=flags,
        shell=False,
        bufsize=0,  # a read returns what is there, so output before a timeout is never held back
        start_new_session=sys.platform != "win32",  # POSIX: its own process group, so the tree can be killed
    )
    collecting = threading.Lock()
    finished = False
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = {"stdout": False, "stderr": False}

    def drain(name: str, stream: Any) -> None:
        buffer = buffers[name]
        try:
            for chunk in iter(lambda: stream.read(65536), b""):
                with collecting:
                    if finished:
                        continue  # the result is already on its way; keep the pipe from filling up
                    room = max_stream_bytes - len(buffer)
                    if room > 0:
                        buffer.extend(chunk[:room])
                    if len(chunk) > room:
                        truncated[name] = True
        except (OSError, ValueError):
            pass
        finally:
            # Only the reader closes its pipe: closing it from outside waits for the read to end.
            try:
                stream.close()
            except OSError:
                pass

    readers = [
        threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()
    timed_out = False
    try:
        exit_code: Optional[int] = process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(process.pid)
        try:
            process.wait(timeout=KILL_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        exit_code = None
    # A program the command left running in the background can hold the pipes open for as long as it lives. It is
    # left alone: take the output so far and let the readers end with it.
    deadline = time.monotonic() + KILL_WAIT_SECONDS
    for reader in readers:
        reader.join(timeout=max(0.0, deadline - time.monotonic()))
    with collecting:
        finished = True
    result: dict[str, Any] = {
        "exit_code": exit_code,
        "stdout": _decode(bytes(buffers["stdout"]), encoding),
        "stderr": _decode(bytes(buffers["stderr"]), encoding),
        "duration_ms": int((time.monotonic() - started) * 1000),
        "is_truncated": truncated["stdout"] or truncated["stderr"],
        "is_timed_out": timed_out,
    }
    return _fit_output(result, max_json_chars)


def run_command_line(shell: str, command_line: str, timeout_seconds: int) -> dict[str, Any]:
    argv, encoding = command_argv(shell, command_line)
    return run_process(argv, timeout_seconds, encoding=encoding)


def _decode(data: bytes, encoding: str) -> str:
    """Text without NUL characters: the backend's database cannot store them, and UTF-16 output read as ``oem``
    (``wsl --list``) becomes readable without them."""
    try:
        text = data.decode(encoding, errors="replace")
    except LookupError:  # "oem" exists only on Windows
        text = data.decode("utf-8", errors="replace")
    return text.replace("\x00", "")


def _fit_output(result: dict[str, Any], max_json_chars: int) -> dict[str, Any]:
    """Shorten the longer stream (keeping its start) until the JSON fits what the backend stores."""
    while _json_chars(result) > max_json_chars:
        name = "stdout" if len(result["stdout"]) >= len(result["stderr"]) else "stderr"
        text = result[name]
        if not text:
            break
        result[name] = text[: len(text) // 2]
        result["is_truncated"] = True
    return result


def _kill_tree(pid: int) -> None:
    """Kill a process and all its descendants (children first)."""
    try:
        import psutil  # type: ignore[import-not-found]

        parent = psutil.Process(pid)
        family = parent.children(recursive=True) + [parent]
    except Exception:
        family = []
    if not family:
        if sys.platform == "win32":
            subprocess.run(  # noqa: S603, S607 - fixed command
                [system_tool("taskkill.exe"), "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                timeout=10,
                check=False,
            )
        else:
            try:
                os.killpg(pid, 9)  # the process group started with it (start_new_session)
            except OSError:
                pass
        return
    for process in reversed(family):
        try:
            process.kill()
        except Exception:
            pass
