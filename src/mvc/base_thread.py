from enum import Enum

from PySide6.QtCore import QDeadlineTimer, QMutex, QMutexLocker, QThread, QWaitCondition, Signal

class EHandle(Enum):
    """
    Exception handling strategies for BaseThread:

    - IGNORE: Ignore all exceptions.
    - ALL: Emit all exceptions.
    - ONLY_E_CHANGE: Emit only if the exception message changes.
    """
    IGNORE = 1
    ALL = 2
    ONLY_E_CHANGE = 3


class BaseThread(QThread):
    """
    A robust QThread subclass with built-in loop control, pause/resume,
    exception handling, and signals for UI-safe messaging.
    """
    info = Signal(str)
    exception = Signal(Exception)

    def __init__(
        self,
        loop: bool = False,
        interval: float = 0,
        e_handle: EHandle = EHandle.ALL
    ):
        """
        Initialize the BaseThread.

        Args:
            loop (bool): Whether to repeatedly run `run_user()`.
            interval (float): Interval between executions in seconds (if looping).
            e_handle (EHandle): Exception handling strategy.
        """
        super().__init__()
        self._loop = loop
        self._interval_ms = max(0, int(interval * 1000))
        self._e_handle = e_handle
        self._thread_kill = False
        self._thread_started = False
        self._last_exception = None

        self._mutex = QMutex()
        self._wait_condition = QWaitCondition()
        self._thread_paused = False

    def kill(self) -> None:
        """
        Request the thread to stop and wake it if paused or between runs.

        In-flight work in run_user() can finish or honor the interruption request.
        """
        self.requestInterruption()
        with QMutexLocker(self._mutex):
            self._thread_kill = True
            self._thread_paused = False
            self._wait_condition.wakeAll()

    def pause(self) -> None:
        """Pause the thread's execution."""
        with QMutexLocker(self._mutex):
            self._thread_paused = True

    def resume(self) -> None:
        """
        Resume the thread's execution if paused.

        If the thread is currently paused, it will wake immediately.
        """
        with QMutexLocker(self._mutex):
            if self._thread_paused:
                self._thread_paused = False
                self._wait_condition.wakeAll()

    def has_started(self) -> bool:
        """Return True if the thread has started."""
        with QMutexLocker(self._mutex):
            return self._thread_started

    def has_paused(self) -> bool:
        """Return True if the thread is currently paused."""
        with QMutexLocker(self._mutex):
            return self._thread_paused

    def run_user(self) -> None:
        """
        Main logic for the thread
        """
        ...

    def e_handler(self, e: Exception) -> None:
        """
        Custom exception handler
        """
        ...

    def _e_handler(self, e: Exception) -> None:
        """
        Internal exception handler based on EHandle setting
        """
        if self._e_handle == EHandle.ALL:
            self.exception.emit(e)
            self.e_handler(e)
        elif self._e_handle == EHandle.ONLY_E_CHANGE:
            if str(e) != str(self._last_exception):
                self.exception.emit(e)
                self.e_handler(e)
                self._last_exception = e
 
    def run(self) -> None:
        """
        Main thread loop
        """
        with QMutexLocker(self._mutex):
            self._thread_started = True
        try:
            while True:
                with QMutexLocker(self._mutex):
                    while self._thread_paused and not self._thread_kill:
                        self._wait_condition.wait(self._mutex)
                    if self._thread_kill:
                        break

                # Execute user logic
                try:
                    self.run_user()
                except Exception as e:
                    self._e_handler(e)

                if not self._loop:
                    break

                # A resume notification during the delay must preserve the polling interval.
                deadline = QDeadlineTimer(self._interval_ms)
                with QMutexLocker(self._mutex):
                    while not self._thread_kill and not deadline.hasExpired():
                        self._wait_condition.wait(self._mutex, deadline)
        finally:
            with QMutexLocker(self._mutex):
                self._thread_started = False
