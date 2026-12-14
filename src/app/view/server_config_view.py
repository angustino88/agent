from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

from src.app.view.widgets.ServerConfigGui import Ui_ServerConfigDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class ServerConfigView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_ServerConfigDialog()
        self.ui.setupUi(self)
        self.ui.copy_uid_btn.clicked.connect(self._copy_agent_uid)
        self.ui.toggle_otp_btn.toggled.connect(self._toggle_otp_visibility)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._ui_init()

    def _ui_init(self):
        self.ui.otp_master_code_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ui.toggle_otp_btn.setChecked(False)
        self.ui.toggle_otp_btn.setText("Show")

    def showEvent(self, event):
        # Always re-mask the OTP master code when reopening the dialog.
        self.ui.toggle_otp_btn.setChecked(False)
        super().showEvent(event)

    def _copy_agent_uid(self) -> None:
        uid = self.ui.prod_apikey_edit.text().strip()
        if not uid or uid.startswith("("):
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(uid)
            self.ui.copy_uid_btn.setText("Copied")
            QTimer.singleShot(1500, lambda: self.ui.copy_uid_btn.setText("Copy"))

    def _toggle_otp_visibility(self, visible: bool) -> None:
        self.ui.otp_master_code_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.ui.toggle_otp_btn.setText("Hide" if visible else "Show")

    def set_enrolled(self, enrolled: bool) -> None:
        self.ui.enrollment_pill.setText("Enrolled" if enrolled else "Not Enrolled")
        self.ui.enrollment_dot.setProperty("state", "ok" if enrolled else "warn")
        _repolish(self.ui.enrollment_dot)
        self.ui.copy_uid_btn.setEnabled(enrolled)

    def set_backend(self, frontend_url: str, backend_url: str, agent_uid: str):
        """Lab Mango web app, the department backend and this computer's agent identity."""
        self.ui.prod_frontend_edit.setText(frontend_url or "-")
        self.ui.prod_backend_edit.setText(backend_url or "(not enrolled)")
        self.ui.prod_apikey_edit.setText(agent_uid or "(not enrolled)")

    def set_service_gateway(self, url: str, token: str):
        self.ui.service_gateway_backend_edit.setText(url or "-")
        self.ui.service_gateway_token_edit.setText(token or "-")

    def set_otp_master_code(self, code: str | None, *, unavailable: bool = False) -> None:
        field = self.ui.otp_master_code_edit
        field.setText(code or "")
        field.setPlaceholderText("OS credential store unavailable" if unavailable else "")
        self.ui.toggle_otp_btn.setEnabled(bool(code))

    def set_safe_mode(self, enabled: bool):
        self.ui.safe_mode_edit.setText("Enabled" if enabled else "Disabled")
