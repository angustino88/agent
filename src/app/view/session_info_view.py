from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog

from src.app.view.widgets.SessionInfoGui import Ui_SessionInfoDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class SessionInfoView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_SessionInfoDialog()
        self.ui.setupUi(self)
        self.ui.copy_booking_btn.clicked.connect(self._copy_booking_code)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._ui_init()

    def _ui_init(self):
        self.clear_info()

    @staticmethod
    def _format(value) -> str:
        return value.strftime("%Y-%m-%d %H:%M") if value else "-"

    def _copy_booking_code(self) -> None:
        code = self.ui.booking_number_edit.text().strip()
        if not code or code == "-":
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(code)
            self.ui.copy_booking_btn.setText("Copied")
            QTimer.singleShot(1500, lambda: self.ui.copy_booking_btn.setText("Copy"))

    def set_status_hint(self, text: str) -> None:
        self.ui.status_hint_label.setText(text)

    def set_session(self, session, ends_at=None):
        """Show a :class:`RemoteSession`; ``ends_at`` overrides the booking end (temporary sessions)."""
        code = session.booking_code or "-"
        self.ui.booking_number_edit.setText(code)
        self.ui.copy_booking_btn.setEnabled(bool(session.booking_code))
        display_user = session.remote_user_display_name or session.remote_user
        if session.remote_user_display_name and session.remote_user and session.remote_user_display_name != session.remote_user:
            display_user = f"{session.remote_user_display_name} ({session.remote_user})"
        self.ui.remote_user_edit.setText(display_user)
        self.ui.remote_ip_edit.setText(session.remote_ip or "-")
        self.ui.remote_computer_edit.setText(session.remote_computer or "-")
        self.ui.from_datetime_edit.setText(self._format(session.starts_at))
        effective_end = ends_at or session.ends_at
        self.ui.to_datetime_edit.setText(self._format(effective_end))

        dot = self.ui.session_mode_dot
        pill = self.ui.session_mode_pill
        if session.is_admin_session:
            pill.setText("Admin")
            dot.setProperty("state", "info")
            self.ui.status_hint_label.setText("Administrator session")
        elif session.has_booking:
            pill.setText("Booked")
            dot.setProperty("state", "ok")
            self.ui.status_hint_label.setText("Active booking")
        else:
            pill.setText("Temporary")
            dot.setProperty("state", "warn")
            self.ui.status_hint_label.setText("Temporary OTP session")
        _repolish(dot)

        has_booking = bool(session.has_booking)
        self.ui.refresh_booking_btn.setEnabled(has_booking)
        self.ui.update_booking_btn.setEnabled(has_booking)
        self.ui.end_booking_btn.setEnabled(has_booking)
        self.set_minutes_left(0)

    def clear_info(self):
        self.ui.booking_number_edit.setText("-")
        self.ui.copy_booking_btn.setEnabled(False)
        self.ui.remote_user_edit.setText("-")
        self.ui.remote_ip_edit.setText("-")
        self.ui.remote_computer_edit.setText("-")
        self.ui.from_datetime_edit.setText("-")
        self.ui.to_datetime_edit.setText("-")
        self.ui.hour_lcdNumber.display(0)
        self.ui.minute_lcdNumber.display(0)
        self._set_countdown_state("")
        self.ui.session_mode_pill.setText("Idle")
        self.ui.session_mode_dot.setProperty("state", "idle")
        _repolish(self.ui.session_mode_dot)
        self.ui.status_hint_label.setText("No active session")
        self.ui.refresh_booking_btn.setEnabled(False)
        self.ui.update_booking_btn.setEnabled(False)
        self.ui.end_booking_btn.setEnabled(False)

    def _set_countdown_state(self, state: str) -> None:
        for lcd in (self.ui.hour_lcdNumber, self.ui.minute_lcdNumber):
            lcd.setProperty("state", state)
            _repolish(lcd)

    def set_ends_at(self, ends_at):
        self.ui.to_datetime_edit.setText(self._format(ends_at))
        self.ui.status_hint_label.setText(f"Ends {self._format(ends_at)}")

    def set_minutes_left(self, minutes_left: int):
        mins = max(0, int(minutes_left))
        hours, minutes = divmod(mins, 60)
        self.ui.hour_lcdNumber.display(hours)
        self.ui.minute_lcdNumber.display(minutes)
        if mins == 0:
            self._set_countdown_state("")
        elif mins <= 5:
            self._set_countdown_state("error")
        elif mins <= 10:
            self._set_countdown_state("warn")
        else:
            self._set_countdown_state("")

    def show_dialog(self):
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
