from PySide6.QtWidgets import QDialog, QFileDialog

from src.app.view.widgets.SettingsGui import Ui_SettingsDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class SettingsView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_SettingsDialog()
        self.ui.setupUi(self)
        self.ui.browse_dir_btn.clicked.connect(self._browse_sharing_dir)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._ui_init()

    def _ui_init(self):
        pass

    def _browse_sharing_dir(self) -> None:
        current = self.ui.sharing_dir_edit.text().strip()
        selected = QFileDialog.getExistingDirectory(self, "Select Sharing Directory", current)
        if selected:
            self.ui.sharing_dir_edit.setText(selected)

    def set_app_debug_enabled(self, enabled: bool):
        self.ui.debug_enabled_checkbox.setChecked(bool(enabled))

    def get_app_debug_enabled(self) -> bool:
        return bool(self.ui.debug_enabled_checkbox.isChecked())

    def set_sharing_dir(self, directory: str):
        self.ui.sharing_dir_edit.setText(directory or "")

    def get_sharing_dir(self) -> str:
        return self.ui.sharing_dir_edit.text().strip()