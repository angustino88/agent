"""Cross-platform single-instance process guard.

- **Windows**: named Win32 mutex (per-user SID or ``Global\\`` all-user scope).
- **Linux / macOS**: advisory exclusive ``fcntl.flock`` lockfile in the user runtime directory
  (per-user) or ``/tmp`` (all-user), automatically released by the kernel if the process crashes.
"""

from __future__ import annotations

import getpass
import os
import sys
import tempfile
from enum import Enum
from pathlib import Path

if os.name == "nt":
    import win32api  # type: ignore[import-not-found]
    import win32event  # type: ignore[import-not-found]
    import win32security  # type: ignore[import-not-found]
    import winerror  # type: ignore[import-not-found]
else:
    import fcntl


class InstanceScope(str, Enum):
    PER_USER = "per-user"
    ALL_USER = "all-user"


class SingleInstance:
    """Single-instance process guard. Keep this object alive for the lifetime of the process."""

    def __init__(self, app_name: str, scope: InstanceScope = InstanceScope.PER_USER):
        self._app_name = app_name
        self._scope = scope
        self._mutex = None
        self._lock_fd: int | None = None

    def _mutex_name(self) -> str:
        app = self._app_name
        if self._scope == InstanceScope.ALL_USER:
            # Global\ => across sessions/users (may be restricted by policy in some environments)
            return f"Global\\{app}_SingleInstance"
        try:
            user = getpass.getuser()
            sid = win32security.LookupAccountName(None, user)[0]
            user_identity = win32security.ConvertSidToStringSid(sid)
        except Exception:
            user_identity = getpass.getuser()
        return f"{app}_SingleInstance_{user_identity}"

    def _posix_lock_path(self) -> Path:
        safe_app = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in self._app_name)
        if self._scope == InstanceScope.ALL_USER:
            base = Path(tempfile.gettempdir())
            return base / f"{safe_app}_single_instance.lock"
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
        base = Path(runtime_dir) if runtime_dir and os.path.isdir(runtime_dir) else Path(tempfile.gettempdir())
        uid = getattr(os, "getuid", lambda: getpass.getuser())()
        return base / f"{safe_app}_single_instance_{uid}.lock"

    def try_acquire(self) -> bool:
        """Attempt to acquire the single-instance guard without exiting. Returns True on success."""
        if os.name == "nt":
            self._mutex = win32event.CreateMutex(None, False, self._mutex_name())
            return win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS

        lock_path = self._posix_lock_path()
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        except OSError:
            pass
        self._lock_fd = fd
        return True

    def release(self) -> None:
        """Release the acquired guard (called automatically on process exit)."""
        if self._lock_fd is not None:
            fd = self._lock_fd
            self._lock_fd = None
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    def acquire_or_exit(self, enable: bool = True, exit_code: int = 0, on_already_exists=None) -> bool:
        if not enable:
            return True
        if not self.try_acquire():
            if callable(on_already_exists):
                on_already_exists()
            sys.exit(exit_code)
        return True