from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from src.app.view.widgets.AppInfoGui import Ui_AppInfoDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class AppInfoView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_AppInfoDialog()
        self.ui.setupUi(self)
        self._app_config = None
        self._backend_model = None
        self._plain_details = ""
        self.ui.close_btn.clicked.connect(self.close)
        self.ui.copy_btn.clicked.connect(self._copy_details)

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._backend_model = self.model.backend_model
        self._ui_init()

    def _ui_init(self):
        self.ui.name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.ui.version_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.refresh_info()

    def refresh_info(self) -> None:
        if self._app_config is None:
            return
        self.ui.name_label.setText(f"{self._app_config.APP_DISPLAY_NAME} Agent")
        self.ui.version_label.setText(f"Version {self._app_config.APP_VERSION}")

        build_mode = "Development" if getattr(self._app_config, "IS_DEVELOPMENT", False) else "Production"
        commit = (getattr(self._app_config, "BUILD_COMMIT", "") or "-")[:12]
        branch = str(getattr(self._app_config, "BUILD_BRANCH", "") or "-")
        build_date = str(getattr(self._app_config, "BUILD_DATE", "") or "-")
        identity = self._backend_model.identity if self._backend_model else None
        agent_uid = identity.agent_uid if identity else "Not enrolled"
        year = datetime.now().strftime("%Y")

        self.ui.build_mode_value.setText(build_mode)
        self.ui.build_date_value.setText(build_date)
        self.ui.git_branch_value.setText(branch)
        self.ui.git_commit_value.setText(commit)
        self.ui.agent_uid_value.setText(agent_uid)
        self.ui.copyright_label.setText(f"© {year} Lab Mango. All rights reserved.")

        rows = [
            ("Build Mode", build_mode),
            ("Build Date", build_date),
            ("Git Branch", branch),
            ("Git Commit", commit),
            ("Agent UID", agent_uid),
        ]
        self._plain_details = "\n".join(
            [f"{self._app_config.APP_DISPLAY_NAME} Agent v{self._app_config.APP_VERSION}"]
            + [f"{k}: {v}" for k, v in rows]
        )

    def _copy_details(self) -> None:
        if not self._plain_details:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._plain_details)
            self.ui.copy_btn.setText("Copied")
            QTimer.singleShot(1500, lambda: self.ui.copy_btn.setText("Copy Details"))
