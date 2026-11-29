from PySide6.QtWidgets import QApplication, QMessageBox

from src.app.view.ui_dispatch import UiDispatcher
from src.mvc.base_controller import BaseController
from src.utils.systray import SystemTray


class SystrayCtrl(BaseController):
    def __init__(self):
        super().__init__()
        self._initialized = False
        self._systray = None
        self._ui = None

    def init(self):
        if self._initialized:
            return self

        self._app_config = self.model.config_model.app_config
        self._main_window_view = self.view.main_window_view
        self._session_info_view = self.view.session_info_view
        self._ui = UiDispatcher(self._main_window_view)

        if self._app_config.SYS_TRAY_ENABLED:
            self._systray = SystemTray()
            self._systray.set_tooltip(self._app_config.APP_DISPLAY_NAME)
            self._systray.set_icon(self._app_config.APP_ICON)
            self._systray.add_menu_action(f"Open {self._app_config.APP_DISPLAY_NAME}", self._on_systray_activated)
            self._systray.add_menu_action("Session Info", self._open_session_info)
            self._systray.add_menu_action("Quit", self._quit_application)
            self._systray.add_icon_action(
                SystemTray.IconActivateReason.TRIGGER,
                self._on_systray_activated,
            )
            self._systray.add_icon_action(
                SystemTray.IconActivateReason.DOUBLE_CLICK,
                self._on_systray_activated,
            )
            self._systray.start()

        if hasattr(self._main_window_view.ui, "quit_action"):
            self._main_window_view.ui.quit_action.triggered.connect(self._quit_application)

        self.bus_subscribe("systray:destroy", lambda _: self._ui.invoke(self.destroy))
        self._initialized = True
        return self

    def teardown(self):
        self.destroy()
        super().teardown()

    def _on_systray_activated(self):
        self._main_window_view.restore_and_focus_window()

    def _open_session_info(self):
        self._session_info_view.show_dialog()

    def _quit_application(self):
        self._main_window_view.restore_and_focus_window()
        reply = QMessageBox.question(
            self._main_window_view,
            "Quit Lab Mango",
            "Are you sure you want to quit the Lab Mango agent?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.destroy()
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def destroy(self):
        if self._systray and self._systray.tray:
            self._systray.tray.setVisible(False)
            self._systray.tray.deleteLater()
            self._systray = None