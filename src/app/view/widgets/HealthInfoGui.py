# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'HealthInfoGui.ui'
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
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout,
    QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_HealthInfoDialog(object):
    def setupUi(self, HealthInfoDialog):
        if not HealthInfoDialog.objectName():
            HealthInfoDialog.setObjectName(u"HealthInfoDialog")
        HealthInfoDialog.resize(820, 480)
        HealthInfoDialog.setMinimumSize(QSize(640, 380))
        icon = QIcon()
        icon.addFile(u":/icons/heart.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        HealthInfoDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(HealthInfoDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.header_row = QHBoxLayout()
        self.header_row.setSpacing(10)
        self.header_row.setObjectName(u"header_row")
        self.title_label = QLabel(HealthInfoDialog)
        self.title_label.setObjectName(u"title_label")

        self.header_row.addWidget(self.title_label)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_row.addItem(self.header_spacer)

        self.status_badge = QFrame(HealthInfoDialog)
        self.status_badge.setObjectName(u"status_badge")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.status_badge.sizePolicy().hasHeightForWidth())
        self.status_badge.setSizePolicy(sizePolicy)
        self.status_badge_layout = QHBoxLayout(self.status_badge)
        self.status_badge_layout.setSpacing(7)
        self.status_badge_layout.setObjectName(u"status_badge_layout")
        self.status_badge_layout.setContentsMargins(10, 4, 11, 4)
        self.status_dot = QLabel(self.status_badge)
        self.status_dot.setObjectName(u"status_dot")

        self.status_badge_layout.addWidget(self.status_dot)

        self.status_pill = QLabel(self.status_badge)
        self.status_pill.setObjectName(u"status_pill")

        self.status_badge_layout.addWidget(self.status_pill)


        self.header_row.addWidget(self.status_badge)


        self.root_layout.addLayout(self.header_row)

        self.console_output = QPlainTextEdit(HealthInfoDialog)
        self.console_output.setObjectName(u"console_output")
        self.console_output.setReadOnly(True)
        self.console_output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        self.root_layout.addWidget(self.console_output)

        self.footer_row = QHBoxLayout()
        self.footer_row.setSpacing(8)
        self.footer_row.setObjectName(u"footer_row")
        self.copy_btn = QPushButton(HealthInfoDialog)
        self.copy_btn.setObjectName(u"copy_btn")
        self.copy_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.copy_btn)

        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_row.addItem(self.footer_spacer)

        self.close_btn = QPushButton(HealthInfoDialog)
        self.close_btn.setObjectName(u"close_btn")
        self.close_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.close_btn)

        self.rerun_btn = QPushButton(HealthInfoDialog)
        self.rerun_btn.setObjectName(u"rerun_btn")
        self.rerun_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.rerun_btn)


        self.root_layout.addLayout(self.footer_row)

        QWidget.setTabOrder(self.rerun_btn, self.copy_btn)
        QWidget.setTabOrder(self.copy_btn, self.close_btn)

        self.retranslateUi(HealthInfoDialog)

        QMetaObject.connectSlotsByName(HealthInfoDialog)
    # setupUi

    def retranslateUi(self, HealthInfoDialog):
        HealthInfoDialog.setWindowTitle(QCoreApplication.translate("HealthInfoDialog", u"System Health", None))
        self.title_label.setText(QCoreApplication.translate("HealthInfoDialog", u"System Health", None))
        self.title_label.setProperty(u"role", QCoreApplication.translate("HealthInfoDialog", u"dialog-title", None))
        self.status_badge.setProperty(u"role", QCoreApplication.translate("HealthInfoDialog", u"inline-badge", None))
        self.status_dot.setText("")
        self.status_dot.setProperty(u"role", QCoreApplication.translate("HealthInfoDialog", u"status-dot", None))
        self.status_dot.setProperty(u"state", QCoreApplication.translate("HealthInfoDialog", u"info", None))
        self.status_pill.setText(QCoreApplication.translate("HealthInfoDialog", u"Checking...", None))
        self.status_pill.setProperty(u"role", QCoreApplication.translate("HealthInfoDialog", u"badge-text", None))
        self.console_output.setProperty(u"role", QCoreApplication.translate("HealthInfoDialog", u"console", None))
        self.copy_btn.setText(QCoreApplication.translate("HealthInfoDialog", u"Copy Report", None))
        self.copy_btn.setProperty(u"variant", QCoreApplication.translate("HealthInfoDialog", u"secondary", None))
        self.close_btn.setText(QCoreApplication.translate("HealthInfoDialog", u"Close", None))
        self.close_btn.setProperty(u"variant", QCoreApplication.translate("HealthInfoDialog", u"secondary", None))
        self.rerun_btn.setText(QCoreApplication.translate("HealthInfoDialog", u"Rerun Check", None))
        self.rerun_btn.setProperty(u"variant", QCoreApplication.translate("HealthInfoDialog", u"primary", None))
    # retranslateUi

