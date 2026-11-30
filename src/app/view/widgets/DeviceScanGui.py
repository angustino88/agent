# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'DeviceScanGui.ui'
##
## Created by: Qt User Interface Compiler version 6.12.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
    QPushButton, QSizePolicy, QSpacerItem, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_DeviceScanDialog(object):
    def setupUi(self, DeviceScanDialog):
        if not DeviceScanDialog.objectName():
            DeviceScanDialog.setObjectName(u"DeviceScanDialog")
        DeviceScanDialog.resize(920, 560)
        DeviceScanDialog.setMinimumSize(QSize(760, 440))
        icon = QIcon()
        icon.addFile(u":/icons/search.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        DeviceScanDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(DeviceScanDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.header_row = QHBoxLayout()
        self.header_row.setObjectName(u"header_row")
        self.title_label = QLabel(DeviceScanDialog)
        self.title_label.setObjectName(u"title_label")

        self.header_row.addWidget(self.title_label)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_row.addItem(self.header_spacer)

        self.summary_badge = QFrame(DeviceScanDialog)
        self.summary_badge.setObjectName(u"summary_badge")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.summary_badge.sizePolicy().hasHeightForWidth())
        self.summary_badge.setSizePolicy(sizePolicy)
        self.summary_badge_layout = QHBoxLayout(self.summary_badge)
        self.summary_badge_layout.setSpacing(7)
        self.summary_badge_layout.setObjectName(u"summary_badge_layout")
        self.summary_badge_layout.setContentsMargins(10, 4, 11, 4)
        self.summary_dot = QLabel(self.summary_badge)
        self.summary_dot.setObjectName(u"summary_dot")

        self.summary_badge_layout.addWidget(self.summary_dot)

        self.summary_pill = QLabel(self.summary_badge)
        self.summary_pill.setObjectName(u"summary_pill")

        self.summary_badge_layout.addWidget(self.summary_pill)


        self.header_row.addWidget(self.summary_badge)


        self.root_layout.addLayout(self.header_row)

        self.main_splitter = QSplitter(DeviceScanDialog)
        self.main_splitter.setObjectName(u"main_splitter")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(1)
        sizePolicy1.setHeightForWidth(self.main_splitter.sizePolicy().hasHeightForWidth())
        self.main_splitter.setSizePolicy(sizePolicy1)
        self.main_splitter.setOrientation(Qt.Orientation.Horizontal)
        self.expected_card = QFrame(self.main_splitter)
        self.expected_card.setObjectName(u"expected_card")
        self.left_layout = QVBoxLayout(self.expected_card)
        self.left_layout.setSpacing(10)
        self.left_layout.setObjectName(u"left_layout")
        self.left_layout.setContentsMargins(14, 14, 14, 14)
        self.expected_heading = QLabel(self.expected_card)
        self.expected_heading.setObjectName(u"expected_heading")

        self.left_layout.addWidget(self.expected_heading)

        self.device_table = QTableWidget(self.expected_card)
        if (self.device_table.columnCount() < 3):
            self.device_table.setColumnCount(3)
        __qtablewidgetitem = QTableWidgetItem()
        self.device_table.setHorizontalHeaderItem(0, __qtablewidgetitem)
        __qtablewidgetitem1 = QTableWidgetItem()
        self.device_table.setHorizontalHeaderItem(1, __qtablewidgetitem1)
        __qtablewidgetitem2 = QTableWidgetItem()
        self.device_table.setHorizontalHeaderItem(2, __qtablewidgetitem2)
        self.device_table.setObjectName(u"device_table")
        self.device_table.setAlternatingRowColors(True)
        self.device_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.device_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.device_table.setShowGrid(True)
        self.device_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.device_table.setRowCount(0)
        self.device_table.setColumnCount(3)

        self.left_layout.addWidget(self.device_table)

        self.table_hint_label = QLabel(self.expected_card)
        self.table_hint_label.setObjectName(u"table_hint_label")

        self.left_layout.addWidget(self.table_hint_label)

        self.left_btn_row = QHBoxLayout()
        self.left_btn_row.setSpacing(8)
        self.left_btn_row.setObjectName(u"left_btn_row")
        self.refresh_btn = QPushButton(self.expected_card)
        self.refresh_btn.setObjectName(u"refresh_btn")
        self.refresh_btn.setAutoDefault(False)

        self.left_btn_row.addWidget(self.refresh_btn)

        self.left_btn_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.left_btn_row.addItem(self.left_btn_spacer)

        self.push_btn = QPushButton(self.expected_card)
        self.push_btn.setObjectName(u"push_btn")
        self.push_btn.setAutoDefault(False)

        self.left_btn_row.addWidget(self.push_btn)


        self.left_layout.addLayout(self.left_btn_row)

        self.main_splitter.addWidget(self.expected_card)
        self.live_card = QFrame(self.main_splitter)
        self.live_card.setObjectName(u"live_card")
        self.right_layout = QVBoxLayout(self.live_card)
        self.right_layout.setSpacing(10)
        self.right_layout.setObjectName(u"right_layout")
        self.right_layout.setContentsMargins(14, 14, 14, 14)
        self.live_heading = QLabel(self.live_card)
        self.live_heading.setObjectName(u"live_heading")

        self.right_layout.addWidget(self.live_heading)

        self.console_output = QPlainTextEdit(self.live_card)
        self.console_output.setObjectName(u"console_output")
        self.console_output.setReadOnly(True)

        self.right_layout.addWidget(self.console_output)

        self.right_btn_row = QHBoxLayout()
        self.right_btn_row.setSpacing(8)
        self.right_btn_row.setObjectName(u"right_btn_row")
        self.clear_log_btn = QPushButton(self.live_card)
        self.clear_log_btn.setObjectName(u"clear_log_btn")
        self.clear_log_btn.setAutoDefault(False)

        self.right_btn_row.addWidget(self.clear_log_btn)

        self.copy_log_btn = QPushButton(self.live_card)
        self.copy_log_btn.setObjectName(u"copy_log_btn")
        self.copy_log_btn.setAutoDefault(False)

        self.right_btn_row.addWidget(self.copy_log_btn)

        self.right_btn_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.right_btn_row.addItem(self.right_btn_spacer)

        self.scan_btn = QPushButton(self.live_card)
        self.scan_btn.setObjectName(u"scan_btn")
        self.scan_btn.setCheckable(True)
        self.scan_btn.setAutoDefault(False)

        self.right_btn_row.addWidget(self.scan_btn)


        self.right_layout.addLayout(self.right_btn_row)

        self.main_splitter.addWidget(self.live_card)

        self.root_layout.addWidget(self.main_splitter)

        self.footer_row = QHBoxLayout()
        self.footer_row.setObjectName(u"footer_row")
        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_row.addItem(self.footer_spacer)

        self.close_btn = QPushButton(DeviceScanDialog)
        self.close_btn.setObjectName(u"close_btn")
        self.close_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.close_btn)


        self.root_layout.addLayout(self.footer_row)

        self.root_layout.setStretch(1, 1)
        QWidget.setTabOrder(self.device_table, self.refresh_btn)
        QWidget.setTabOrder(self.refresh_btn, self.push_btn)
        QWidget.setTabOrder(self.push_btn, self.scan_btn)
        QWidget.setTabOrder(self.scan_btn, self.copy_log_btn)
        QWidget.setTabOrder(self.copy_log_btn, self.clear_log_btn)
        QWidget.setTabOrder(self.clear_log_btn, self.close_btn)

        self.retranslateUi(DeviceScanDialog)

        QMetaObject.connectSlotsByName(DeviceScanDialog)
    # setupUi

    def retranslateUi(self, DeviceScanDialog):
        DeviceScanDialog.setWindowTitle(QCoreApplication.translate("DeviceScanDialog", u"Device Monitor", None))
        self.title_label.setText(QCoreApplication.translate("DeviceScanDialog", u"Device Monitor", None))
        self.title_label.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"dialog-title", None))
        self.summary_badge.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"inline-badge", None))
        self.summary_dot.setText("")
        self.summary_dot.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"status-dot", None))
        self.summary_dot.setProperty(u"state", QCoreApplication.translate("DeviceScanDialog", u"idle", None))
        self.summary_pill.setText(QCoreApplication.translate("DeviceScanDialog", u"0 / 0 connected", None))
        self.summary_pill.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"badge-text", None))
        self.expected_card.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"card", None))
        self.expected_heading.setText(QCoreApplication.translate("DeviceScanDialog", u"Expected Devices", None))
        self.expected_heading.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"section-eyebrow", None))
        ___qtablewidgetitem = self.device_table.horizontalHeaderItem(0)
        ___qtablewidgetitem.setText(QCoreApplication.translate("DeviceScanDialog", u"Device Name", None))
        ___qtablewidgetitem1 = self.device_table.horizontalHeaderItem(1)
        ___qtablewidgetitem1.setText(QCoreApplication.translate("DeviceScanDialog", u"PnP ID", None))
        ___qtablewidgetitem2 = self.device_table.horizontalHeaderItem(2)
        ___qtablewidgetitem2.setText(QCoreApplication.translate("DeviceScanDialog", u"Status", None))
        self.table_hint_label.setText(QCoreApplication.translate("DeviceScanDialog", u"Double-click row to copy PnP ID", None))
        self.table_hint_label.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"hint", None))
        self.refresh_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Refresh", None))
        self.refresh_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"secondary", None))
        self.push_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Push Discovery", None))
        self.push_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"primary", None))
        self.live_card.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"card", None))
        self.live_heading.setText(QCoreApplication.translate("DeviceScanDialog", u"Live USB Event Log", None))
        self.live_heading.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"section-eyebrow", None))
        self.console_output.setPlaceholderText(QCoreApplication.translate("DeviceScanDialog", u"Start live scan to capture USB plug/unplug events...", None))
        self.console_output.setProperty(u"role", QCoreApplication.translate("DeviceScanDialog", u"console", None))
        self.clear_log_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Clear", None))
        self.clear_log_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"compact", None))
        self.copy_log_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Copy Log", None))
        self.copy_log_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"compact", None))
        self.scan_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Start Live Scan", None))
        self.scan_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"secondary", None))
        self.close_btn.setText(QCoreApplication.translate("DeviceScanDialog", u"Close", None))
        self.close_btn.setProperty(u"variant", QCoreApplication.translate("DeviceScanDialog", u"secondary", None))
    # retranslateUi

