# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'SessionInfoGui.ui'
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
    QHBoxLayout, QLCDNumber, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSpacerItem, QVBoxLayout,
    QWidget)
from qt_embedded import resources

class Ui_SessionInfoDialog(object):
    def setupUi(self, SessionInfoDialog):
        if not SessionInfoDialog.objectName():
            SessionInfoDialog.setObjectName(u"SessionInfoDialog")
        SessionInfoDialog.resize(540, 540)
        SessionInfoDialog.setMinimumSize(QSize(500, 510))
        icon = QIcon()
        icon.addFile(u":/icons/schedule.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        SessionInfoDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(SessionInfoDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.header_row = QHBoxLayout()
        self.header_row.setObjectName(u"header_row")
        self.dialog_title_label = QLabel(SessionInfoDialog)
        self.dialog_title_label.setObjectName(u"dialog_title_label")

        self.header_row.addWidget(self.dialog_title_label)

        self.header_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.header_row.addItem(self.header_spacer)

        self.session_mode_badge = QFrame(SessionInfoDialog)
        self.session_mode_badge.setObjectName(u"session_mode_badge")
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(self.session_mode_badge.sizePolicy().hasHeightForWidth())
        self.session_mode_badge.setSizePolicy(sizePolicy)
        self.mode_badge_layout = QHBoxLayout(self.session_mode_badge)
        self.mode_badge_layout.setSpacing(7)
        self.mode_badge_layout.setObjectName(u"mode_badge_layout")
        self.mode_badge_layout.setContentsMargins(10, 4, 11, 4)
        self.session_mode_dot = QLabel(self.session_mode_badge)
        self.session_mode_dot.setObjectName(u"session_mode_dot")

        self.mode_badge_layout.addWidget(self.session_mode_dot)

        self.session_mode_pill = QLabel(self.session_mode_badge)
        self.session_mode_pill.setObjectName(u"session_mode_pill")

        self.mode_badge_layout.addWidget(self.session_mode_pill)


        self.header_row.addWidget(self.session_mode_badge)


        self.root_layout.addLayout(self.header_row)

        self.countdown_card = QFrame(SessionInfoDialog)
        self.countdown_card.setObjectName(u"countdown_card")
        self.countdown_layout = QHBoxLayout(self.countdown_card)
        self.countdown_layout.setSpacing(12)
        self.countdown_layout.setObjectName(u"countdown_layout")
        self.countdown_layout.setContentsMargins(16, 12, 16, 12)
        self.countdown_label_col = QVBoxLayout()
        self.countdown_label_col.setSpacing(2)
        self.countdown_label_col.setObjectName(u"countdown_label_col")
        self.label_7 = QLabel(self.countdown_card)
        self.label_7.setObjectName(u"label_7")

        self.countdown_label_col.addWidget(self.label_7)

        self.status_hint_label = QLabel(self.countdown_card)
        self.status_hint_label.setObjectName(u"status_hint_label")
        self.status_hint_label.setWordWrap(True)

        self.countdown_label_col.addWidget(self.status_hint_label)


        self.countdown_layout.addLayout(self.countdown_label_col)

        self.countdown_spacer = QSpacerItem(12, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.countdown_layout.addItem(self.countdown_spacer)

        self.hours_col = QVBoxLayout()
        self.hours_col.setSpacing(3)
        self.hours_col.setObjectName(u"hours_col")
        self.hour_lcdNumber = QLCDNumber(self.countdown_card)
        self.hour_lcdNumber.setObjectName(u"hour_lcdNumber")
        self.hour_lcdNumber.setMinimumSize(QSize(66, 42))
        self.hour_lcdNumber.setFrameShape(QFrame.Shape.StyledPanel)
        self.hour_lcdNumber.setDigitCount(3)
        self.hour_lcdNumber.setSegmentStyle(QLCDNumber.SegmentStyle.Flat)

        self.hours_col.addWidget(self.hour_lcdNumber)

        self.hours_caption = QLabel(self.countdown_card)
        self.hours_caption.setObjectName(u"hours_caption")
        self.hours_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.hours_col.addWidget(self.hours_caption)


        self.countdown_layout.addLayout(self.hours_col)

        self.countdown_sep = QLabel(self.countdown_card)
        self.countdown_sep.setObjectName(u"countdown_sep")
        self.countdown_sep.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.countdown_layout.addWidget(self.countdown_sep)

        self.minutes_col = QVBoxLayout()
        self.minutes_col.setSpacing(3)
        self.minutes_col.setObjectName(u"minutes_col")
        self.minute_lcdNumber = QLCDNumber(self.countdown_card)
        self.minute_lcdNumber.setObjectName(u"minute_lcdNumber")
        self.minute_lcdNumber.setMinimumSize(QSize(52, 42))
        self.minute_lcdNumber.setFrameShape(QFrame.Shape.StyledPanel)
        self.minute_lcdNumber.setDigitCount(2)
        self.minute_lcdNumber.setSegmentStyle(QLCDNumber.SegmentStyle.Flat)

        self.minutes_col.addWidget(self.minute_lcdNumber)

        self.minutes_caption = QLabel(self.countdown_card)
        self.minutes_caption.setObjectName(u"minutes_caption")
        self.minutes_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.minutes_col.addWidget(self.minutes_caption)


        self.countdown_layout.addLayout(self.minutes_col)


        self.root_layout.addWidget(self.countdown_card)

        self.info_card = QFrame(SessionInfoDialog)
        self.info_card.setObjectName(u"info_card")
        self.info_card_layout = QVBoxLayout(self.info_card)
        self.info_card_layout.setSpacing(12)
        self.info_card_layout.setObjectName(u"info_card_layout")
        self.info_card_layout.setContentsMargins(18, 14, 18, 16)
        self.info_heading_label = QLabel(self.info_card)
        self.info_heading_label.setObjectName(u"info_heading_label")

        self.info_card_layout.addWidget(self.info_heading_label)

        self.info_form = QFormLayout()
        self.info_form.setObjectName(u"info_form")
        self.info_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.info_form.setHorizontalSpacing(14)
        self.info_form.setVerticalSpacing(10)
        self.info_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_2 = QLabel(self.info_card)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setMinimumSize(QSize(106, 0))
        self.label_2.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_2)

        self.remote_user_edit = QLineEdit(self.info_card)
        self.remote_user_edit.setObjectName(u"remote_user_edit")
        self.remote_user_edit.setReadOnly(True)

        self.info_form.setWidget(0, QFormLayout.ItemRole.FieldRole, self.remote_user_edit)

        self.label_3 = QLabel(self.info_card)
        self.label_3.setObjectName(u"label_3")
        self.label_3.setMinimumSize(QSize(106, 0))
        self.label_3.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_3)

        self.booking_code_row = QHBoxLayout()
        self.booking_code_row.setSpacing(6)
        self.booking_code_row.setObjectName(u"booking_code_row")
        self.booking_number_edit = QLineEdit(self.info_card)
        self.booking_number_edit.setObjectName(u"booking_number_edit")
        self.booking_number_edit.setReadOnly(True)

        self.booking_code_row.addWidget(self.booking_number_edit)

        self.copy_booking_btn = QPushButton(self.info_card)
        self.copy_booking_btn.setObjectName(u"copy_booking_btn")
        self.copy_booking_btn.setAutoDefault(False)

        self.booking_code_row.addWidget(self.copy_booking_btn)


        self.info_form.setLayout(1, QFormLayout.ItemRole.FieldRole, self.booking_code_row)

        self.label_6 = QLabel(self.info_card)
        self.label_6.setObjectName(u"label_6")
        self.label_6.setMinimumSize(QSize(106, 0))
        self.label_6.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_6)

        self.from_datetime_edit = QLineEdit(self.info_card)
        self.from_datetime_edit.setObjectName(u"from_datetime_edit")
        self.from_datetime_edit.setReadOnly(True)

        self.info_form.setWidget(2, QFormLayout.ItemRole.FieldRole, self.from_datetime_edit)

        self.label_5 = QLabel(self.info_card)
        self.label_5.setObjectName(u"label_5")
        self.label_5.setMinimumSize(QSize(106, 0))
        self.label_5.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(3, QFormLayout.ItemRole.LabelRole, self.label_5)

        self.to_datetime_edit = QLineEdit(self.info_card)
        self.to_datetime_edit.setObjectName(u"to_datetime_edit")
        self.to_datetime_edit.setReadOnly(True)

        self.info_form.setWidget(3, QFormLayout.ItemRole.FieldRole, self.to_datetime_edit)

        self.label = QLabel(self.info_card)
        self.label.setObjectName(u"label")
        self.label.setMinimumSize(QSize(106, 0))
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(4, QFormLayout.ItemRole.LabelRole, self.label)

        self.remote_computer_edit = QLineEdit(self.info_card)
        self.remote_computer_edit.setObjectName(u"remote_computer_edit")
        self.remote_computer_edit.setReadOnly(True)

        self.info_form.setWidget(4, QFormLayout.ItemRole.FieldRole, self.remote_computer_edit)

        self.label_4 = QLabel(self.info_card)
        self.label_4.setObjectName(u"label_4")
        self.label_4.setMinimumSize(QSize(106, 0))
        self.label_4.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.info_form.setWidget(5, QFormLayout.ItemRole.LabelRole, self.label_4)

        self.remote_ip_edit = QLineEdit(self.info_card)
        self.remote_ip_edit.setObjectName(u"remote_ip_edit")
        self.remote_ip_edit.setReadOnly(True)

        self.info_form.setWidget(5, QFormLayout.ItemRole.FieldRole, self.remote_ip_edit)


        self.info_card_layout.addLayout(self.info_form)


        self.root_layout.addWidget(self.info_card)

        self.actions_row = QHBoxLayout()
        self.actions_row.setSpacing(8)
        self.actions_row.setObjectName(u"actions_row")
        self.end_booking_btn = QPushButton(SessionInfoDialog)
        self.end_booking_btn.setObjectName(u"end_booking_btn")
        self.end_booking_btn.setEnabled(False)
        self.end_booking_btn.setAutoDefault(False)

        self.actions_row.addWidget(self.end_booking_btn)

        self.actions_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.actions_row.addItem(self.actions_spacer)

        self.refresh_booking_btn = QPushButton(SessionInfoDialog)
        self.refresh_booking_btn.setObjectName(u"refresh_booking_btn")
        self.refresh_booking_btn.setEnabled(False)
        self.refresh_booking_btn.setAutoDefault(False)

        self.actions_row.addWidget(self.refresh_booking_btn)

        self.update_booking_btn = QPushButton(SessionInfoDialog)
        self.update_booking_btn.setObjectName(u"update_booking_btn")
        self.update_booking_btn.setEnabled(False)
        self.update_booking_btn.setAutoDefault(False)

        self.actions_row.addWidget(self.update_booking_btn)


        self.root_layout.addLayout(self.actions_row)

        QWidget.setTabOrder(self.update_booking_btn, self.refresh_booking_btn)
        QWidget.setTabOrder(self.refresh_booking_btn, self.copy_booking_btn)
        QWidget.setTabOrder(self.copy_booking_btn, self.end_booking_btn)

        self.retranslateUi(SessionInfoDialog)

        QMetaObject.connectSlotsByName(SessionInfoDialog)
    # setupUi

    def retranslateUi(self, SessionInfoDialog):
        SessionInfoDialog.setWindowTitle(QCoreApplication.translate("SessionInfoDialog", u"Session Details", None))
        self.dialog_title_label.setText(QCoreApplication.translate("SessionInfoDialog", u"Session Details", None))
        self.dialog_title_label.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"dialog-title", None))
        self.session_mode_badge.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"inline-badge", None))
        self.session_mode_dot.setText("")
        self.session_mode_dot.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"status-dot", None))
        self.session_mode_dot.setProperty(u"state", QCoreApplication.translate("SessionInfoDialog", u"idle", None))
        self.session_mode_pill.setText(QCoreApplication.translate("SessionInfoDialog", u"Idle", None))
        self.session_mode_pill.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"badge-text", None))
        self.countdown_card.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"card", None))
        self.label_7.setText(QCoreApplication.translate("SessionInfoDialog", u"Time Remaining", None))
        self.label_7.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"section-title", None))
        self.status_hint_label.setText(QCoreApplication.translate("SessionInfoDialog", u"No active session", None))
        self.status_hint_label.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"hint", None))
        self.hours_caption.setText(QCoreApplication.translate("SessionInfoDialog", u"Hours", None))
        self.hours_caption.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"caption", None))
        self.countdown_sep.setText(QCoreApplication.translate("SessionInfoDialog", u":", None))
        self.countdown_sep.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"countdown-sep", None))
        self.minutes_caption.setText(QCoreApplication.translate("SessionInfoDialog", u"Minutes", None))
        self.minutes_caption.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"caption", None))
        self.info_card.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"card", None))
        self.info_heading_label.setText(QCoreApplication.translate("SessionInfoDialog", u"Connection & Booking", None))
        self.info_heading_label.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"section-eyebrow", None))
        self.label_2.setText(QCoreApplication.translate("SessionInfoDialog", u"User", None))
        self.label_2.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
        self.label_3.setText(QCoreApplication.translate("SessionInfoDialog", u"Booking code", None))
        self.label_3.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
#if QT_CONFIG(tooltip)
        self.copy_booking_btn.setToolTip(QCoreApplication.translate("SessionInfoDialog", u"Copy booking code to clipboard", None))
#endif // QT_CONFIG(tooltip)
        self.copy_booking_btn.setText(QCoreApplication.translate("SessionInfoDialog", u"Copy", None))
        self.copy_booking_btn.setProperty(u"variant", QCoreApplication.translate("SessionInfoDialog", u"compact", None))
        self.label_6.setText(QCoreApplication.translate("SessionInfoDialog", u"Starts at", None))
        self.label_6.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
        self.label_5.setText(QCoreApplication.translate("SessionInfoDialog", u"Ends at", None))
        self.label_5.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
        self.label.setText(QCoreApplication.translate("SessionInfoDialog", u"Client host", None))
        self.label.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
        self.label_4.setText(QCoreApplication.translate("SessionInfoDialog", u"Client IP", None))
        self.label_4.setProperty(u"role", QCoreApplication.translate("SessionInfoDialog", u"field-label", None))
        self.end_booking_btn.setText(QCoreApplication.translate("SessionInfoDialog", u"End Booking", None))
        self.end_booking_btn.setProperty(u"variant", QCoreApplication.translate("SessionInfoDialog", u"danger-outline", None))
        self.refresh_booking_btn.setText(QCoreApplication.translate("SessionInfoDialog", u"Refresh", None))
        self.refresh_booking_btn.setProperty(u"variant", QCoreApplication.translate("SessionInfoDialog", u"secondary", None))
        self.update_booking_btn.setText(QCoreApplication.translate("SessionInfoDialog", u"Update Booking", None))
        self.update_booking_btn.setProperty(u"variant", QCoreApplication.translate("SessionInfoDialog", u"primary", None))
    # retranslateUi

