"""Cross-platform single-instance lockfile for the Lab Mango agent runner.

Uses an OS exclusive lock (``fcntl.flock`` on POSIX, ``msvcrt.locking`` on Windows) on a 1-byte
lock file (``runner.lock``) so a crashed process automatically releases the lock at the kernel
level. Non-secret owner metadata (PID, mode, version, start time) is written atomically to a
readable sidecar (``runner.lock.json``) so ``status`` and ``doctor`` can inspect the active runner
on Windows without hitting mandatory byte-range read violations.
"""

from __future__ import annotations

import json
import os
import socket
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..agent_api.identity import atomic_write


class AlreadyRunningError(RuntimeError):
    """Another agent runner process already holds the lock for this agent home."""

    def __init__(self, message: str, *, owner: Optional["LockMetadata"] = None):
        super().__init__(message)
        self.owner = owner


@dataclass(frozen=True)
class LockMetadata:
    pid: int
    mode: str
    version: str
    hostname: str
    started_at: str

    @classmethod
    def from_json(cls, raw: str) -> Optional["LockMetadata"]:
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                return None
            return cls(
                pid=int(data.get("pid", 0)),
                mode=str(data.get("mode", "")),
                version=str(data.get("version", "")),
                hostname=str(data.get("hostname", "")),
                started_at=str(data.get("started_at", "")),
            )
        except (ValueError, TypeError):
            return None


def _meta_path(lock_path: Path) -> Path:
    return lock_path.with_name(f"{lock_path.name}.json")


def is_pid_alive(pid: int) -> bool:
    """Return True if a process with *pid* appears to exist on this machine."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                STILL_ACTIVE = 259
                if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return exit_code.value == STILL_ACTIVE
                return True
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _lock_file_nonblocking(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(fd: int) -> None:
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


def _read_metadata(lock_path: Path) -> Optional[LockMetadata]:
    meta_file = _meta_path(lock_path)
    try:
        return LockMetadata.from_json(meta_file.read_text(encoding="utf-8"))
    except OSError:
        return None


def inspect_lock(path: str | os.PathLike[str]) -> tuple[bool, Optional[LockMetadata]]:
    """Inspect a lockfile without taking ownership.

    Returns ``(is_locked, metadata)`` where ``is_locked`` is True when a live process holds the
    OS lock on *path*.
    """
    lock_path = Path(path)
    meta = _read_metadata(lock_path)
    if not lock_path.exists():
        return False, meta

    try:
        fd = os.open(str(lock_path), os.O_RDWR)
    except PermissionError:
        return (meta is not None and is_pid_alive(meta.pid)), meta
    except OSError:
        return False, meta

    try:
        try:
            _lock_file_nonblocking(fd)
        except OSError:
            return True, meta
        try:
            _unlock_file(fd)
        except OSError:
            pass
        return False, meta
    finally:
        os.close(fd)


class ProcessLock:
    """Exclusive single-instance lockfile context manager."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        mode: str = "daemon",
        version: str = "0.0.0",
    ):
        self._path = Path(path)
        self._mode = mode
        self._version = version
        self._fd: Optional[int] = None
        self._metadata: Optional[LockMetadata] = None

    @property
    def path(self) -> Path:
        return self._path

    @property
    def metadata(self) -> Optional[LockMetadata]:
        return self._metadata

    def acquire(self) -> LockMetadata:
        if self._fd is not None and self._metadata is not None:
            return self._metadata
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self._path), os.O_CREAT | os.O_RDWR, 0o644)
        try:
            # Ensure at least 1 byte exists for Windows byte-range locking.
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"1")
                os.fsync(fd)
            _lock_file_nonblocking(fd)
        except OSError as error:
            os.close(fd)
            existing = _read_metadata(self._path)
            owner_desc = f" (pid={existing.pid}, mode={existing.mode})" if existing else ""
            raise AlreadyRunningError(
                f"Another Lab Mango agent runner is already active{owner_desc} at {self._path}.",
                owner=existing,
            ) from error

        meta = LockMetadata(
            pid=os.getpid(),
            mode=self._mode,
            version=self._version,
            hostname=socket.gethostname(),
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        try:
            atomic_write(_meta_path(self._path), json.dumps(asdict(meta), indent=2, sort_keys=True))
        except Exception:
            try:
                _unlock_file(fd)
            except OSError:
                pass
            os.close(fd)
            raise
        self._fd = fd
        self._metadata = meta
        return meta

    def release(self) -> None:
        fd = self._fd
        self._fd = None
        if fd is None:
            return
        try:
            _meta_path(self._path).unlink()
        except OSError:
            pass
        try:
            _unlock_file(fd)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    def __enter__(self) -> LockMetadata:
        return self.acquire()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
