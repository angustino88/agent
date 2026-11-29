"""Counts down a remote session and follows its booking on the backend."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Optional

from PySide6.QtCore import QObject, Signal

from src.app.model.types.remote_session import RemoteSession


class SessionTimer(QObject):
    """Call :meth:`run` once per second while a session is open.

    * ``minutes_left_changed(int)``: remaining minutes, rounded up (at most once per minute).
    * ``ends_at_changed(datetime)``: the booking end moved (extended in the web app or here).
    * ``expired()``: the end was reached, or the booking was completed/cancelled on the backend.
    """

    expired = Signal()
    minutes_left_changed = Signal(int)
    ends_at_changed = Signal(datetime)
    exception = Signal(Exception)

    BOOKING_RECHECK_INTERVAL_S = 5 * 60
    TEMPORARY_SESSION = timedelta(minutes=10)

    def __init__(self, backend_model):
        super().__init__()
        self._backend_model = backend_model
        self._lock = threading.Lock()
        self._running = False
        self._booking_code: Optional[str] = None
        self._ends_at: Optional[datetime] = None
        self._last_minutes_left: Optional[int] = None
        self._ticks_since_recheck = 0

    @property
    def ends_at(self) -> Optional[datetime]:
        with self._lock:
            return self._ends_at

    def start(self, session: RemoteSession, temporary_duration: Optional[timedelta] = None) -> None:
        """A booked session ends with its booking; any other session after ``temporary_duration``."""
        with self._lock:
            self._booking_code = session.booking_code or None
            self._ends_at = session.ends_at or datetime.now() + (temporary_duration or self.TEMPORARY_SESSION)
            self._last_minutes_left = None
            self._ticks_since_recheck = 0
            self._running = True

    def stop(self) -> None:
        with self._lock:
            self._running = False
            self._booking_code = None
            self._ends_at = None
            self._last_minutes_left = None
            self._ticks_since_recheck = 0

    def recheck_now(self) -> None:
        """Re-read the booking on the next tick."""
        with self._lock:
            self._ticks_since_recheck = self.BOOKING_RECHECK_INTERVAL_S

    def run(self) -> None:
        with self._lock:
            if not self._running:
                return
        try:
            self._recheck_booking()
            self._count_down()
        except Exception as e:
            self.exception.emit(e)

    def _recheck_booking(self) -> None:
        with self._lock:
            if not self._booking_code:
                return
            self._ticks_since_recheck += 1
            if self._ticks_since_recheck < self.BOOKING_RECHECK_INTERVAL_S:
                return
            self._ticks_since_recheck = 0
            booking_code = self._booking_code
        booking = self._backend_model.get_running_booking(booking_code)
        emit_ends_at: Optional[datetime] = None
        with self._lock:
            if not self._running or self._booking_code != booking_code:
                return
            if booking is None:
                self._ends_at = datetime.now()  # completed, cancelled or ended on the backend
            elif booking.ends_at and booking.ends_at != self._ends_at:
                self._ends_at = booking.ends_at
                self._last_minutes_left = None
                emit_ends_at = booking.ends_at
        if emit_ends_at is not None:
            self.ends_at_changed.emit(emit_ends_at)

    def _count_down(self) -> None:
        emit_expired = False
        emit_minutes: Optional[int] = None
        with self._lock:
            if not self._running or self._ends_at is None:
                return
            now = datetime.now()
            if now >= self._ends_at:
                self._running = False
                self._booking_code = None
                self._ends_at = None
                self._last_minutes_left = None
                self._ticks_since_recheck = 0
                emit_expired = True
            else:
                seconds_left = max(1, int((self._ends_at - now).total_seconds()))
                minutes_left = (seconds_left + 59) // 60
                if minutes_left != self._last_minutes_left:
                    self._last_minutes_left = minutes_left
                    emit_minutes = minutes_left
        if emit_expired:
            self.expired.emit()
        elif emit_minutes is not None:
            self.minutes_left_changed.emit(emit_minutes)
