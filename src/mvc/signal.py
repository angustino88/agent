"""Custom Signal class with weak references, type checking, and async support."""
from __future__ import annotations

import asyncio
import inspect
import logging
import weakref
from contextlib import contextmanager
from typing import Any, Callable

_log = logging.getLogger(__name__)


class Signal:
    """Lightweight signal/slot mechanism independent of Qt.

    Features:
    * Optional argument type-checking (pass types to the constructor).
    * Weak references for bound methods (prevents reference cycles).
    * Async coroutine support when an event loop is running.
    * ``blocked()`` context manager to temporarily suppress emissions.
    """

    def __init__(self, *types: type) -> None:
        """Initialize with optional *types* for strict argument type-checking."""
        self._types: list[type] = list(types)
        self._slots: list[weakref.WeakMethod | Callable] = []
        self._blocked = False

    def __str__(self) -> str:
        return f"<Signal types={self._types}, slots={len(self._slots)}>"

    # ---- type validation ----------------------------------------------------

    def _type_check(self, args: tuple[Any, ...]) -> bool:
        if not self._types:
            return True
        if len(args) != len(self._types):
            caller = inspect.stack()[2].function
            raise TypeError(
                f"{caller}() expected {len(self._types)} arguments, got {len(args)}"
            )
        for arg, expected in zip(args, self._types):
            if not isinstance(arg, expected):
                caller = inspect.stack()[2].function
                raise TypeError(
                    f"{caller}() expected type {expected.__name__}, "
                    f"got {type(arg).__name__}"
                )
        return True

    # ---- connect / disconnect -----------------------------------------------

    @staticmethod
    def _resolve(entry: weakref.WeakMethod | Callable) -> Callable | None:
        return entry() if isinstance(entry, weakref.WeakMethod) else entry

    def is_connected(self, slot: Callable) -> bool:
        """Return ``True`` if *slot* is currently connected."""
        return any(self._resolve(s) == slot for s in self._slots)

    def connect(self, slot: Callable) -> None:
        """Connect *slot* (uses a weak reference for bound methods).

        Connecting the same slot twice is a no-op, so it is never called twice per emit.
        """
        if not callable(slot):
            raise TypeError("Slot must be callable")
        if self.is_connected(slot):
            return
        if getattr(slot, "__self__", None) is not None and hasattr(slot, "__func__"):
            self._slots.append(weakref.WeakMethod(slot))
        else:
            self._slots.append(slot)

    def disconnect(self, slot: Callable) -> bool:
        """Disconnect *slot*.  Returns ``True`` if it was connected.

        Bound methods are compared by equality: ``obj.method`` creates a new
        object on every access, so an identity check would never match.
        """
        for s in reversed(self._slots):
            if self._resolve(s) == slot:
                self._slots.remove(s)
                return True
        return False

    def disconnect_all(self) -> None:
        """Disconnect all slots."""
        self._slots.clear()

    @property
    def slot_count(self) -> int:
        """Number of currently connected (alive) slots."""
        return sum(1 for s in self._slots if self._resolve(s) is not None)

    # ---- blocking -----------------------------------------------------------

    @contextmanager
    def blocked(self):
        """Context manager that temporarily suppresses ``emit()``::

            with signal.blocked():
                widget.setText("...")  # connected slots won't fire
        """
        previous, self._blocked = self._blocked, True
        try:
            yield
        finally:
            self._blocked = previous  # nesting-safe

    # ---- emit ---------------------------------------------------------------

    def emit(self, *args: Any) -> None:
        """Emit the signal, calling all connected slots with *args*.

        Dead weak-references are pruned automatically on each emit.
        Suppressed when inside a ``blocked()`` context.
        """
        if self._blocked:
            return

        if not self._type_check(args):
            return

        dead = False
        # Iterate over a snapshot so slots may connect/disconnect during emit.
        for s in list(self._slots):
            target = self._resolve(s)
            if target is None:
                dead = True  # weakref dead — pruned below
                continue
            try:
                result = target(*args)
                if result is not None:
                    try:
                        if asyncio.iscoroutine(result):
                            asyncio.get_running_loop().create_task(result)
                    except RuntimeError:
                        pass
            except Exception as exc:
                _log.exception("Signal slot error in %r: %s", target, exc)
        if dead:
            self._slots = [s for s in self._slots if self._resolve(s) is not None]