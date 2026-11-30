from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QDialog, QHeaderView, QMessageBox, QTableWidgetItem

from src.app.theme import tokens
from src.app.view.widgets.DeviceScanGui import Ui_DeviceScanDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class DeviceScanView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_DeviceScanDialog()
        self.ui.setupUi(self)
        self._scan_active = False
        self._configure_widgets()

    def init(self):
        self._app_config = self.model.config_model.app_config
        self._ui_init()

    def _configure_widgets(self):
        table = self.ui.device_table
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.setColumnWidth(0, 160)
        table.verticalHeader().setVisible(False)
        table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self.ui.main_splitter.setStretchFactor(0, 3)
        self.ui.main_splitter.setStretchFactor(1, 2)
        self.ui.clear_log_btn.clicked.connect(self.clear_console_log)
        self.ui.copy_log_btn.clicked.connect(self._copy_log)
        for w in (
            self.ui.expected_card,
            self.ui.live_card,
            self.ui.expected_heading,
            self.ui.live_heading,
            self.ui.table_hint_label,
            self.ui.push_btn,
            self.ui.scan_btn,
            self.ui.refresh_btn,
            self.ui.clear_log_btn,
            self.ui.copy_log_btn,
            self.ui.close_btn,
            self.ui.console_output,
        ):
            _repolish(w)

    def _ui_init(self):
        self.set_scan_inactive()

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        item = self.ui.device_table.item(row, 1)
        if item is None:
            return
        pnp_id = item.text().strip()
        if not pnp_id or pnp_id.startswith("("):
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(pnp_id)
            self.ui.table_hint_label.setText(f"Copied PnP ID: {pnp_id}")
            QTimer.singleShot(
                2500,
                lambda: self.ui.table_hint_label.setText("Double-click row to copy PnP ID"),
            )

    def _copy_log(self) -> None:
        text = self.ui.console_output.toPlainText()
        if not text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.ui.copy_log_btn.setText("Copied")
            QTimer.singleShot(1500, lambda: self.ui.copy_log_btn.setText("Copy Log"))

    def set_scan_active(self):
        self._scan_active = True
        self.ui.scan_btn.setText("Stop Live Scan")
        self.ui.scan_btn.setEnabled(True)
        self.ui.scan_btn.setProperty("variant", "danger-outline")
        _repolish(self.ui.scan_btn)

    def set_scan_inactive(self):
        self._scan_active = False
        self.ui.scan_btn.setText("Start Live Scan")
        self.ui.scan_btn.setEnabled(True)
        self.ui.scan_btn.setProperty("variant", "secondary")
        _repolish(self.ui.scan_btn)

    def console(self, text: str):
        self.ui.console_output.appendPlainText(text)

    def clear_console_log(self):
        self.ui.console_output.clear()

    def update_device_table(self, dev_list):
        table = self.ui.device_table
        table.clearContents()
        table.setRowCount(len(dev_list))

        connected_count = 0
        mono_font = QFont("Consolas", 9)
        mono_font.setStyleHint(QFont.StyleHint.Monospace)
        status_font = QFont()
        status_font.setBold(True)

        for row, dev in enumerate(dev_list):
            name, dev_id, is_connected = dev
            if is_connected:
                connected_count += 1

            name_item = QTableWidgetItem(str(name))
            table.setItem(row, 0, name_item)

            id_item = QTableWidgetItem(str(dev_id))
            id_item.setFont(mono_font)
            id_item.setToolTip(str(dev_id))
            table.setItem(row, 1, id_item)

            status_text = "Connected" if is_connected else "Offline"
            status_item = QTableWidgetItem(status_text)
            status_item.setFont(status_font)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item.setForeground(QColor(tokens.STATUS_OK if is_connected else tokens.STATUS_ERROR))
            table.setItem(row, 2, status_item)

        total = len(dev_list)
        self.ui.summary_pill.setText(f"{connected_count} / {total} connected")
        dot = self.ui.summary_dot
        if total == 0:
            dot.setProperty("state", "idle")
        elif connected_count == total:
            dot.setProperty("state", "ok")
        elif connected_count == 0:
            dot.setProperty("state", "error")
        else:
            dot.setProperty("state", "warn")
        _repolish(dot)

    def closeEvent(self, event):
        if self._scan_active:
            QMessageBox.warning(
                self,
                "Live Scan Active",
                "Please stop the live USB scan before closing this window.",
                QMessageBox.StandardButton.Ok,
            )
            event.ignore()
        else:
            event.accept()