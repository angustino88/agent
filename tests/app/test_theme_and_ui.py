"""Headless Qt checks for the unified Theme, UiDispatcher, and all generated *Gui.py layouts."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))  # generated widgets import qt_embedded

from src.app.theme import Theme  # noqa: E402
from src.app.view.ui_dispatch import UiDispatcher  # noqa: E402
from src.app.view.widgets.AppInfoGui import Ui_AppInfoDialog  # noqa: E402
from src.app.view.widgets.AppUpdateGui import Ui_AppUpdateDialog  # noqa: E402
from src.app.view.widgets.BlankWindowGui import Ui_BlankDialog  # noqa: E402
from src.app.view.widgets.BookingUpdateGui import Ui_BookingUpdateDialog  # noqa: E402
from src.app.view.widgets.DeviceScanGui import Ui_DeviceScanDialog  # noqa: E402
from src.app.view.widgets.HealthInfoGui import Ui_HealthInfoDialog  # noqa: E402
from src.app.view.widgets.LoginGui import Ui_LoginDialog  # noqa: E402
from src.app.view.widgets.MainWindowGui import Ui_MainWindow  # noqa: E402
from src.app.view.widgets.ServerConfigGui import Ui_ServerConfigDialog  # noqa: E402
from src.app.view.widgets.SessionInfoGui import Ui_SessionInfoDialog  # noqa: E402
from src.app.view.widgets.SettingsGui import Ui_SettingsDialog  # noqa: E402
from src.app.view.widgets.TempLoginGui import Ui_TempLoginDialog  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_theme_resolves_all_tokens_for_light_and_login_dark(qapp):
    assets_dir = REPO_ROOT / "assets"
    Theme.apply(qapp, asset_dir=assets_dir)
    light_qss = qapp.styleSheet()
    assert light_qss
    assert not re.search(r"@[a-zA-Z_][a-zA-Z0-9_]*", light_qss)

    dark_qss = Theme.load_qss("login_dark", asset_dir=assets_dir)
    assert dark_qss
    assert not re.search(r"@[a-zA-Z_][a-zA-Z0-9_]*", dark_qss)


def test_all_generated_gui_classes_instantiate_cleanly(qapp):
    # MainWindow
    mw = QtWidgets.QMainWindow()
    mw_ui = Ui_MainWindow()
    mw_ui.setupUi(mw)
    assert all(
        hasattr(mw_ui, name)
        for name in (
            "backend_status_dot",
            "backend_status_label",
            "session_status_dot",
            "session_status_label",
            "version_label",
            "computer_name_edit",
            "computer_ip_edit",
            "session_info_btn",
            "device_monitor_btn",
            "health_check_btn",
            "settings_btn",
            "server_config_btn",
            "log_check_btn",
        )
    )

    # Login overlay
    login = QtWidgets.QDialog()
    login_ui = Ui_LoginDialog()
    login_ui.setupUi(login)
    assert hasattr(login_ui, "login_input_edit")
    assert hasattr(login_ui, "error_label")

    # Temporary OTP login dialog — verify spelling fix
    temp_login = QtWidgets.QDialog()
    temp_ui = Ui_TempLoginDialog()
    temp_ui.setupUi(temp_login)
    assert "Verfication" not in temp_ui.label_1.text()
    assert "Verification" in temp_ui.label_1.text()
    assert "Verification" in temp_login.windowTitle()

    # Device scan — push_btn must be enabled (not disabled)
    device_scan = QtWidgets.QDialog()
    scan_ui = Ui_DeviceScanDialog()
    scan_ui.setupUi(device_scan)
    assert scan_ui.push_btn.isEnabled()

    # Server config — OTP master code must be password-masked
    server_cfg = QtWidgets.QDialog()
    cfg_ui = Ui_ServerConfigDialog()
    cfg_ui.setupUi(server_cfg)
    assert cfg_ui.otp_master_code_edit.echoMode() == QtWidgets.QLineEdit.EchoMode.Password
    assert hasattr(cfg_ui, "enrollment_pill")

    # Remaining dialogs
    for ui_cls in (
        Ui_SessionInfoDialog,
        Ui_BookingUpdateDialog,
        Ui_HealthInfoDialog,
        Ui_SettingsDialog,
        Ui_AppInfoDialog,
        Ui_AppUpdateDialog,
        Ui_BlankDialog,
    ):
        dlg = QtWidgets.QDialog()
        ui = ui_cls()
        ui.setupUi(dlg)
        assert dlg.layout() is not None


def test_theme_uses_windows_safe_bold_typography_and_sets_app_font(qapp):
    assets_dir = REPO_ROOT / "assets"
    Theme.apply(qapp, asset_dir=assets_dir)
    assert qapp.font().pointSize() == 10

    light_qss = qapp.styleSheet()
    dark_qss = Theme.load_qss("login_dark", asset_dir=assets_dir)

    # Numeric 500/600 weights collapse to Regular on Windows Segoe UI in Qt QSS;
    # use explicit `normal` vs `bold` for predictable hierarchy.
    assert not re.search(r"font-weight:\s*(500|600)\b", light_qss)
    assert not re.search(r"font-weight:\s*(500|600)\b", dark_qss)
    # Login page keeps bold title, input, and buttons
    assert "QDialog#LoginDialog QPushButton" in dark_qss
    assert 'QLabel[role="login-title"]' in dark_qss
    # Light theme reserves bold for headings & primary actions, keeping secondary UI normal
    assert "font-weight: normal;" in light_qss
    assert "font-weight: bold;" in light_qss


def test_login_view_mango_icon_bypass_works_without_debug_mode(qapp, monkeypatch):
    from types import SimpleNamespace

    from src.app.view import login_view as login_view_mod

    view = login_view_mod.LoginView()
    view._app_config_dynamic = SimpleNamespace(app_debug_enabled=False)
    closed = []
    view.close_screen = lambda: closed.append(True)

    now = [10.0]
    monkeypatch.setattr(login_view_mod, "monotonic", lambda: now[0])

    # Too short hold (< 0.6s) must not trigger bypass
    view._on_icon_btn_clicked()
    view._on_icon_btn_clicked()
    view._on_icon_btn_pressed()
    now[0] += 0.2
    view._on_icon_btn_released()
    assert not closed
    assert view._pattern_state == 0

    # Double-click -> long-press (>= 0.6s, even > 2.5s) triggers bypass in production
    view._on_icon_btn_clicked()
    view._on_icon_btn_clicked()
    view._on_icon_btn_pressed()
    assert not view._pattern_timer.isActive()
    now[0] += 3.0
    view._on_icon_btn_released()
    assert closed == [True]
    # Trailing Qt clicked signal right after release is swallowed cleanly
    view._on_icon_btn_clicked()
    assert view._pattern_state == 0


def test_ui_dispatcher_invokes_callback(qapp):
    dispatcher = UiDispatcher()
    results = []
    dispatcher.invoke(lambda: results.append("ran"))
    qapp.processEvents()
    assert results == ["ran"]


def test_main_window_has_no_quit_action_and_close_event_always_hides_to_tray(qapp):
    from types import SimpleNamespace

    from PySide6.QtGui import QCloseEvent

    from src.app.view.main_window_view import MainWindowView

    window = MainWindowView()
    window._view = SimpleNamespace(logger=None)
    assert not hasattr(window.ui, "quit_action")
    assert not hasattr(window.ui, "menuFile")
    all_action_texts = [
        act.text().strip().lower() for menu in window.menuBar().findChildren(QtWidgets.QMenu) for act in menu.actions()
    ]
    assert not any(label in ("quit", "exit") for label in all_action_texts)

    window.show()
    qapp.processEvents()
    assert window.isVisible()

    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted()
    assert not window.isVisible()


def test_systray_controller_has_no_quit_or_exit_menu_action(qapp, monkeypatch):
    from types import SimpleNamespace

    from src.app.controller.systray import systray_ctrl as systray_mod
    from src.app.view.main_window_view import MainWindowView

    added_labels: list[str] = []

    class _FakeTray:
        IconActivateReason = systray_mod.SystemTray.IconActivateReason

        def __init__(self):
            self.tray = None

        def set_tooltip(self, _tooltip):
            pass

        def set_icon(self, _icon):
            pass

        def add_menu_action(self, label, _callback):
            added_labels.append(label)

        def add_icon_action(self, _reason, _callback):
            pass

        def start(self):
            pass

    monkeypatch.setattr(systray_mod, "SystemTray", _FakeTray)

    window = MainWindowView()
    window._view = SimpleNamespace(logger=None)

    ctrl = systray_mod.SystrayCtrl()
    ctrl._model = SimpleNamespace(
        config_model=SimpleNamespace(
            app_config=SimpleNamespace(
                SYS_TRAY_ENABLED=True,
                APP_DISPLAY_NAME="Lab Mango",
                APP_ICON="",
            )
        )
    )
    ctrl._view = SimpleNamespace(
        main_window_view=window,
        session_info_view=SimpleNamespace(show_dialog=lambda: None),
    )
    ctrl.bus_subscribe = lambda _topic, _cb: None

    ctrl.init()
    assert added_labels == ["Open Lab Mango", "Session Info"]
    assert not any("quit" in label.lower() or "exit" in label.lower() for label in added_labels)
    assert not hasattr(ctrl, "_quit_application")


def test_app_starts_hidden_in_system_tray_by_default():
    from types import SimpleNamespace

    from src.main import _should_start_in_tray

    tray_on = SimpleNamespace(SYS_TRAY_ENABLED=True)
    tray_off = SimpleNamespace(SYS_TRAY_ENABLED=False)

    assert _should_start_in_tray(tray_on, ["LabMango.exe"]) is True
    assert _should_start_in_tray(tray_on, ["LabMango.exe", "--show"]) is False
    assert _should_start_in_tray(tray_off, ["LabMango.exe"]) is False
