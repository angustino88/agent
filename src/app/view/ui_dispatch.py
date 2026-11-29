"""Thread-safe main-thread UI dispatcher for Qt callbacks.

Background workers (``QThread`` subclasses and ``@task(..., heavy=True)``) must
never touch Qt widgets directly. Controllers that do not inherit from ``QObject``
would otherwise receive ``Qt.DirectConnection`` slots on the emitting worker
thread. Calling :meth:`UiDispatcher.invoke` executes *fn* immediately when already
on the Qt GUI thread, or queues it onto the main thread via a ``QueuedConnection``.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import QApplication


class UiDispatcher(QObject):
    """Marshals arbitrary callables onto the QApplication main thread."""

    _call_signal = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        app = QApplication.instance()
        if app is not None and self.thread() is not app.thread():
            self.moveToThread(app.thread())
        self._call_signal.connect(self._execute, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _execute(self, fn: Callable[[], None]) -> None:
        fn()

    def invoke(self, fn: Callable[[], None]) -> None:
        """Run *fn* on the GUI thread (inline if already there, queued otherwise)."""
        app = QApplication.instance()
        if app is None or QThread.currentThread() is app.thread():
            fn()
            return
        self._call_signal.emit(fn)
