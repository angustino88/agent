# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'TempLoginGui.ui'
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
    QLineEdit, QPushButton, QSizePolicy, QSpacerItem,
    QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_TempLoginDialog(object):
    def setupUi(self, TempLoginDialog):
        if not TempLoginDialog.objectName():
            TempLoginDialog.setObjectName(u"TempLoginDialog")
        TempLoginDialog.resize(450, 300)
        TempLoginDialog.setMinimumSize(QSize(420, 280))
        icon = QIcon()
        icon.addFile(u":/icons/mango.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        TempLoginDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(TempLoginDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(28, 24, 28, 24)
        self.label_1 = QLabel(TempLoginDialog)
        self.label_1.setObjectName(u"label_1")
        self.label_1.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.root_layout.addWidget(self.label_1)

        self.label_2 = QLabel(TempLoginDialog)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_2.setWordWrap(True)

        self.root_layout.addWidget(self.label_2)

        self.otp_code_edit = QLineEdit(TempLoginDialog)
        self.otp_code_edit.setObjectName(u"otp_code_edit")
        self.otp_code_edit.setMaxLength(6)
        self.otp_code_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.root_layout.addWidget(self.otp_code_edit)

        self.error_label = QLabel(TempLoginDialog)
        self.error_label.setObjectName(u"error_label")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)

        self.root_layout.addWidget(self.error_label)

        self.resend_row = QHBoxLayout()
        self.resend_row.setSpacing(4)
        self.resend_row.setObjectName(u"resend_row")
        self.resend_left_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.resend_row.addItem(self.resend_left_spacer)

        self.label_3 = QLabel(TempLoginDialog)
        self.label_3.setObjectName(u"label_3")

        self.resend_row.addWidget(self.label_3)

        self.resend_btn = QPushButton(TempLoginDialog)
        self.resend_btn.setObjectName(u"resend_btn")
        self.resend_btn.setAutoDefault(False)

        self.resend_row.addWidget(self.resend_btn)

        self.resend_right_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.resend_row.addItem(self.resend_right_spacer)


        self.root_layout.addLayout(self.resend_row)

        self.button_row = QHBoxLayout()
        self.button_row.setSpacing(10)
        self.button_row.setObjectName(u"button_row")
        self.cancel_btn = QPushButton(TempLoginDialog)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.button_row.addWidget(self.cancel_btn)

        self.verify_btn = QPushButton(TempLoginDialog)
        self.verify_btn.setObjectName(u"verify_btn")

        self.button_row.addWidget(self.verify_btn)


        self.root_layout.addLayout(self.button_row)

        QWidget.setTabOrder(self.otp_code_edit, self.verify_btn)
        QWidget.setTabOrder(self.verify_btn, self.resend_btn)
        QWidget.setTabOrder(self.resend_btn, self.cancel_btn)

        self.retranslateUi(TempLoginDialog)

        self.verify_btn.setDefault(True)


        QMetaObject.connectSlotsByName(TempLoginDialog)
    # setupUi

    def retranslateUi(self, TempLoginDialog):
        TempLoginDialog.setWindowTitle(QCoreApplication.translate("TempLoginDialog", u"Temporary Login Verification", None))
        self.label_1.setText(QCoreApplication.translate("TempLoginDialog", u"Verification Code", None))
        self.label_1.setProperty(u"role", QCoreApplication.translate("TempLoginDialog", u"dialog-title", None))
        self.label_2.setText(QCoreApplication.translate("TempLoginDialog", u"Enter the 6-digit code sent to you.", None))
        self.label_2.setProperty(u"role", QCoreApplication.translate("TempLoginDialog", u"login-subtitle", None))
        self.otp_code_edit.setPlaceholderText(QCoreApplication.translate("TempLoginDialog", u"000000", None))
        self.otp_code_edit.setProperty(u"role", QCoreApplication.translate("TempLoginDialog", u"otp-input", None))
        self.error_label.setText("")
        self.error_label.setProperty(u"role", QCoreApplication.translate("TempLoginDialog", u"error-text", None))
        self.label_3.setText(QCoreApplication.translate("TempLoginDialog", u"Didn't receive a code?", None))
        self.label_3.setProperty(u"role", QCoreApplication.translate("TempLoginDialog", u"hint", None))
        self.resend_btn.setText(QCoreApplication.translate("TempLoginDialog", u"Resend code", None))
        self.resend_btn.setProperty(u"variant", QCoreApplication.translate("TempLoginDialog", u"link", None))
        self.cancel_btn.setText(QCoreApplication.translate("TempLoginDialog", u"Back", None))
        self.verify_btn.setText(QCoreApplication.translate("TempLoginDialog", u"Verify", None))
        self.verify_btn.setProperty(u"variant", QCoreApplication.translate("TempLoginDialog", u"primary", None))
    # retranslateUi

