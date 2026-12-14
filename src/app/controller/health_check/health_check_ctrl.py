import traceback
from typing import Optional

from src.app.controller.health_check.health_check_thread import HealthCheckThread
from src.app.view.ui_dispatch import UiDispatcher
from src.mvc.base_controller import BaseController
from src.mvc.slot_guard import slot_guard

STOP_TIMEOUT_MS = 3000


class HealthCheckCtrl(BaseController):
    def __init__(self):
        """
        Controller for on-demand health checks.
        Thread is created lazily and reused while running.
        """
        super().__init__()
        self._initialized = False
        self._logger = None
        self._health_info_view = None
        self._backend_model = None
        self._gateway_model = None
        self._ui: Optional[UiDispatcher] = None
        self._stale_threads: list[HealthCheckThread] = []
        self._health_check_thread: Optional[HealthCheckThread] = None

    def init(self):
        if self._initialized:
            return self
        self._logger = self.model.logging_model.system_logger
        self._health_info_view = self.view.health_info_view
        self._backend_model = self.model.backend_model
        self._gateway_model = self.model.gateway_model
        self._ui = UiDispatcher(self._health_info_view)

        self.view.main_window_view.ui.health_check_btn.clicked.connect(self.show_dialog)
        if hasattr(self._health_info_view.ui, "rerun_btn"):
            self._health_info_view.ui.rerun_btn.clicked.connect(self.rerun)
        if hasattr(self._health_info_view.ui, "close_btn"):
            self._health_info_view.ui.close_btn.clicked.connect(self._health_info_view.close)
        self._initialized = True
        return self

    # ------------------------------------------------------------------ private

    def _handle_exception(self, e: Exception):
        tb_str = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        self._logger.error(f"[HealthCheck] {tb_str}")
        if self._health_info_view:
            self._health_info_view.console(f"Error: {e}")

    def _is_thread_running(self) -> bool:
        return self._health_check_thread is not None and self._health_check_thread.isRunning()

    def _start_thread(self, clear_view: bool = True):
        if self._health_check_thread is not None:
            self._health_info_view.show()
            self._health_info_view.raise_()
            self._health_info_view.activateWindow()
            return

        if clear_view:
            self._health_info_view.clear()
        if hasattr(self._health_info_view, "set_running"):
            self._health_info_view.set_running(True)

        licenses = []
        license_checks = []
        try:
            licenses = self.bus_request("get:licenses") or []
            license_checks = self.bus_request("get:license_checks") or []
        except Exception:
            pass

        self._health_check_thread = HealthCheckThread(
            self._backend_model,
            self._gateway_model,
            self.model.runner,
            self.view.runner,
            self.bus_request("get:runner"),
            licenses=licenses,
            license_checks=license_checks,
        )
        self._health_check_thread.exception.connect(
            lambda err: self._ui.invoke(lambda e=err: self._handle_exception(e))
        )
        self._health_check_thread.health_info.connect(
            lambda line: self._ui.invoke(lambda msg=line: self._health_info_view.console(msg))
        )
        self._health_check_thread.summary_ready.connect(
            lambda ok, text: self._ui.invoke(lambda o=ok, t=text: self._on_summary_ready(o, t))
        )
        thread = self._health_check_thread
        thread.finished.connect(lambda: self._ui.invoke(lambda: self._on_thread_finished(thread)))
        self._health_check_thread.start()
        self._health_info_view.show()
        self._health_info_view.raise_()
        self._health_info_view.activateWindow()

    def _on_summary_ready(self, ok: bool, text: str) -> None:
        if hasattr(self._health_info_view, "set_status"):
            self._health_info_view.set_status("ok" if ok else "warn", text)

    def _on_thread_finished(self, thread=None):
        if thread in self._stale_threads:
            self._stale_threads.remove(thread)
        # A stopped run finishes later; it must not clear the thread of a newer run.
        if thread is not None and thread is not self._health_check_thread:
            return
        if hasattr(self._health_info_view, "set_running"):
            self._health_info_view.set_running(False)
        self._health_check_thread = None

    def _stop_thread(self, announce: bool = True):
        if not self._is_thread_running():
            if announce and self._health_info_view:
                self._health_info_view.console("No health check is running.")
            return
        try:
            self._health_check_thread.kill()
            if not self._health_check_thread.wait(STOP_TIMEOUT_MS):
                # Keep a reference: destroying a running QThread aborts the process.
                self._stale_threads.append(self._health_check_thread)
                self._logger.warning("[HealthCheck] Thread did not stop in time; it finishes in the background.")
            if announce and self._health_info_view:
                self._health_info_view.console("Health check stopped.")
        except Exception as e:
            self._handle_exception(e)
        finally:
            self._health_check_thread = None
            if hasattr(self._health_info_view, "set_running"):
                self._health_info_view.set_running(False)

    # ------------------------------------------------------------------ public

    def teardown(self):
        """Stop running health check thread on application exit."""
        self.shutdown()
        super().teardown()

    def shutdown(self):
        """Call on application exit."""
        self._stop_thread(announce=False)

    # ------------------------------------------------------------------ slots

    @slot_guard(on_exception=_handle_exception)
    def show_dialog(self):
        """Open dialog and start a fresh health check run."""
        self._start_thread(clear_view=True)

    @slot_guard(on_exception=_handle_exception)
    def rerun(self):
        """Explicit rerun requested by user."""
        self._stop_thread(announce=False)
        self._start_thread(clear_view=True)

    @slot_guard(on_exception=_handle_exception)
    def stop(self):
        """Stop current health check (if running)."""
        self._stop_thread()

    @slot_guard(on_exception=_handle_exception)
    def append_remote_session(self):
        if not self._initialized:
            return
        try:
            session = self.bus_request("get:remote_session")
            self._health_info_view.console(f"Session: {session}")
        except Exception as e:
            self._handle_exception(e)
