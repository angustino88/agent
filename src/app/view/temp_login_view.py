from PySide6.QtCore import QRegularExpression, Qt, QTimer
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import QDialog

from src.app.theme import Theme
from src.app.view.widgets.TempLoginGui import Ui_TempLoginDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.dialog_layout import fit_dialog_height
from src.utils.metaclass import metaclass_factory


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class TempLoginView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_TempLoginDialog()
        self.ui.setupUi(self)
        self._cooldown_remaining = 0
        self._cooldown_timer = QTimer(self)
        self._cooldown_timer.setInterval(1000)
        self._cooldown_timer.timeout.connect(self._tick_cooldown)
        self.ui.error_label.hide()

    def init(self):
        self._app_config = self.model.config_model.app_config
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self._ui_init()

    def _ui_init(self):
        self.setStyleSheet(Theme.load_qss("login_dark", asset_dir=self._app_config.ASSET_DIR))
        validator = QRegularExpressionValidator(QRegularExpression(r"^\d{0,6}$"), self)
        self.ui.otp_code_edit.setValidator(validator)
        self.ui.otp_code_edit.setMaxLength(6)
        self.ui.otp_code_edit.textChanged.connect(lambda _: self.set_error(""))

    def showEvent(self, event):
        super().showEvent(event)
        self.set_error("")
        self.ui.otp_code_edit.setFocus()

    def set_error(self, message: str) -> None:
        text = (message or "").strip()
        self.ui.error_label.setText(text)
        self.ui.error_label.setVisible(bool(text))
        fit_dialog_height(self)

    def start_resend_cooldown(self, seconds: int = 30) -> None:
        self._cooldown_remaining = max(1, int(seconds))
        self.ui.resend_btn.setEnabled(False)
        self.ui.resend_btn.setText(f"Resend in {self._cooldown_remaining}s")
        self._cooldown_timer.start()

    def _tick_cooldown(self) -> None:
        self._cooldown_remaining -= 1
        if self._cooldown_remaining <= 0:
            self._cooldown_timer.stop()
            self.ui.resend_btn.setEnabled(True)
            self.ui.resend_btn.setText("Resend code")
        else:
            self.ui.resend_btn.setText(f"Resend in {self._cooldown_remaining}s")

    def get_otp(self) -> str:
        return self.ui.otp_code_edit.text().strip()

    def clear_otp(self) -> None:
        self.ui.otp_code_edit.clear()
        self.set_error("")