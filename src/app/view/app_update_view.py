from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox

from src.app.view.widgets.AppUpdateGui import Ui_AppUpdateDialog
from src.mvc.base_view import BaseView
from src.mvc.console import WidgetConsole
from src.mvc.event_logger import log_events
from src.pkgman.updater import UpdateStage
from src.utils.metaclass import metaclass_factory


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class AppUpdateView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_AppUpdateDialog()
        self.ui.setupUi(self)
        self._stage: UpdateStage | None = None
        self._app_config = None
        self._syslog = None
        self._console: WidgetConsole | None = None

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._syslog = self.model.logging_model.system_logger
        self._ui_init()
        self.set_stage(None)

    def get_stage(self) -> UpdateStage | None:
        return self._stage

    def set_stage(self, stage: UpdateStage | None):
        self._stage = stage
        if stage is None:
            upd_enabled = False
            cancel_enabled = True
            cancel_text = "Close"
        elif stage == UpdateStage.READY:
            upd_enabled = True
            cancel_enabled = True
            cancel_text = "Close"
        elif stage in (UpdateStage.PREPARE, UpdateStage.DOWNLOAD, UpdateStage.INSTALL):
            upd_enabled = False
            cancel_enabled = True
            cancel_text = "Cancel"
        elif stage == UpdateStage.FINALIZE:
            upd_enabled = False
            cancel_enabled = False
            cancel_text = "Finalizing..."
        elif stage == UpdateStage.ERROR:
            upd_enabled = True
            cancel_enabled = True
            cancel_text = "Close"
        else:
            upd_enabled = False
            cancel_enabled = False
            cancel_text = "Cancel"

        self.ui.update_btn.setEnabled(upd_enabled)
        self.ui.cancel_btn.setEnabled(cancel_enabled)
        self.ui.cancel_btn.setText(cancel_text)

    def update_stage(self, stage_str: str):
        try:
            stage = UpdateStage(stage_str)
        except Exception:
            return
        self.set_stage(stage)

    def set_busy(self, message: str) -> None:
        self.ui.stage_label.setText(message)
        self.ui.progress_bar.setRange(0, 0)  # indeterminate busy bar

    def set_progress(self, percent: int, message: str = "") -> None:
        self.ui.progress_bar.setRange(0, 100)
        self.ui.progress_bar.setValue(max(0, min(100, int(percent))))
        if message:
            self.ui.stage_label.setText(message)

    def reset_progress(self) -> None:
        self.ui.progress_bar.setRange(0, 100)
        self.ui.progress_bar.setValue(0)
        self.ui.stage_label.setText("Preparing update...")

    def _ui_init(self):
        self._console = WidgetConsole(
            self.ui.console_output,
            theme="light",
            formatter="[{timestamp}] [{level:<5}] {msg}",
        )
        self.ui.name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.ui.version_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.ui.name_label.setText(f"{self._app_config.APP_DISPLAY_NAME} Agent")
        self.update_version_label(self._app_config.APP_VERSION)
        self.set_progress(0, "Ready to check for updates.")

    def update_version_label(self, version: str):
        self.ui.version_label.setText(f"Current version: {version}")

    @property
    def console(self):
        return self._console

    def closeEvent(self, event):
        if self._stage == UpdateStage.FINALIZE:
            QMessageBox.information(
                self,
                "Update Finalizing",
                "Finalizing update — please wait. The application will restart automatically.",
            )
            event.ignore()
        elif self._stage not in (None, UpdateStage.READY, UpdateStage.ERROR):
            QMessageBox.information(
                self,
                "Update In Progress",
                "An update is in progress. Click Cancel first if you want to abort.",
            )
            event.ignore()
        else:
            event.accept()
            super().closeEvent(event)