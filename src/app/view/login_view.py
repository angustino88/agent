import contextlib
from time import monotonic

try:
    import keyboard
except ImportError:
    keyboard = None

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from src.app.theme import Theme
from src.app.view.widgets.BlankWindowGui import Ui_BlankDialog
from src.app.view.widgets.LoginGui import Ui_LoginDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


class BlankWindow(QDialog):
    def __init__(self, dark_qss: str = ""):
        super().__init__()
        self.ui = Ui_BlankDialog()
        self.ui.setupUi(self)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
        )
        if dark_qss:
            self.setStyleSheet(dark_qss)

    def show_screen(self, screen):
        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.raise_()

    def close_screen(self):
        self.close()

    def keyPressEvent(self, event):
        event.ignore()


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class LoginView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_LoginDialog()
        self.ui.setupUi(self)
        self._hotkey_disabled = False
        self._blank_screens: list[BlankWindow] = []
        self._suspended_windows: list = []
        self._dark_qss: str = ""
        # Emergency escape pattern: double-click -> long-press (>=600ms) within 2.5s window.
        self._pattern_state = 0
        self._press_start_time = None
        self._bypass_consumed = False
        self._pattern_timer = QTimer(self)
        self._pattern_timer.setSingleShot(True)
        self._pattern_timer.setInterval(2500)
        self._pattern_timer.timeout.connect(self._reset_secret_pattern)
        self.ui.icon_btn.clicked.connect(self._on_icon_btn_clicked)
        self.ui.icon_btn.pressed.connect(self._on_icon_btn_pressed)
        self.ui.icon_btn.released.connect(self._on_icon_btn_released)
        self.ui.error_label.hide()

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._app_config_dynamic = self.model.config_model.app_config_dynamic
        self._logger = self.model.logging_model.system_logger
        self._ui_init()

    def _ui_init(self):
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
        )
        self.ui.icon_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._dark_qss = Theme.load_qss("login_dark", asset_dir=self._app_config.ASSET_DIR)
        self.setStyleSheet(self._dark_qss)
        self.ui.login_input_edit.textChanged.connect(lambda _: self.set_error(""))

    def _disable_hotkey(self, disabled: bool) -> None:
        if keyboard is None or self._app_config_dynamic.app_debug_enabled:
            return
        with contextlib.suppress(Exception):
            if disabled:
                keyboard.block_key("esc")
                keyboard.block_key("alt")
                keyboard.block_key("windows")
                self._hotkey_disabled = True
            elif self._hotkey_disabled:
                keyboard.unblock_key("esc")
                keyboard.unblock_key("alt")
                keyboard.unblock_key("windows")
                self._hotkey_disabled = False

    def _suspend_all_windows(self) -> None:
        self._suspended_windows = []
        for widget in QApplication.topLevelWidgets():
            if widget is self or widget in self._blank_screens:
                continue
            try:
                if widget.isVisible():
                    widget.hide()
                    self._suspended_windows.append(widget)
            except Exception as e:
                self._logger.warning(f"[LoginView] Failed to suspend {widget}: {e}")

    def _restore_suspended_windows(self) -> None:
        for widget in self._suspended_windows:
            with contextlib.suppress(Exception):
                widget.show()
        self._suspended_windows.clear()

    def _close_blank_screens(self) -> None:
        for blank in self._blank_screens:
            with contextlib.suppress(Exception):
                blank.close_screen()
        self._blank_screens.clear()

    def show_screen(self) -> None:
        self._bypass_consumed = False
        self._reset_secret_pattern()
        self._close_blank_screens()
        self._suspend_all_windows()
        self._disable_hotkey(True)
        self.clear_login_input()
        self.set_error("")
        self.set_busy(False)

        screens = QApplication.screens()
        primary = QApplication.primaryScreen() or (screens[0] if screens else None)
        if primary is not None:
            self.setGeometry(primary.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.ui.login_input_edit.setFocus()

        for screen in screens:
            if screen is primary:
                continue
            blank = BlankWindow(self._dark_qss)
            blank.show_screen(screen)
            self._blank_screens.append(blank)

    def close_screen(self) -> None:
        self._reset_secret_pattern()
        self._disable_hotkey(False)
        self._close_blank_screens()
        self.hide()
        self._restore_suspended_windows()

    def set_error(self, message: str) -> None:
        text = (message or "").strip()
        self.ui.error_label.setText(text)
        self.ui.error_label.setVisible(bool(text))

    def set_busy(self, busy: bool, text: str = "Login") -> None:
        self.ui.login_input_edit.setEnabled(not busy)
        self.ui.login_btn.setEnabled(not busy)
        self.ui.cancel_btn.setEnabled(not busy)
        self.ui.login_btn.setText(text if busy else "Login")
        if busy:
            QApplication.processEvents()

    def get_login_input(self) -> str:
        return self.ui.login_input_edit.text().strip()

    def clear_login_input(self) -> None:
        self.ui.login_input_edit.setText("")

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.ui.login_btn.click()
        else:
            event.ignore()

    def _on_icon_btn_clicked(self) -> None:
        if self._bypass_consumed:
            self._bypass_consumed = False
            return
        if self._pattern_state == 0:
            self._pattern_state = 1
            self._pattern_timer.start()
            return
        if self._pattern_state == 1:
            self._pattern_state = 2
            self._pattern_timer.start()
            return
        self._reset_secret_pattern()

    def _on_icon_btn_pressed(self) -> None:
        if self._pattern_state == 2:
            self._press_start_time = monotonic()
            # Stop expiry timer while holding so holding longer than 2.5s still succeeds.
            with contextlib.suppress(Exception):
                self._pattern_timer.stop()

    def _on_icon_btn_released(self) -> None:
        if self._press_start_time is None:
            return
        held = monotonic() - self._press_start_time
        self._press_start_time = None
        if self._pattern_state == 2 and held >= 0.6:
            self._reset_secret_pattern()
            self._bypass_consumed = True
            logger = getattr(self, "_logger", None)
            if logger is not None:
                with contextlib.suppress(Exception):
                    logger.warning("[LoginView] Secret icon bypass triggered")
            self.close_screen()
        else:
            self._reset_secret_pattern()

    def _reset_secret_pattern(self) -> None:
        self._pattern_state = 0
        self._press_start_time = None
        with contextlib.suppress(Exception):
            self._pattern_timer.stop()