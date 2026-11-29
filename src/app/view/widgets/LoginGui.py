# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'LoginGui.ui'
##
## Created by: Qt User Interface Compiler version 6.11.0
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
    QLabel, QLineEdit, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_LoginDialog(object):
    def setupUi(self, LoginDialog):
        if not LoginDialog.objectName():
            LoginDialog.setObjectName(u"LoginDialog")
        LoginDialog.resize(800, 520)
        icon = QIcon()
        icon.addFile(u":/icons/mango.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        LoginDialog.setWindowIcon(icon)
        self.outer_vlayout = QVBoxLayout(LoginDialog)
        self.outer_vlayout.setObjectName(u"outer_vlayout")
        self.outer_vlayout.setContentsMargins(24, 24, 24, 24)
        self.top_spacer = QSpacerItem(20, 60, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.outer_vlayout.addItem(self.top_spacer)

        self.center_hlayout = QHBoxLayout()
        self.center_hlayout.setObjectName(u"center_hlayout")
        self.left_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.center_hlayout.addItem(self.left_spacer)

        self.widget = QWidget(LoginDialog)
        self.widget.setObjectName(u"widget")
        self.main_col = QVBoxLayout(self.widget)
        self.main_col.setSpacing(24)
        self.main_col.setObjectName(u"main_col")
        self.main_col.setContentsMargins(12, 12, 12, 12)
        self.brand_row = QHBoxLayout()
        self.brand_row.setSpacing(16)
        self.brand_row.setObjectName(u"brand_row")
        self.brand_left_spacer = QSpacerItem(10, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.brand_row.addItem(self.brand_left_spacer)

        self.icon_btn = QPushButton(self.widget)
        self.icon_btn.setObjectName(u"icon_btn")
        self.icon_btn.setMinimumSize(QSize(56, 56))
        self.icon_btn.setMaximumSize(QSize(56, 56))
        self.icon_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.icon_btn.setIcon(icon)
        self.icon_btn.setIconSize(QSize(54, 54))
        self.icon_btn.setFlat(True)

        self.brand_row.addWidget(self.icon_btn)

        self.label = QLabel(self.widget)
        self.label.setObjectName(u"label")

        self.brand_row.addWidget(self.label)

        self.brand_right_spacer = QSpacerItem(10, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.brand_row.addItem(self.brand_right_spacer)


        self.main_col.addLayout(self.brand_row)

        self.input_center_row = QHBoxLayout()
        self.input_center_row.setObjectName(u"input_center_row")
        self.input_left_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.input_center_row.addItem(self.input_left_spacer)

        self.login_groupBox = QFrame(self.widget)
        self.login_groupBox.setObjectName(u"login_groupBox")
        self.login_groupBox.setMinimumSize(QSize(370, 88))
        self.login_groupBox.setMaximumSize(QSize(390, 104))
        self.input_box_layout = QHBoxLayout(self.login_groupBox)
        self.input_box_layout.setSpacing(0)
        self.input_box_layout.setObjectName(u"input_box_layout")
        self.input_box_layout.setContentsMargins(0, 0, 0, 0)
        self.border_left_btn = QFrame(self.login_groupBox)
        self.border_left_btn.setObjectName(u"border_left_btn")

        self.input_box_layout.addWidget(self.border_left_btn)

        self.input_inner_layout = QVBoxLayout()
        self.input_inner_layout.setObjectName(u"input_inner_layout")
        self.input_inner_layout.setContentsMargins(20, 20, 20, 20)
        self.login_input_edit = QLineEdit(self.login_groupBox)
        self.login_input_edit.setObjectName(u"login_input_edit")
        self.login_input_edit.setClearButtonEnabled(True)

        self.input_inner_layout.addWidget(self.login_input_edit)


        self.input_box_layout.addLayout(self.input_inner_layout)


        self.input_center_row.addWidget(self.login_groupBox)

        self.input_right_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.input_center_row.addItem(self.input_right_spacer)


        self.main_col.addLayout(self.input_center_row)

        self.error_center_row = QHBoxLayout()
        self.error_center_row.setObjectName(u"error_center_row")
        self.error_left_spacer = QSpacerItem(20, 10, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.error_center_row.addItem(self.error_left_spacer)

        self.error_label = QLabel(self.widget)
        self.error_label.setObjectName(u"error_label")
        self.error_label.setMinimumSize(QSize(370, 0))
        self.error_label.setMaximumSize(QSize(390, 16777215))
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)

        self.error_center_row.addWidget(self.error_label)

        self.error_right_spacer = QSpacerItem(20, 10, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.error_center_row.addItem(self.error_right_spacer)


        self.main_col.addLayout(self.error_center_row)

        self.btn_row = QHBoxLayout()
        self.btn_row.setSpacing(12)
        self.btn_row.setObjectName(u"btn_row")
        self.btn_left_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.btn_row.addItem(self.btn_left_spacer)

        self.login_btn = QPushButton(self.widget)
        self.login_btn.setObjectName(u"login_btn")

        self.btn_row.addWidget(self.login_btn)

        self.cancel_btn = QPushButton(self.widget)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.btn_row.addWidget(self.cancel_btn)

        self.btn_right_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.btn_row.addItem(self.btn_right_spacer)


        self.main_col.addLayout(self.btn_row)


        self.center_hlayout.addWidget(self.widget)

        self.right_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.center_hlayout.addItem(self.right_spacer)


        self.outer_vlayout.addLayout(self.center_hlayout)

        self.bottom_spacer = QSpacerItem(20, 60, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.outer_vlayout.addItem(self.bottom_spacer)

        QWidget.setTabOrder(self.login_input_edit, self.login_btn)
        QWidget.setTabOrder(self.login_btn, self.cancel_btn)

        self.retranslateUi(LoginDialog)

        self.login_btn.setDefault(True)


        QMetaObject.connectSlotsByName(LoginDialog)
    # setupUi

    def retranslateUi(self, LoginDialog):
        LoginDialog.setWindowTitle(QCoreApplication.translate("LoginDialog", u"Login", None))
        self.icon_btn.setText("")
        self.icon_btn.setProperty(u"role", QCoreApplication.translate("LoginDialog", u"logo-btn", None))
        self.label.setText(QCoreApplication.translate("LoginDialog", u"Lab Management System", None))
        self.label.setProperty(u"role", QCoreApplication.translate("LoginDialog", u"login-title", None))
        self.login_groupBox.setProperty(u"role", QCoreApplication.translate("LoginDialog", u"login-input-box", None))
        self.border_left_btn.setProperty(u"role", QCoreApplication.translate("LoginDialog", u"login-left-accent", None))
        self.login_input_edit.setPlaceholderText(QCoreApplication.translate("LoginDialog", u"Booking code or username", None))
        self.error_label.setText("")
        self.error_label.setProperty(u"role", QCoreApplication.translate("LoginDialog", u"error-text", None))
        self.login_btn.setText(QCoreApplication.translate("LoginDialog", u"Login", None))
        self.login_btn.setProperty(u"variant", QCoreApplication.translate("LoginDialog", u"primary", None))
        self.cancel_btn.setText(QCoreApplication.translate("LoginDialog", u"Cancel", None))
    # retranslateUi

