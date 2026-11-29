"""SQLite database access utilities."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable


class SQLiteDatabase:
    """Thread-safe base class for SQLite database access with auto-commit support."""

    def __init__(self, db_path: str, autocommit: bool = True):
        self._db_path = Path(db_path)
        self._autocommit = autocommit
        self._lock = threading.RLock()
        self._con: sqlite3.Connection | None = None
        self._cur: sqlite3.Cursor | None = None

    @property
    def connected(self) -> bool:
        """Return ``True`` if the connection is open."""
        with self._lock:
            return self._con is not None

    def connect(self) -> None:
        with self._lock:
            self._con = sqlite3.connect(self._db_path, timeout=5.0, check_same_thread=False)
            self._con.row_factory = sqlite3.Row
            self._con.execute("PRAGMA journal_mode=WAL")
            self._con.execute("PRAGMA busy_timeout=5000")
            self._cur = self._con.cursor()

    def reconnect(self) -> None:
        with self._lock:
            self.close()
            self.connect()

    def close(self) -> None:
        with self._lock:
            if self._con:
                try:
                    if self._autocommit:
                        self._con.commit()
                except sqlite3.Error:
                    pass
                try:
                    self._con.close()
                except sqlite3.Error:
                    pass
            self._con, self._cur = None, None

    def __enter__(self) -> SQLiteDatabase:
        return self

    def __exit__(self, exc_type: type | None, exc_val: BaseException | None, exc_tb: Any) -> None:
        with self._lock:
            if exc_type:
                if self._con:
                    self._con.rollback()
            elif self._autocommit and self._con:
                self._con.commit()
            self.close()

    def commit(self) -> None:
        with self._lock:
            if self._con:
                self._con.commit()

    def execute(self, query: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            if self._cur is None:
                self.connect()
            try:
                self._cur.execute(query, tuple(params))
            except sqlite3.ProgrammingError:
                self.reconnect()
                self._cur.execute(query, tuple(params))
            return self._cur

    def executemany(self, query: str, params: Iterable[Iterable[Any]]) -> sqlite3.Cursor:
        with self._lock:
            if self._cur is None:
                self.connect()
            rows = list(params)
            try:
                self._cur.executemany(query, rows)
            except sqlite3.ProgrammingError:
                self.reconnect()
                self._cur.executemany(query, rows)
            return self._cur

    def fetch_one(self, query: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            cur = self.execute(query, params)
            return cur.fetchone()

    def fetch_all(self, query: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self.execute(query, params)
            return cur.fetchall()

    def table_exists(self, table: str) -> bool:
        row = self.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        )
        return row is not None

    def create_table(self, table: str, cols: str) -> None:
        with self._lock:
            self.execute(f"CREATE TABLE IF NOT EXISTS {table} ({cols})")
            if self._autocommit and self._con:
                self._con.commit()

    def insert(self, table: str, rows: list[tuple[Any, ...]]) -> None:
        if not rows:
            return
        with self._lock:
            placeholders = ",".join("?" * len(rows[0]))
            self.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
            if self._autocommit and self._con:
                self._con.commit()