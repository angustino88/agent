from datetime import datetime
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QSystemTrayIcon

from src.app.view.ui_dispatch import UiDispatcher
from src.app.view.widgets.MainWindowGui import Ui_MainWindow
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory

_SESSION_LABEL_WIDTH = 198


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
        self._tray_enabled = True
        self._dispatch = UiDispatcher(self)
        self.ui.session_status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.ui.session_status_label.setMaximumWidth(_SESSION_LABEL_WIDTH)
        self.set_admin_enabled(False)
        self.ui.session_info_btn.setFocus(Qt.FocusReason.OtherFocusReason)

    def init(self):
        app_config = self.model.config_model.app_config
        self._backend_model = self.model.backend_model
        self._tray_enabled = app_config.SYS_TRAY_ENABLED
        self.setWindowTitle(f"{app_config.APP_DISPLAY_NAME} Agent")
        computer = self.model.computer_model
        hostname = computer.computer_name or "-"
        self.ui.computer_name_edit.setText(hostname)
        self.ui.computer_name_edit.setCursorPosition(0)
        self.ui.computer_name_edit.setToolTip(hostname)
        self.ui.computer_ip_edit.setText(computer.computer_ip or "-")
        self.ui.version_label.setText(f"v{app_config.APP_VERSION}")

        self.bind_model("backend:connection", lambda _: self._dispatch.invoke(self._refresh_backend_status))
        self._refresh_backend_status()
        self.set_session_status(None)
        self.set_admin_enabled(bool(getattr(app_config, "IS_DEVELOPMENT", False)))

    def _refresh_backend_status(self) -> None:
        self.set_backend_status(
            enrolled=self._backend_model.is_enrolled,
            online=self._backend_model.last_heartbeat_ok,
            accepted_at=self._backend_model.last_heartbeat_at,
        )

    def set_backend_status(
        self, *, enrolled: bool, online: bool | None, accepted_at: datetime | None = None
    ) -> None:
        if not enrolled:
            state = "warn"
            text = "Not enrolled"
            detail = "A lab operator can enroll this workstation."
        elif online is True:
            state = "ok"
            text = "Online"
            detail = "The Lab Mango backend accepted the latest heartbeat."
        elif online is False:
            state = "error"
            text = "Offline"
            detail = "The latest heartbeat failed. The agent retries automatically."
        else:
            state = "info"
            text = "Connecting"
            detail = "This workstation is enrolled and awaiting its first heartbeat."
        if enrolled and accepted_at is not None:
            detail += f"\nLast accepted heartbeat at {accepted_at:%Y-%m-%d %H:%M:%S} (local time)."

        dot = self.ui.backend_status_dot
        label = self.ui.backend_status_label
        dot.setProperty("state", state)
        dot.setToolTip(detail)
        label.setText(text)
        label.setToolTip(detail)
        self.ui.backend_caption.setToolTip(detail)
        _repolish(dot)

    def set_session_status(self, session, minutes_left: int | None = None) -> None:
        dot = self.ui.session_status_dot
        label = self.ui.session_status_label
        if session is None:
            state = "idle"
            text = "Idle"
            detail = "No active remote session."
        else:
            user = session.remote_user_display_name or session.remote_user or "Signed-in user"
            if minutes_left is None:
                status = "Operator" if session.is_admin_session else ("Booked" if session.has_booking else "Temporary")
                state = "info" if session.is_admin_session else "ok"
                detail = f"{user} · {status}"
            else:
                h, m = divmod(max(0, int(minutes_left)), 60)
                status = f"{h}h {m:02d}m" if h else f"{m}m"
                state = "error" if minutes_left <= 5 else ("warn" if minutes_left <= 10 else "ok")
                detail = f"{user} · {status} remaining"
            suffix = f" · {status}"
            metrics = label.fontMetrics()
            # Keep part of the name visible when a large font widens the suffix.
            available = max(_SESSION_LABEL_WIDTH // 3, _SESSION_LABEL_WIDTH - metrics.horizontalAdvance(suffix))
            text = metrics.elidedText(user, Qt.TextElideMode.ElideRight, available) + suffix

        dot.setProperty("state", state)
        label.setText(text)
        label.setAccessibleName(detail)
        self.ui.session_badge.setToolTip(f"<p>{escape(detail)}</p>")
        _repolish(dot)

    def set_admin_enabled(self, enabled: bool) -> None:
        self.ui.check_update_action.setEnabled(enabled)
        self.ui.settings_btn.setEnabled(enabled)
        self.ui.server_config_btn.setEnabled(enabled)
        self.ui.device_monitor_btn.setEnabled(enabled)
        self.ui.log_check_btn.setEnabled(enabled)
        self.ui.health_check_btn.setEnabled(enabled)
        self.ui.operator_access_hint.setVisible(not enabled)

    def restore_and_focus_window(self) -> None:
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        if self._tray_enabled and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()
