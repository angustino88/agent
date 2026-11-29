from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog

from src.app.view.widgets.HealthInfoGui import Ui_HealthInfoDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class HealthInfoView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    closed = Signal()

    def __init__(self):
        super().__init__()
        self.ui = Ui_HealthInfoDialog()
        self.ui.setupUi(self)
        self.ui.copy_btn.clicked.connect(self._copy_report)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._ui_init()

    def _ui_init(self):
        self.set_status("idle", "Ready")

    def _copy_report(self) -> None:
        text = self.ui.console_output.toPlainText()
        if not text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.ui.copy_btn.setText("Copied")
            QTimer.singleShot(1500, lambda: self.ui.copy_btn.setText("Copy Report"))

    def set_running(self, running: bool) -> None:
        self.ui.rerun_btn.setEnabled(not running)
        self.ui.rerun_btn.setText("Checking..." if running else "Rerun Check")
        if running:
            self.set_status("info", "Running check...")

    def set_status(self, state: str, text: str) -> None:
        self.ui.status_pill.setText(text)
        self.ui.status_dot.setProperty("state", state)
        _repolish(self.ui.status_dot)

    def console(self, text: str) -> None:
        self.ui.console_output.appendPlainText(text)

    def clear(self) -> None:
        self.ui.console_output.clear()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)