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


def test_ui_dispatcher_invokes_callback(qapp):
    dispatcher = UiDispatcher()
    results = []
    dispatcher.invoke(lambda: results.append("ran"))
    qapp.processEvents()
    assert results == ["ran"]
