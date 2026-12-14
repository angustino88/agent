# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'MainWindowGui.ui'
##
## Created by: Qt User Interface Compiler version 6.11.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QAction, QBrush, QColor, QConicalGradient,
    QCursor, QFont, QFontDatabase, QGradient,
    QIcon, QImage, QKeySequence, QLinearGradient,
    QPainter, QPalette, QPixmap, QRadialGradient,
    QTransform)
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMenu,
    QMenuBar, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.resize(580, 410)
        MainWindow.setMinimumSize(QSize(540, 390))
        icon = QIcon()
        icon.addFile(u":/icons/mango.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        MainWindow.setWindowIcon(icon)
        MainWindow.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.check_update_action = QAction(MainWindow)
        self.check_update_action.setObjectName(u"check_update_action")
        self.about_app_action = QAction(MainWindow)
        self.about_app_action.setObjectName(u"about_app_action")
        self.user_manual_action = QAction(MainWindow)
        self.user_manual_action.setObjectName(u"user_manual_action")
        self.centralwidget = QWidget(MainWindow)
        self.centralwidget.setObjectName(u"centralwidget")
        self.outer_layout = QVBoxLayout(self.centralwidget)
        self.outer_layout.setSpacing(0)
        self.outer_layout.setObjectName(u"outer_layout")
        self.outer_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout = QVBoxLayout()
        self.content_layout.setSpacing(14)
        self.content_layout.setObjectName(u"content_layout")
        self.content_layout.setContentsMargins(18, 16, 18, 16)
        self.workstation_card = QFrame(self.centralwidget)
        self.workstation_card.setObjectName(u"workstation_card")
        self.workstation_card.setFrameShape(QFrame.Shape.StyledPanel)
        self.card_layout = QVBoxLayout(self.workstation_card)
        self.card_layout.setSpacing(12)
        self.card_layout.setObjectName(u"card_layout")
        self.card_layout.setContentsMargins(16, 14, 16, 14)
        self.header_row = QHBoxLayout()
        self.header_row.setSpacing(12)
        self.header_row.setObjectName(u"header_row")
        self.device_icon_label = QLabel(self.workstation_card)
        self.device_icon_label.setObjectName(u"device_icon_label")
        self.device_icon_label.setMinimumSize(QSize(38, 38))
        self.device_icon_label.setMaximumSize(QSize(38, 38))
        self.device_icon_label.setPixmap(QPixmap(u":/icons/computer.svg"))
        self.device_icon_label.setScaledContents(True)
        self.device_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.header_row.addWidget(self.device_icon_label)

        self.workstation_title_label = QLabel(self.workstation_card)
        self.workstation_title_label.setObjectName(u"workstation_title_label")

        self.header_row.addWidget(self.workstation_title_label)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_row.addItem(self.header_spacer)

        self.session_badge = QFrame(self.workstation_card)
        self.session_badge.setObjectName(u"session_badge")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.session_badge.sizePolicy().hasHeightForWidth())
        self.session_badge.setSizePolicy(sizePolicy)
        self.session_badge_layout = QHBoxLayout(self.session_badge)
        self.session_badge_layout.setSpacing(7)
        self.session_badge_layout.setObjectName(u"session_badge_layout")
        self.session_badge_layout.setContentsMargins(10, 4, 11, 4)
        self.session_status_dot = QLabel(self.session_badge)
        self.session_status_dot.setObjectName(u"session_status_dot")

        self.session_badge_layout.addWidget(self.session_status_dot)

        self.session_status_label = QLabel(self.session_badge)
        self.session_status_label.setObjectName(u"session_status_label")

        self.session_badge_layout.addWidget(self.session_status_label)


        self.header_row.addWidget(self.session_badge)


        self.card_layout.addLayout(self.header_row)

        self.card_divider = QFrame(self.workstation_card)
        self.card_divider.setObjectName(u"card_divider")
        self.card_divider.setFrameShape(QFrame.Shape.HLine)

        self.card_layout.addWidget(self.card_divider)

        self.info_row = QHBoxLayout()
        self.info_row.setSpacing(16)
        self.info_row.setObjectName(u"info_row")
        self.host_col = QVBoxLayout()
        self.host_col.setSpacing(2)
        self.host_col.setObjectName(u"host_col")
        self.label = QLabel(self.workstation_card)
        self.label.setObjectName(u"label")

        self.host_col.addWidget(self.label)

        self.computer_name_edit = QLineEdit(self.workstation_card)
        self.computer_name_edit.setObjectName(u"computer_name_edit")
        self.computer_name_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.computer_name_edit.setReadOnly(True)

        self.host_col.addWidget(self.computer_name_edit)


        self.info_row.addLayout(self.host_col)

        self.info_v_divider = QFrame(self.workstation_card)
        self.info_v_divider.setObjectName(u"info_v_divider")
        self.info_v_divider.setFrameShape(QFrame.Shape.VLine)

        self.info_row.addWidget(self.info_v_divider)

        self.ip_col = QVBoxLayout()
        self.ip_col.setSpacing(2)
        self.ip_col.setObjectName(u"ip_col")
        self.label_2 = QLabel(self.workstation_card)
        self.label_2.setObjectName(u"label_2")

        self.ip_col.addWidget(self.label_2)

        self.computer_ip_edit = QLineEdit(self.workstation_card)
        self.computer_ip_edit.setObjectName(u"computer_ip_edit")
        self.computer_ip_edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.computer_ip_edit.setReadOnly(True)

        self.ip_col.addWidget(self.computer_ip_edit)


        self.info_row.addLayout(self.ip_col)


        self.card_layout.addLayout(self.info_row)


        self.content_layout.addWidget(self.workstation_card)

        self.tools_heading = QHBoxLayout()
        self.tools_heading.setObjectName(u"tools_heading")
        self.actions_eyebrow = QLabel(self.centralwidget)
        self.actions_eyebrow.setObjectName(u"actions_eyebrow")

        self.tools_heading.addWidget(self.actions_eyebrow)

        self.tools_heading_spacer = QSpacerItem(16, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.tools_heading.addItem(self.tools_heading_spacer)

        self.operator_access_hint = QLabel(self.centralwidget)
        self.operator_access_hint.setObjectName(u"operator_access_hint")

        self.tools_heading.addWidget(self.operator_access_hint)


        self.content_layout.addLayout(self.tools_heading)

        self.actions_grid = QGridLayout()
        self.actions_grid.setObjectName(u"actions_grid")
        self.actions_grid.setHorizontalSpacing(10)
        self.actions_grid.setVerticalSpacing(10)
        self.session_info_btn = QPushButton(self.centralwidget)
        self.session_info_btn.setObjectName(u"session_info_btn")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.session_info_btn.sizePolicy().hasHeightForWidth())
        self.session_info_btn.setSizePolicy(sizePolicy1)
        icon1 = QIcon()
        icon1.addFile(u":/icons/schedule.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.session_info_btn.setIcon(icon1)
        self.session_info_btn.setIconSize(QSize(22, 22))
        self.session_info_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.session_info_btn, 0, 0, 1, 1)

        self.health_check_btn = QPushButton(self.centralwidget)
        self.health_check_btn.setObjectName(u"health_check_btn")
        sizePolicy1.setHeightForWidth(self.health_check_btn.sizePolicy().hasHeightForWidth())
        self.health_check_btn.setSizePolicy(sizePolicy1)
        icon2 = QIcon()
        icon2.addFile(u":/icons/heart.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.health_check_btn.setIcon(icon2)
        self.health_check_btn.setIconSize(QSize(22, 22))
        self.health_check_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.health_check_btn, 0, 1, 1, 1)

        self.device_monitor_btn = QPushButton(self.centralwidget)
        self.device_monitor_btn.setObjectName(u"device_monitor_btn")
        sizePolicy1.setHeightForWidth(self.device_monitor_btn.sizePolicy().hasHeightForWidth())
        self.device_monitor_btn.setSizePolicy(sizePolicy1)
        icon3 = QIcon()
        icon3.addFile(u":/icons/search.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.device_monitor_btn.setIcon(icon3)
        self.device_monitor_btn.setIconSize(QSize(22, 22))
        self.device_monitor_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.device_monitor_btn, 0, 2, 1, 1)

        self.server_config_btn = QPushButton(self.centralwidget)
        self.server_config_btn.setObjectName(u"server_config_btn")
        sizePolicy1.setHeightForWidth(self.server_config_btn.sizePolicy().hasHeightForWidth())
        self.server_config_btn.setSizePolicy(sizePolicy1)
        icon4 = QIcon()
        icon4.addFile(u":/icons/server-security.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.server_config_btn.setIcon(icon4)
        self.server_config_btn.setIconSize(QSize(22, 22))
        self.server_config_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.server_config_btn, 1, 0, 1, 1)

        self.log_check_btn = QPushButton(self.centralwidget)
        self.log_check_btn.setObjectName(u"log_check_btn")
        sizePolicy1.setHeightForWidth(self.log_check_btn.sizePolicy().hasHeightForWidth())
        self.log_check_btn.setSizePolicy(sizePolicy1)
        icon5 = QIcon()
        icon5.addFile(u":/icons/log.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.log_check_btn.setIcon(icon5)
        self.log_check_btn.setIconSize(QSize(22, 22))
        self.log_check_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.log_check_btn, 1, 1, 1, 1)

        self.settings_btn = QPushButton(self.centralwidget)
        self.settings_btn.setObjectName(u"settings_btn")
        sizePolicy1.setHeightForWidth(self.settings_btn.sizePolicy().hasHeightForWidth())
        self.settings_btn.setSizePolicy(sizePolicy1)
        icon6 = QIcon()
        icon6.addFile(u":/icons/gear.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        self.settings_btn.setIcon(icon6)
        self.settings_btn.setIconSize(QSize(22, 22))
        self.settings_btn.setAutoDefault(False)

        self.actions_grid.addWidget(self.settings_btn, 1, 2, 1, 1)


        self.content_layout.addLayout(self.actions_grid)

        self.content_layout.setStretch(2, 1)

        self.outer_layout.addLayout(self.content_layout)

        self.footer_bar = QFrame(self.centralwidget)
        self.footer_bar.setObjectName(u"footer_bar")
        self.footer_layout = QHBoxLayout(self.footer_bar)
        self.footer_layout.setSpacing(8)
        self.footer_layout.setObjectName(u"footer_layout")
        self.footer_layout.setContentsMargins(18, 7, 18, 7)
        self.backend_caption = QLabel(self.footer_bar)
        self.backend_caption.setObjectName(u"backend_caption")

        self.footer_layout.addWidget(self.backend_caption)

        self.backend_status_dot = QLabel(self.footer_bar)
        self.backend_status_dot.setObjectName(u"backend_status_dot")

        self.footer_layout.addWidget(self.backend_status_dot)

        self.backend_status_label = QLabel(self.footer_bar)
        self.backend_status_label.setObjectName(u"backend_status_label")

        self.footer_layout.addWidget(self.backend_status_label)

        self.footer_spacer = QSpacerItem(40, 12, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_layout.addItem(self.footer_spacer)

        self.version_label = QLabel(self.footer_bar)
        self.version_label.setObjectName(u"version_label")

        self.footer_layout.addWidget(self.version_label)


        self.outer_layout.addWidget(self.footer_bar)

        MainWindow.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(MainWindow)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 580, 26))
        self.menuHelp = QMenu(self.menubar)
        self.menuHelp.setObjectName(u"menuHelp")
        MainWindow.setMenuBar(self.menubar)
#if QT_CONFIG(shortcut)
        self.label.setBuddy(self.computer_name_edit)
        self.label_2.setBuddy(self.computer_ip_edit)
#endif // QT_CONFIG(shortcut)
        QWidget.setTabOrder(self.session_info_btn, self.health_check_btn)
        QWidget.setTabOrder(self.health_check_btn, self.device_monitor_btn)
        QWidget.setTabOrder(self.device_monitor_btn, self.server_config_btn)
        QWidget.setTabOrder(self.server_config_btn, self.log_check_btn)
        QWidget.setTabOrder(self.log_check_btn, self.settings_btn)
        QWidget.setTabOrder(self.settings_btn, self.computer_name_edit)
        QWidget.setTabOrder(self.computer_name_edit, self.computer_ip_edit)

        self.menubar.addAction(self.menuHelp.menuAction())
        self.menuHelp.addAction(self.user_manual_action)
        self.menuHelp.addSeparator()
        self.menuHelp.addAction(self.check_update_action)
        self.menuHelp.addAction(self.about_app_action)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"Lab Mango Agent", None))
        self.check_update_action.setText(QCoreApplication.translate("MainWindow", u"Check for Updates...", None))
        self.about_app_action.setText(QCoreApplication.translate("MainWindow", u"About Lab Mango", None))
        self.user_manual_action.setText(QCoreApplication.translate("MainWindow", u"User Manual", None))
        self.workstation_card.setProperty(u"role", QCoreApplication.translate("MainWindow", u"card", None))
        self.workstation_title_label.setText(QCoreApplication.translate("MainWindow", u"Lab Workstation", None))
        self.workstation_title_label.setProperty(u"role", QCoreApplication.translate("MainWindow", u"dialog-title", None))
        self.session_badge.setProperty(u"role", QCoreApplication.translate("MainWindow", u"inline-badge", None))
        self.session_status_dot.setText("")
        self.session_status_dot.setProperty(u"role", QCoreApplication.translate("MainWindow", u"status-dot", None))
        self.session_status_dot.setProperty(u"state", QCoreApplication.translate("MainWindow", u"idle", None))
        self.session_status_label.setText(QCoreApplication.translate("MainWindow", u"Idle", None))
        self.session_status_label.setProperty(u"role", QCoreApplication.translate("MainWindow", u"badge-text", None))
        self.card_divider.setProperty(u"role", QCoreApplication.translate("MainWindow", u"divider", None))
        self.label.setText(QCoreApplication.translate("MainWindow", u"Hostname", None))
        self.label.setProperty(u"role", QCoreApplication.translate("MainWindow", u"caption", None))
        self.computer_name_edit.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.computer_name_edit.setProperty(u"role", QCoreApplication.translate("MainWindow", u"flat-field", None))
        self.info_v_divider.setProperty(u"role", QCoreApplication.translate("MainWindow", u"v-divider", None))
        self.label_2.setText(QCoreApplication.translate("MainWindow", u"IP Address", None))
        self.label_2.setProperty(u"role", QCoreApplication.translate("MainWindow", u"caption", None))
        self.computer_ip_edit.setText(QCoreApplication.translate("MainWindow", u"-", None))
        self.computer_ip_edit.setProperty(u"role", QCoreApplication.translate("MainWindow", u"flat-field", None))
        self.actions_eyebrow.setText(QCoreApplication.translate("MainWindow", u"Tools", None))
        self.actions_eyebrow.setProperty(u"role", QCoreApplication.translate("MainWindow", u"section-label", None))
        self.operator_access_hint.setText(QCoreApplication.translate("MainWindow", u"Disabled tools require operator access", None))
        self.operator_access_hint.setProperty(u"role", QCoreApplication.translate("MainWindow", u"caption", None))
#if QT_CONFIG(tooltip)
        self.session_info_btn.setToolTip(QCoreApplication.translate("MainWindow", u"View active session and booking details", None))
#endif // QT_CONFIG(tooltip)
        self.session_info_btn.setText(QCoreApplication.translate("MainWindow", u"  Session Info", None))
        self.session_info_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
#if QT_CONFIG(tooltip)
        self.health_check_btn.setToolTip(QCoreApplication.translate("MainWindow", u"Run connectivity, enrollment, and scheduler diagnostics", None))
#endif // QT_CONFIG(tooltip)
        self.health_check_btn.setText(QCoreApplication.translate("MainWindow", u"  Health Check", None))
        self.health_check_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
#if QT_CONFIG(tooltip)
        self.device_monitor_btn.setToolTip(QCoreApplication.translate("MainWindow", u"Monitor expected bench devices and live USB events", None))
#endif // QT_CONFIG(tooltip)
        self.device_monitor_btn.setText(QCoreApplication.translate("MainWindow", u"  Device Monitor", None))
        self.device_monitor_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
#if QT_CONFIG(tooltip)
        self.server_config_btn.setToolTip(QCoreApplication.translate("MainWindow", u"Inspect server URLs, agent enrollment, and sync settings", None))
#endif // QT_CONFIG(tooltip)
        self.server_config_btn.setText(QCoreApplication.translate("MainWindow", u"  Server Config", None))
        self.server_config_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
#if QT_CONFIG(tooltip)
        self.log_check_btn.setToolTip(QCoreApplication.translate("MainWindow", u"Export session and activity logs and open their folder", None))
#endif // QT_CONFIG(tooltip)
        self.log_check_btn.setText(QCoreApplication.translate("MainWindow", u"  View Logs", None))
        self.log_check_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
#if QT_CONFIG(tooltip)
        self.settings_btn.setToolTip(QCoreApplication.translate("MainWindow", u"Configure debug mode, sharing directory, and quotas", None))
#endif // QT_CONFIG(tooltip)
        self.settings_btn.setText(QCoreApplication.translate("MainWindow", u"  Settings", None))
        self.settings_btn.setProperty(u"variant", QCoreApplication.translate("MainWindow", u"tile", None))
        self.footer_bar.setProperty(u"role", QCoreApplication.translate("MainWindow", u"status-footer", None))
        self.backend_caption.setText(QCoreApplication.translate("MainWindow", u"Backend", None))
        self.backend_caption.setProperty(u"role", QCoreApplication.translate("MainWindow", u"footer-text", None))
        self.backend_status_dot.setText("")
        self.backend_status_dot.setProperty(u"role", QCoreApplication.translate("MainWindow", u"status-dot", None))
        self.backend_status_dot.setProperty(u"state", QCoreApplication.translate("MainWindow", u"idle", None))
        self.backend_status_label.setText(QCoreApplication.translate("MainWindow", u"Connecting", None))
        self.backend_status_label.setProperty(u"role", QCoreApplication.translate("MainWindow", u"footer-text", None))
        self.version_label.setText("")
        self.version_label.setProperty(u"role", QCoreApplication.translate("MainWindow", u"footer-text", None))
        self.menuHelp.setTitle(QCoreApplication.translate("MainWindow", u"Help", None))
    # retranslateUi

