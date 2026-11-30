# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'ServerConfigGui.ui'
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
from PySide6.QtWidgets import (QApplication, QDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSizePolicy, QSpacerItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_ServerConfigDialog(object):
    def setupUi(self, ServerConfigDialog):
        if not ServerConfigDialog.objectName():
            ServerConfigDialog.setObjectName(u"ServerConfigDialog")
        ServerConfigDialog.resize(640, 620)
        ServerConfigDialog.setMinimumSize(QSize(590, 590))
        icon = QIcon()
        icon.addFile(u":/icons/server-security.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        ServerConfigDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(ServerConfigDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.header_row = QHBoxLayout()
        self.header_row.setObjectName(u"header_row")
        self.title_label = QLabel(ServerConfigDialog)
        self.title_label.setObjectName(u"title_label")

        self.header_row.addWidget(self.title_label)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_row.addItem(self.header_spacer)

        self.enrollment_badge = QFrame(ServerConfigDialog)
        self.enrollment_badge.setObjectName(u"enrollment_badge")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.enrollment_badge.sizePolicy().hasHeightForWidth())
        self.enrollment_badge.setSizePolicy(sizePolicy)
        self.enrollment_badge_layout = QHBoxLayout(self.enrollment_badge)
        self.enrollment_badge_layout.setSpacing(7)
        self.enrollment_badge_layout.setObjectName(u"enrollment_badge_layout")
        self.enrollment_badge_layout.setContentsMargins(10, 4, 11, 4)
        self.enrollment_dot = QLabel(self.enrollment_badge)
        self.enrollment_dot.setObjectName(u"enrollment_dot")

        self.enrollment_badge_layout.addWidget(self.enrollment_dot)

        self.enrollment_pill = QLabel(self.enrollment_badge)
        self.enrollment_pill.setObjectName(u"enrollment_pill")

        self.enrollment_badge_layout.addWidget(self.enrollment_pill)


        self.header_row.addWidget(self.enrollment_badge)


        self.root_layout.addLayout(self.header_row)

        self.backend_card = QFrame(ServerConfigDialog)
        self.backend_card.setObjectName(u"backend_card")
        self.backend_card_layout = QVBoxLayout(self.backend_card)
        self.backend_card_layout.setSpacing(12)
        self.backend_card_layout.setObjectName(u"backend_card_layout")
        self.backend_card_layout.setContentsMargins(18, 14, 18, 16)
        self.backend_heading = QLabel(self.backend_card)
        self.backend_heading.setObjectName(u"backend_heading")

        self.backend_card_layout.addWidget(self.backend_heading)

        self.backend_form = QFormLayout()
        self.backend_form.setObjectName(u"backend_form")
        self.backend_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.backend_form.setHorizontalSpacing(14)
        self.backend_form.setVerticalSpacing(10)
        self.backend_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_web_app = QLabel(self.backend_card)
        self.label_web_app.setObjectName(u"label_web_app")
        self.label_web_app.setMinimumSize(QSize(128, 0))
        self.label_web_app.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.backend_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_web_app)

        self.prod_frontend_edit = QLineEdit(self.backend_card)
        self.prod_frontend_edit.setObjectName(u"prod_frontend_edit")
        self.prod_frontend_edit.setReadOnly(True)

        self.backend_form.setWidget(0, QFormLayout.ItemRole.FieldRole, self.prod_frontend_edit)

        self.label_backend_url = QLabel(self.backend_card)
        self.label_backend_url.setObjectName(u"label_backend_url")
        self.label_backend_url.setMinimumSize(QSize(128, 0))
        self.label_backend_url.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.backend_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_backend_url)

        self.prod_backend_edit = QLineEdit(self.backend_card)
        self.prod_backend_edit.setObjectName(u"prod_backend_edit")
        self.prod_backend_edit.setReadOnly(True)

        self.backend_form.setWidget(1, QFormLayout.ItemRole.FieldRole, self.prod_backend_edit)

        self.label_agent_uid = QLabel(self.backend_card)
        self.label_agent_uid.setObjectName(u"label_agent_uid")
        self.label_agent_uid.setMinimumSize(QSize(128, 0))
        self.label_agent_uid.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.backend_form.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_agent_uid)

        self.uid_row = QHBoxLayout()
        self.uid_row.setSpacing(6)
        self.uid_row.setObjectName(u"uid_row")
        self.prod_apikey_edit = QLineEdit(self.backend_card)
        self.prod_apikey_edit.setObjectName(u"prod_apikey_edit")
        self.prod_apikey_edit.setReadOnly(True)

        self.uid_row.addWidget(self.prod_apikey_edit)

        self.copy_uid_btn = QPushButton(self.backend_card)
        self.copy_uid_btn.setObjectName(u"copy_uid_btn")
        self.copy_uid_btn.setAutoDefault(False)

        self.uid_row.addWidget(self.copy_uid_btn)


        self.backend_form.setLayout(2, QFormLayout.ItemRole.FieldRole, self.uid_row)


        self.backend_card_layout.addLayout(self.backend_form)


        self.root_layout.addWidget(self.backend_card)

        self.gateway_card = QFrame(ServerConfigDialog)
        self.gateway_card.setObjectName(u"gateway_card")
        self.gateway_card_layout = QVBoxLayout(self.gateway_card)
        self.gateway_card_layout.setSpacing(12)
        self.gateway_card_layout.setObjectName(u"gateway_card_layout")
        self.gateway_card_layout.setContentsMargins(18, 14, 18, 16)
        self.gateway_heading = QLabel(self.gateway_card)
        self.gateway_heading.setObjectName(u"gateway_heading")

        self.gateway_card_layout.addWidget(self.gateway_heading)

        self.gateway_form = QFormLayout()
        self.gateway_form.setObjectName(u"gateway_form")
        self.gateway_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.gateway_form.setHorizontalSpacing(14)
        self.gateway_form.setVerticalSpacing(10)
        self.gateway_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_gateway_url = QLabel(self.gateway_card)
        self.label_gateway_url.setObjectName(u"label_gateway_url")
        self.label_gateway_url.setMinimumSize(QSize(128, 0))
        self.label_gateway_url.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.gateway_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_gateway_url)

        self.service_gateway_backend_edit = QLineEdit(self.gateway_card)
        self.service_gateway_backend_edit.setObjectName(u"service_gateway_backend_edit")
        self.service_gateway_backend_edit.setReadOnly(True)

        self.gateway_form.setWidget(0, QFormLayout.ItemRole.FieldRole, self.service_gateway_backend_edit)

        self.label_auth_status = QLabel(self.gateway_card)
        self.label_auth_status.setObjectName(u"label_auth_status")
        self.label_auth_status.setMinimumSize(QSize(128, 0))
        self.label_auth_status.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.gateway_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_auth_status)

        self.service_gateway_token_edit = QLineEdit(self.gateway_card)
        self.service_gateway_token_edit.setObjectName(u"service_gateway_token_edit")
        self.service_gateway_token_edit.setReadOnly(True)

        self.gateway_form.setWidget(1, QFormLayout.ItemRole.FieldRole, self.service_gateway_token_edit)


        self.gateway_card_layout.addLayout(self.gateway_form)


        self.root_layout.addWidget(self.gateway_card)

        self.security_card = QFrame(ServerConfigDialog)
        self.security_card.setObjectName(u"security_card")
        self.security_card_layout = QVBoxLayout(self.security_card)
        self.security_card_layout.setSpacing(12)
        self.security_card_layout.setObjectName(u"security_card_layout")
        self.security_card_layout.setContentsMargins(18, 14, 18, 16)
        self.security_heading = QLabel(self.security_card)
        self.security_heading.setObjectName(u"security_heading")

        self.security_card_layout.addWidget(self.security_heading)

        self.security_form = QFormLayout()
        self.security_form.setObjectName(u"security_form")
        self.security_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.security_form.setHorizontalSpacing(14)
        self.security_form.setVerticalSpacing(10)
        self.security_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_otp_master = QLabel(self.security_card)
        self.label_otp_master.setObjectName(u"label_otp_master")
        self.label_otp_master.setMinimumSize(QSize(128, 0))
        self.label_otp_master.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.security_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_otp_master)

        self.otp_row = QHBoxLayout()
        self.otp_row.setSpacing(6)
        self.otp_row.setObjectName(u"otp_row")
        self.otp_master_code_edit = QLineEdit(self.security_card)
        self.otp_master_code_edit.setObjectName(u"otp_master_code_edit")
        self.otp_master_code_edit.setReadOnly(True)
        self.otp_master_code_edit.setEchoMode(QLineEdit.EchoMode.Password)

        self.otp_row.addWidget(self.otp_master_code_edit)

        self.toggle_otp_btn = QPushButton(self.security_card)
        self.toggle_otp_btn.setObjectName(u"toggle_otp_btn")
        self.toggle_otp_btn.setCheckable(True)
        self.toggle_otp_btn.setAutoDefault(False)

        self.otp_row.addWidget(self.toggle_otp_btn)


        self.security_form.setLayout(0, QFormLayout.ItemRole.FieldRole, self.otp_row)

        self.label_safe_mode = QLabel(self.security_card)
        self.label_safe_mode.setObjectName(u"label_safe_mode")
        self.label_safe_mode.setMinimumSize(QSize(128, 0))
        self.label_safe_mode.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.security_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_safe_mode)

        self.safe_mode_edit = QLineEdit(self.security_card)
        self.safe_mode_edit.setObjectName(u"safe_mode_edit")
        self.safe_mode_edit.setReadOnly(True)

        self.security_form.setWidget(1, QFormLayout.ItemRole.FieldRole, self.safe_mode_edit)


        self.security_card_layout.addLayout(self.security_form)


        self.root_layout.addWidget(self.security_card)

        self.footer_row = QHBoxLayout()
        self.footer_row.setSpacing(8)
        self.footer_row.setObjectName(u"footer_row")
        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_row.addItem(self.footer_spacer)

        self.cancel_btn = QPushButton(ServerConfigDialog)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.cancel_btn)

        self.sync_btn = QPushButton(ServerConfigDialog)
        self.sync_btn.setObjectName(u"sync_btn")
        self.sync_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.sync_btn)


        self.root_layout.addLayout(self.footer_row)

        QWidget.setTabOrder(self.sync_btn, self.copy_uid_btn)
        QWidget.setTabOrder(self.copy_uid_btn, self.toggle_otp_btn)
        QWidget.setTabOrder(self.toggle_otp_btn, self.cancel_btn)

        self.retranslateUi(ServerConfigDialog)

        QMetaObject.connectSlotsByName(ServerConfigDialog)
    # setupUi

    def retranslateUi(self, ServerConfigDialog):
        ServerConfigDialog.setWindowTitle(QCoreApplication.translate("ServerConfigDialog", u"Server & Enrollment", None))
        self.title_label.setText(QCoreApplication.translate("ServerConfigDialog", u"Server & Enrollment", None))
        self.title_label.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"dialog-title", None))
        self.enrollment_badge.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"inline-badge", None))
        self.enrollment_dot.setText("")
        self.enrollment_dot.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"status-dot", None))
        self.enrollment_dot.setProperty(u"state", QCoreApplication.translate("ServerConfigDialog", u"idle", None))
        self.enrollment_pill.setText(QCoreApplication.translate("ServerConfigDialog", u"Not Enrolled", None))
        self.enrollment_pill.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"badge-text", None))
        self.backend_card.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"card", None))
        self.backend_heading.setText(QCoreApplication.translate("ServerConfigDialog", u"Lab Mango Backend", None))
        self.backend_heading.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"section-eyebrow", None))
        self.label_web_app.setText(QCoreApplication.translate("ServerConfigDialog", u"Web App URL", None))
        self.label_web_app.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
        self.label_backend_url.setText(QCoreApplication.translate("ServerConfigDialog", u"Backend URL", None))
        self.label_backend_url.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
        self.label_agent_uid.setText(QCoreApplication.translate("ServerConfigDialog", u"Agent UID", None))
        self.label_agent_uid.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
#if QT_CONFIG(tooltip)
        self.copy_uid_btn.setToolTip(QCoreApplication.translate("ServerConfigDialog", u"Copy Agent UID to clipboard", None))
#endif // QT_CONFIG(tooltip)
        self.copy_uid_btn.setText(QCoreApplication.translate("ServerConfigDialog", u"Copy", None))
        self.copy_uid_btn.setProperty(u"variant", QCoreApplication.translate("ServerConfigDialog", u"compact", None))
        self.gateway_card.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"card", None))
        self.gateway_heading.setText(QCoreApplication.translate("ServerConfigDialog", u"Service Gateway", None))
        self.gateway_heading.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"section-eyebrow", None))
        self.label_gateway_url.setText(QCoreApplication.translate("ServerConfigDialog", u"Gateway URL", None))
        self.label_gateway_url.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
        self.label_auth_status.setText(QCoreApplication.translate("ServerConfigDialog", u"Auth Status", None))
        self.label_auth_status.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
        self.security_card.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"card", None))
        self.security_heading.setText(QCoreApplication.translate("ServerConfigDialog", u"Security", None))
        self.security_heading.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"section-eyebrow", None))
        self.label_otp_master.setText(QCoreApplication.translate("ServerConfigDialog", u"OTP Master Code", None))
        self.label_otp_master.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
#if QT_CONFIG(tooltip)
        self.toggle_otp_btn.setToolTip(QCoreApplication.translate("ServerConfigDialog", u"Show or hide the OTP master code", None))
#endif // QT_CONFIG(tooltip)
        self.toggle_otp_btn.setText(QCoreApplication.translate("ServerConfigDialog", u"Show", None))
        self.toggle_otp_btn.setProperty(u"variant", QCoreApplication.translate("ServerConfigDialog", u"compact", None))
        self.label_safe_mode.setText(QCoreApplication.translate("ServerConfigDialog", u"Safe Mode", None))
        self.label_safe_mode.setProperty(u"role", QCoreApplication.translate("ServerConfigDialog", u"field-label", None))
        self.cancel_btn.setText(QCoreApplication.translate("ServerConfigDialog", u"Close", None))
        self.cancel_btn.setProperty(u"variant", QCoreApplication.translate("ServerConfigDialog", u"secondary", None))
#if QT_CONFIG(tooltip)
        self.sync_btn.setToolTip(QCoreApplication.translate("ServerConfigDialog", u"Re-fetch backend and service gateway configuration", None))
#endif // QT_CONFIG(tooltip)
        self.sync_btn.setText(QCoreApplication.translate("ServerConfigDialog", u"Sync Config", None))
        self.sync_btn.setProperty(u"variant", QCoreApplication.translate("ServerConfigDialog", u"primary", None))
    # retranslateUi

