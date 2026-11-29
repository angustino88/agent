from PySide6.QtWidgets import QMainWindow, QMessageBox

from src.app.view.widgets.MainWindowGui import Ui_MainWindow
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class MainWindowView(QMainWindow, BaseView, metaclass=metaclass_factory(QMainWindow, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._computer_model = self.model.computer_model
        self._backend_model = self.model.backend_model
        self._computer_name = self._computer_model.computer_name
        self._computer_ip = self._computer_model.computer_ip
        self._ui_init()

    def _ui_init(self):
        self.setWindowTitle(f"{self._app_config.APP_DISPLAY_NAME} Agent")
        self.ui.computer_name_edit.setText(self._computer_name or "-")
        self.ui.computer_ip_edit.setText(self._computer_ip or "-")
        self.ui.version_label.setText(f"v{self._app_config.APP_VERSION}")

        enrolled = self._backend_model.is_enrolled
        self.set_backend_status(enrolled=enrolled, online=self._backend_model.last_heartbeat_ok)
        self.set_session_status(None)

        # Deny-by-default for admin actions unless running in development/debug mode.
        initial_admin = bool(getattr(self._app_config, "IS_DEVELOPMENT", False))
        self.set_admin_enabled(initial_admin)

    # =========================================================================
    # Public
    # =========================================================================

    def set_backend_status(self, *, enrolled: bool, online: bool | None) -> None:
        dot = self.ui.backend_status_dot
        label = self.ui.backend_status_label
        if not enrolled:
            state = "warn"
            text = "Not enrolled"
            tip = "Agent is not enrolled. Run `LabMango enroll` as administrator."
        elif online is True:
            state = "ok"
            text = "Online"
            tip = "Connected to Lab Mango backend."
        elif online is False:
            state = "error"
            text = "Offline"
            tip = "Backend unreachable — retrying automatically."
        else:
            state = "info"
            text = "Enrolled"
            tip = "Agent enrolled; waiting for heartbeat."
        dot.setProperty("state", state)
        dot.setToolTip(tip)
        label.setText(text)
        label.setToolTip(tip)
        _repolish(dot)

    def set_session_status(self, session, minutes_left: int | None = None) -> None:
        dot = self.ui.session_status_dot
        label = self.ui.session_status_label
        if session is None:
            dot.setProperty("state", "idle")
            label.setText("Idle")
            self.ui.session_badge.setToolTip("No active remote session.")
        else:
            user = session.remote_user_display_name or session.remote_user
            if minutes_left is not None:
                h, m = divmod(max(0, int(minutes_left)), 60)
                time_str = f"{h}h {m:02d}m" if h else f"{m}m"
                label.setText(f"{user} · {time_str}")
                state = "error" if minutes_left <= 5 else ("warn" if minutes_left <= 10 else "ok")
            else:
                mode = "Maintenance" if session.is_maintenance else ("Booked" if session.has_booking else "Temporary")
                label.setText(f"{user} · {mode}")
                state = "info" if session.is_maintenance else "ok"
            dot.setProperty("state", state)
            self.ui.session_badge.setToolTip(f"Active session: {user}")
        _repolish(dot)

    def set_admin_enabled(self, enabled: bool) -> None:
        self.ui.check_update_action.setEnabled(enabled)
        self.ui.settings_btn.setEnabled(enabled)
        self.ui.server_config_btn.setEnabled(enabled)
        self.ui.device_monitor_btn.setEnabled(enabled)
        self.ui.log_check_btn.setEnabled(enabled)
        self.ui.health_check_btn.setEnabled(enabled)

    def restore_and_focus_window(self) -> None:
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.model.config_model.app_config.IS_DEVELOPMENT:
            reply = QMessageBox.question(
                self,
                "Confirm Exit",
                "Are you sure you want to exit Lab Mango Agent?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                event.accept()
            else:
                event.ignore()
        else:
            event.ignore()
            self.hide()