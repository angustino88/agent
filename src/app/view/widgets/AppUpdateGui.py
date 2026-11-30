# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'AppUpdateGui.ui'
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
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
    QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_AppUpdateDialog(object):
    def setupUi(self, AppUpdateDialog):
        if not AppUpdateDialog.objectName():
            AppUpdateDialog.setObjectName(u"AppUpdateDialog")
        AppUpdateDialog.resize(620, 440)
        AppUpdateDialog.setMinimumSize(QSize(520, 360))
        icon = QIcon()
        icon.addFile(u":/icons/update.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        AppUpdateDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(AppUpdateDialog)
        self.root_layout.setSpacing(0)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.header_widget = QWidget(AppUpdateDialog)
        self.header_widget.setObjectName(u"header_widget")
        self.header_layout = QHBoxLayout(self.header_widget)
        self.header_layout.setSpacing(14)
        self.header_layout.setObjectName(u"header_layout")
        self.header_layout.setContentsMargins(20, 16, 20, 14)
        self.icon_label = QLabel(self.header_widget)
        self.icon_label.setObjectName(u"icon_label")
        self.icon_label.setMinimumSize(QSize(48, 48))
        self.icon_label.setMaximumSize(QSize(48, 48))
        self.icon_label.setPixmap(QPixmap(u":/icons/mango.svg"))
        self.icon_label.setScaledContents(True)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.header_layout.addWidget(self.icon_label)

        self.header_text_layout = QVBoxLayout()
        self.header_text_layout.setSpacing(2)
        self.header_text_layout.setObjectName(u"header_text_layout")
        self.name_label = QLabel(self.header_widget)
        self.name_label.setObjectName(u"name_label")

        self.header_text_layout.addWidget(self.name_label)

        self.version_label = QLabel(self.header_widget)
        self.version_label.setObjectName(u"version_label")

        self.header_text_layout.addWidget(self.version_label)


        self.header_layout.addLayout(self.header_text_layout)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_layout.addItem(self.header_spacer)


        self.root_layout.addWidget(self.header_widget)

        self.body_layout = QVBoxLayout()
        self.body_layout.setSpacing(10)
        self.body_layout.setObjectName(u"body_layout")
        self.body_layout.setContentsMargins(20, 14, 20, 16)
        self.stage_label = QLabel(AppUpdateDialog)
        self.stage_label.setObjectName(u"stage_label")

        self.body_layout.addWidget(self.stage_label)

        self.progress_bar = QProgressBar(AppUpdateDialog)
        self.progress_bar.setObjectName(u"progress_bar")
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)

        self.body_layout.addWidget(self.progress_bar)

        self.console_output = QPlainTextEdit(AppUpdateDialog)
        self.console_output.setObjectName(u"console_output")
        self.console_output.setReadOnly(True)

        self.body_layout.addWidget(self.console_output)

        self.footer_layout = QHBoxLayout()
        self.footer_layout.setSpacing(8)
        self.footer_layout.setObjectName(u"footer_layout")
        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_layout.addItem(self.footer_spacer)

        self.cancel_btn = QPushButton(AppUpdateDialog)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.footer_layout.addWidget(self.cancel_btn)

        self.update_btn = QPushButton(AppUpdateDialog)
        self.update_btn.setObjectName(u"update_btn")
        self.update_btn.setEnabled(False)
        self.update_btn.setAutoDefault(False)

        self.footer_layout.addWidget(self.update_btn)


        self.body_layout.addLayout(self.footer_layout)


        self.root_layout.addLayout(self.body_layout)

        QWidget.setTabOrder(self.update_btn, self.cancel_btn)

        self.retranslateUi(AppUpdateDialog)

        QMetaObject.connectSlotsByName(AppUpdateDialog)
    # setupUi

    def retranslateUi(self, AppUpdateDialog):
        AppUpdateDialog.setWindowTitle(QCoreApplication.translate("AppUpdateDialog", u"Software Update", None))
        self.header_widget.setProperty(u"role", QCoreApplication.translate("AppUpdateDialog", u"header", None))
        self.name_label.setText(QCoreApplication.translate("AppUpdateDialog", u"Lab Mango Agent", None))
        self.name_label.setProperty(u"role", QCoreApplication.translate("AppUpdateDialog", u"dialog-title", None))
        self.version_label.setText(QCoreApplication.translate("AppUpdateDialog", u"Current version", None))
        self.version_label.setProperty(u"role", QCoreApplication.translate("AppUpdateDialog", u"hint", None))
        self.stage_label.setText(QCoreApplication.translate("AppUpdateDialog", u"Ready to check for updates.", None))
        self.stage_label.setProperty(u"role", QCoreApplication.translate("AppUpdateDialog", u"hint", None))
        self.console_output.setProperty(u"role", QCoreApplication.translate("AppUpdateDialog", u"console-update", None))
        self.cancel_btn.setText(QCoreApplication.translate("AppUpdateDialog", u"Close", None))
        self.cancel_btn.setProperty(u"variant", QCoreApplication.translate("AppUpdateDialog", u"secondary", None))
        self.update_btn.setText(QCoreApplication.translate("AppUpdateDialog", u"Update", None))
        self.update_btn.setProperty(u"variant", QCoreApplication.translate("AppUpdateDialog", u"primary", None))
    # retranslateUi

