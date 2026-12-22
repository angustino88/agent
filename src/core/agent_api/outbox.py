"""Bounded on-disk outbox for session logs.

A session log is persisted before transmission and removed only after the backend acknowledged it
(``201`` created or ``200`` same event already stored). Retries reuse the same ``event_key``, which the
backend uses for idempotency. Terminal rejections (``409``/``422``) are dropped and counted, not retried
forever. The outbox never stores grants, keys or booking-code secrets beyond the session record itself.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import errors
from .client import AgentApiClient
from .identity import atomic_write

_MAX_QUARANTINE_FILES = 5


class SessionLogOutbox:
    def __init__(self, path: str | os.PathLike, *, max_entries: int = 500, logger: Any = None):
        self._path = Path(path)
        self._max = max_entries
        self._logger = logger
        self._lock = threading.Lock()
        self._flush_lock = threading.Lock()
        self.dropped = 0

    def _quarantine_corrupt(self) -> None:
        """Move a corrupt outbox file aside for post-mortem inspection (bounded retention)."""
        stamp = int(time.time() * 1000)
        target = self._path.with_name(f"{self._path.name}.corrupt.{stamp}")
        try:
            os.replace(self._path, target)
        except OSError:
            return
        try:
            existing = sorted(
                self._path.parent.glob(f"{self._path.name}.corrupt.*"),
                key=lambda p: p.stat().st_mtime,
            )
            for stale in existing[:-_MAX_QUARANTINE_FILES]:
                try:
                    stale.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    def _read(self) -> list[dict]:
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        except OSError as error:
            self._log("warning", f"[SessionLogOutbox] could not read {self._path}: {error}")
            return []
        try:
            data = json.loads(raw)
        except ValueError as error:
            self._log("warning", f"[SessionLogOutbox] corrupt outbox JSON in {self._path}; quarantining: {error}")
            self._quarantine_corrupt()
            return []
        return [e for e in data if isinstance(e, dict) and e.get("event_key")] if isinstance(data, list) else []

    def _write(self, entries: list[dict]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(self._path, json.dumps(entries))

    def _log(self, level: str, message: str) -> None:
        if self._logger is not None:
            getattr(self._logger, level, self._logger.info)(message)

    def pending(self) -> list[dict]:
        with self._lock:
            return self._read()

    def count(self) -> int:
        return len(self.pending())

    def quarantined_count(self) -> int:
        if not self._path.parent.exists():
            return 0
        try:
            return sum(1 for _ in self._path.parent.glob(f"{self._path.name}.corrupt.*"))
        except OSError:
            return 0

    def add(self, entry: dict) -> None:
        with self._lock:
            entries = [e for e in self._read() if e.get("event_key") != entry.get("event_key")]
            entries.append(entry)
            overflow = len(entries) - self._max
            if overflow > 0:
                self.dropped += overflow
                self._log("warning", f"[SessionLogOutbox] full; dropped {overflow} oldest session log(s)")
                entries = entries[overflow:]
            self._write(entries)

    def _remove(self, event_key: str, *, dropped: bool = False) -> None:
        with self._lock:
            if dropped:
                self.dropped += 1
            self._write([e for e in self._read() if e.get("event_key") != event_key])

    def flush(self, client: AgentApiClient, *, limit: Optional[int] = None) -> int:
        """Send pending logs oldest first; stop at the first transient failure. Returns sent count."""
        with self._flush_lock:
            sent = 0
            for entry in self.pending()[: limit or None]:
                key = str(entry.get("event_key"))
                try:
                    client.record_session_log(entry)
                except (errors.Unauthenticated, errors.NotEnrolled) as error:
                    self._log("info", f"[SessionLogOutbox] deferred ({len(self.pending())} pending): {error}")
                    break
                except errors.AgentApiError as error:
                    if not error.is_retryable and not (
                        isinstance(error, errors.Conflict) and error.code == "request_in_progress"
                    ):
                        self._log("warning", f"[SessionLogOutbox] rejected event_key={key}: {error}")
                        self._remove(key, dropped=True)
                        continue
                    self._log("info", f"[SessionLogOutbox] deferred ({len(self.pending())} pending): {error}")
                    break
                self._remove(key)
                sent += 1
            return sent


class LicenseReportOutbox:
    """Durable on-disk outbox for pending license check reports, keyed by ``check_key``.

    A newer run for the same ``check_key`` replaces any unsent older run. Pending runs survive
    process restarts and reuse the exact ``idempotency_key`` and JSON body on retry.
    """

    def __init__(self, path: str | os.PathLike, *, logger: Any = None):
        self._path = Path(path)
        self._logger = logger
        self._lock = threading.Lock()
        self._flush_lock = threading.Lock()

    def _quarantine_corrupt(self) -> None:
        stamp = int(time.time() * 1000)
        target = self._path.with_name(f"{self._path.name}.corrupt.{stamp}")
        try:
            os.replace(self._path, target)
        except OSError:
            return
        try:
            existing = sorted(
                self._path.parent.glob(f"{self._path.name}.corrupt.*"),
                key=lambda p: p.stat().st_mtime,
            )
            for stale in existing[:-_MAX_QUARANTINE_FILES]:
                try:
                    stale.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    def _read(self) -> dict[str, dict[str, Any]]:
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except OSError as error:
            self._log("warning", f"[LicenseReportOutbox] could not read {self._path}: {error}")
            return {}
        try:
            data = json.loads(raw)
        except ValueError as error:
            self._log("warning", f"[LicenseReportOutbox] corrupt JSON in {self._path}; quarantining: {error}")
            self._quarantine_corrupt()
            return {}
        if not isinstance(data, dict):
            return {}
        cleaned: dict[str, dict[str, Any]] = {}
        for check_key, entry in data.items():
            if (
                isinstance(check_key, str)
                and isinstance(entry, dict)
                and isinstance(entry.get("idempotency_key"), str)
                and isinstance(entry.get("body"), dict)
            ):
                cleaned[check_key] = entry
        return cleaned

    def _write(self, entries: dict[str, dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(self._path, json.dumps(entries))

    def _log(self, level: str, message: str) -> None:
        if self._logger is not None:
            getattr(self._logger, level, self._logger.info)(message)

    def pending(self) -> dict[str, tuple[str, dict]]:
        with self._lock:
            return {k: (v["idempotency_key"], v["body"]) for k, v in self._read().items()}

    def count(self) -> int:
        return len(self.pending())

    def put(self, check_key: str, idempotency_key: str, body: dict) -> None:
        with self._lock:
            entries = self._read()
            entries[check_key] = {"idempotency_key": idempotency_key, "body": body}
            self._write(entries)

    def remove(self, check_key: str, idempotency_key: Optional[str] = None) -> None:
        with self._lock:
            entries = self._read()
            current = entries.get(check_key)
            if current is None:
                return
            if idempotency_key is not None and current.get("idempotency_key") != idempotency_key:
                return
            del entries[check_key]
            self._write(entries)

    def clear(self) -> None:
        with self._lock:
            if self._path.exists():
                self._write({})

    def flush(self, client: AgentApiClient) -> tuple[bool, bool]:
        """Deliver pending license reports. Returns ``(all_ok, outdated_revision_seen)``."""
        with self._flush_lock:
            pending = self.pending()
            if not pending:
                return True, False
            ok = True
            outdated = False
            for check_key, (idempotency_key, body) in pending.items():
                try:
                    ack = client.report_license_check(check_key, body, idempotency_key)
                except (errors.Unauthenticated, errors.NotEnrolled) as error:
                    self._log("info", f"[Licenses] Report for {check_key} deferred: {error}")
                    ok = False
                    continue
                except errors.Conflict as error:
                    if error.code == "request_in_progress":
                        self._log("info", f"[Licenses] Report for {check_key} deferred (in progress): {error}")
                        ok = False
                        continue
                    self._log("warning", f"[Licenses] Report for {check_key} dropped: {error}")
                    self.remove(check_key, idempotency_key)
                    continue
                except errors.AgentApiError as error:
                    if not error.is_retryable:
                        level = "debug" if error.code == errors.REPORTED_BY_SERVICE else "warning"
                        self._log(level, f"[Licenses] Report for {check_key} dropped: {error}")
                        self.remove(check_key, idempotency_key)
                        continue
                    self._log("info", f"[Licenses] Report for {check_key} deferred: {error}")
                    ok = False
                    continue
                result_info = ack.get("result") if isinstance(ack, dict) else None
                outcome = result_info.get("value") if isinstance(result_info, dict) else result_info
                if outcome == "outdated_revision":
                    self._log("info", f"[Licenses] Check {check_key} revision outdated; will refresh definitions")
                    outdated = True
                self.remove(check_key, idempotency_key)
            return ok, outdated
