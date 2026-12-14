import os
import signal
import sys
import threading
import traceback
from pathlib import Path


def get_app_root() -> Path:
    """
    Returns the directory where the application is installed or running from.
    Works for:
    - Development (Python script)
    - Packaged EXE (PyInstaller)
    - Any working directory
    """
    if getattr(sys, "frozen", False):
        # When bundled (PyInstaller EXE)
        return Path(sys.executable).parent
    else:
        # When running from source
        return Path(__file__).resolve().parent.parent


APP_ROOT = get_app_root()
sys.path.insert(0, str(APP_ROOT))
os.environ["LABMANGO_ROOT"] = str(APP_ROOT)

_CLI_COMMANDS = frozenset(("enroll", "run", "service", "status", "doctor", "unenroll", "version", "-h", "--help"))


def attach_parent_console() -> None:
    """The packaged app is a windowed executable without a console. When it is started from a
    terminal for a command-line sub-command, attach to that terminal so output and prompts show."""
    if os.name != "nt" or sys.stdout is not None:
        return
    import ctypes

    ATTACH_PARENT_PROCESS = -1
    if ctypes.windll.kernel32.AttachConsole(ATTACH_PARENT_PROCESS):
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        sys.stdin = open("CONIN$", "r", encoding="utf-8")


def _is_cli_invocation(argv: list[str]) -> bool:
    """Return True when argv targets the headless CLI (including top-level --home or -h/--help)."""
    if not argv:
        return False
    first = argv[0]
    if first in _CLI_COMMANDS:
        return True
    if first == "--home" or first.startswith("--home="):
        return True
    return False


# Command line sub-commands (`LabMango [--home ...] enroll|run|service|status|doctor|unenroll|version ...`)
# run without starting Qt.
if __name__ == "__main__" and _is_cli_invocation(sys.argv[1:]):
    attach_parent_console()
    from src.agent_cli import main as agent_cli_main

    sys.exit(agent_cli_main(sys.argv[1:]))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from prj.config.builder.build_config import BuildConfig
from src.app.controller.main_controller import MainController
from src.app.model.main_model import MainModel
from src.app.view.main_view import MainView
from src.core.runtime.logging_utils import redact_secrets
from src.mvc.router import Router
from src.utils.single_instance import InstanceScope, SingleInstance


def _install_crash_hooks(logger_getter) -> None:
    """Ensure unhandled main-thread and worker-thread exceptions are logged safely (secret-redacted)."""

    def _log_unhandled(source: str, exc_type, exc_value, exc_tb) -> None:
        formatted = redact_secrets("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
        logger = logger_getter()
        if logger is not None:
            logger.critical("[Crash:%s] Unhandled exception:\n%s", source, formatted)
        elif sys.stderr is not None:
            print(f"[Crash:{source}] {formatted}", file=sys.stderr)

    def _sys_hook(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            return
        _log_unhandled("MainThread", exc_type, exc_value, exc_tb)

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        name = args.thread.name if args.thread else "WorkerThread"
        _log_unhandled(name, args.exc_type, args.exc_value, args.exc_traceback)

    sys.excepthook = _sys_hook
    threading.excepthook = _thread_hook


def _should_start_in_tray(app_config, sys_argv: list[str]) -> bool:
    """Return True when the desktop app should start hidden in the background/system tray."""
    return bool(getattr(app_config, "SYS_TRAY_ENABLED", True)) and "--show" not in sys_argv


class LabMangoApp(QApplication):
    def __init__(self, sys_argv):
        super().__init__(sys_argv)
        route_name = BuildConfig.APP_NAME
        self.router = Router()
        self.router.register(route_name, MainModel, MainView, MainController)
        self.controller = self.router.resolve(route_name)
        _install_crash_hooks(self._system_logger)
        self._install_signal_handlers()
        self.setQuitOnLastWindowClosed(False)
        self.aboutToQuit.connect(self._on_about_to_quit)
        app_config = self.controller.model.config_model.app_config
        if not (_should_start_in_tray(app_config, sys_argv) and QSystemTrayIcon.isSystemTrayAvailable()):
            self.controller.view.main_window_view.show()

    def _system_logger(self):
        try:
            return self.controller.model.logging_model.system_logger
        except Exception:
            return None

    def _install_signal_handlers(self) -> None:
        """Allow SIGINT/SIGTERM to trigger a clean Qt shutdown instead of hard termination."""

        def _request_quit(_signum, _frame) -> None:
            # Queue process shutdown without invoking the window's close-to-tray policy.
            QTimer.singleShot(0, self.exit)

        for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    signal.signal(sig, _request_quit)
                except (OSError, ValueError):
                    pass
        # Periodic no-op wakeup so Python signal handlers run while Qt's event loop is idle.
        self._signal_timer = QTimer(self)
        self._signal_timer.setInterval(500)
        self._signal_timer.timeout.connect(lambda: None)
        self._signal_timer.start()

    def _on_about_to_quit(self):
        try:
            self.router.teardown_all()
        except Exception as error:
            logger = self._system_logger()
            if logger is not None:
                logger.warning("[Shutdown] Teardown error: %s", error)


if __name__ == "__main__":
    single_instance = "--skip-instance-check" not in sys.argv
    instance_guard = SingleInstance(BuildConfig.APP_NAME, scope=InstanceScope.PER_USER)
    instance_guard.acquire_or_exit(enable=single_instance, exit_code=0)
    app = LabMangoApp(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    sys.exit(app.exec())
