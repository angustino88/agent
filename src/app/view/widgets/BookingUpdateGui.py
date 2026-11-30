# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'BookingUpdateGui.ui'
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
from PySide6.QtWidgets import (QApplication, QComboBox, QDateTimeEdit, QDialog,
    QFormLayout, QFrame, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QSpacerItem, QVBoxLayout,
    QWidget)
from qt_embedded import resources

class Ui_BookingUpdateDialog(object):
    def setupUi(self, BookingUpdateDialog):
        if not BookingUpdateDialog.objectName():
            BookingUpdateDialog.setObjectName(u"BookingUpdateDialog")
        BookingUpdateDialog.resize(430, 285)
        BookingUpdateDialog.setMinimumSize(QSize(390, 260))
        icon = QIcon()
        icon.addFile(u":/icons/schedule.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        BookingUpdateDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(BookingUpdateDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.title_label = QLabel(BookingUpdateDialog)
        self.title_label.setObjectName(u"title_label")

        self.root_layout.addWidget(self.title_label)

        self.form_card = QFrame(BookingUpdateDialog)
        self.form_card.setObjectName(u"form_card")
        self.form_layout = QFormLayout(self.form_card)
        self.form_layout.setObjectName(u"form_layout")
        self.form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.form_layout.setHorizontalSpacing(14)
        self.form_layout.setVerticalSpacing(10)
        self.form_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form_layout.setContentsMargins(16, 14, 16, 14)
        self.label_8 = QLabel(self.form_card)
        self.label_8.setObjectName(u"label_8")
        self.label_8.setMinimumSize(QSize(84, 0))
        self.label_8.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.form_layout.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_8)

        self.booking_status_combo = QComboBox(self.form_card)
        self.booking_status_combo.setObjectName(u"booking_status_combo")

        self.form_layout.setWidget(0, QFormLayout.ItemRole.FieldRole, self.booking_status_combo)

        self.label_6 = QLabel(self.form_card)
        self.label_6.setObjectName(u"label_6")
        self.label_6.setMinimumSize(QSize(84, 0))
        self.label_6.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.form_layout.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_6)

        self.from_datetime_edit = QDateTimeEdit(self.form_card)
        self.from_datetime_edit.setObjectName(u"from_datetime_edit")
        self.from_datetime_edit.setEnabled(False)
        self.from_datetime_edit.setCalendarPopup(True)

        self.form_layout.setWidget(1, QFormLayout.ItemRole.FieldRole, self.from_datetime_edit)

        self.label_7 = QLabel(self.form_card)
        self.label_7.setObjectName(u"label_7")
        self.label_7.setMinimumSize(QSize(84, 0))
        self.label_7.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.form_layout.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_7)

        self.to_datetime_edit = QDateTimeEdit(self.form_card)
        self.to_datetime_edit.setObjectName(u"to_datetime_edit")
        self.to_datetime_edit.setCalendarPopup(True)

        self.form_layout.setWidget(2, QFormLayout.ItemRole.FieldRole, self.to_datetime_edit)


        self.root_layout.addWidget(self.form_card)

        self.validation_label = QLabel(BookingUpdateDialog)
        self.validation_label.setObjectName(u"validation_label")
        self.validation_label.setWordWrap(True)

        self.root_layout.addWidget(self.validation_label)

        self.button_row = QHBoxLayout()
        self.button_row.setSpacing(8)
        self.button_row.setObjectName(u"button_row")
        self.btn_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.button_row.addItem(self.btn_spacer)

        self.cancel_btn = QPushButton(BookingUpdateDialog)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.button_row.addWidget(self.cancel_btn)

        self.update_btn = QPushButton(BookingUpdateDialog)
        self.update_btn.setObjectName(u"update_btn")

        self.button_row.addWidget(self.update_btn)


        self.root_layout.addLayout(self.button_row)

        QWidget.setTabOrder(self.booking_status_combo, self.to_datetime_edit)
        QWidget.setTabOrder(self.to_datetime_edit, self.update_btn)
        QWidget.setTabOrder(self.update_btn, self.cancel_btn)

        self.retranslateUi(BookingUpdateDialog)

        self.update_btn.setDefault(True)


        QMetaObject.connectSlotsByName(BookingUpdateDialog)
    # setupUi

    def retranslateUi(self, BookingUpdateDialog):
        BookingUpdateDialog.setWindowTitle(QCoreApplication.translate("BookingUpdateDialog", u"Update Booking", None))
        self.title_label.setText(QCoreApplication.translate("BookingUpdateDialog", u"Update Booking", None))
        self.title_label.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"dialog-title", None))
        self.form_card.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"card", None))
        self.label_8.setText(QCoreApplication.translate("BookingUpdateDialog", u"Action", None))
        self.label_8.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"field-label", None))
        self.label_6.setText(QCoreApplication.translate("BookingUpdateDialog", u"Starts at", None))
        self.label_6.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"field-label", None))
        self.from_datetime_edit.setDisplayFormat(QCoreApplication.translate("BookingUpdateDialog", u"yyyy-MM-dd HH:mm", None))
        self.label_7.setText(QCoreApplication.translate("BookingUpdateDialog", u"Ends at", None))
        self.label_7.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"field-label", None))
        self.to_datetime_edit.setDisplayFormat(QCoreApplication.translate("BookingUpdateDialog", u"yyyy-MM-dd HH:mm", None))
        self.validation_label.setText("")
        self.validation_label.setProperty(u"role", QCoreApplication.translate("BookingUpdateDialog", u"error-text", None))
        self.cancel_btn.setText(QCoreApplication.translate("BookingUpdateDialog", u"Cancel", None))
        self.cancel_btn.setProperty(u"variant", QCoreApplication.translate("BookingUpdateDialog", u"secondary", None))
        self.update_btn.setText(QCoreApplication.translate("BookingUpdateDialog", u"Apply", None))
        self.update_btn.setProperty(u"variant", QCoreApplication.translate("BookingUpdateDialog", u"primary", None))
    # retranslateUi

