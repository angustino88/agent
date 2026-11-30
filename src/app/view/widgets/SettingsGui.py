# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'SettingsGui.ui'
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
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSpacerItem, QVBoxLayout,
    QWidget)
from qt_embedded import resources

class Ui_SettingsDialog(object):
    def setupUi(self, SettingsDialog):
        if not SettingsDialog.objectName():
            SettingsDialog.setObjectName(u"SettingsDialog")
        SettingsDialog.resize(500, 315)
        SettingsDialog.setMinimumSize(QSize(460, 290))
        icon = QIcon()
        icon.addFile(u":/icons/gear.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        SettingsDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(SettingsDialog)
        self.root_layout.setSpacing(14)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(18, 16, 18, 16)
        self.title_label = QLabel(SettingsDialog)
        self.title_label.setObjectName(u"title_label")

        self.root_layout.addWidget(self.title_label)

        self.settings_card = QFrame(SettingsDialog)
        self.settings_card.setObjectName(u"settings_card")
        self.card_layout = QVBoxLayout(self.settings_card)
        self.card_layout.setSpacing(12)
        self.card_layout.setObjectName(u"card_layout")
        self.card_layout.setContentsMargins(18, 14, 18, 16)
        self.section_heading = QLabel(self.settings_card)
        self.section_heading.setObjectName(u"section_heading")

        self.card_layout.addWidget(self.section_heading)

        self.settings_form = QFormLayout()
        self.settings_form.setObjectName(u"settings_form")
        self.settings_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.settings_form.setHorizontalSpacing(14)
        self.settings_form.setVerticalSpacing(12)
        self.settings_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_debug = QLabel(self.settings_card)
        self.label_debug.setObjectName(u"label_debug")
        self.label_debug.setMinimumSize(QSize(128, 0))
        self.label_debug.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.settings_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_debug)

        self.debug_enabled_checkbox = QCheckBox(self.settings_card)
        self.debug_enabled_checkbox.setObjectName(u"debug_enabled_checkbox")

        self.settings_form.setWidget(0, QFormLayout.ItemRole.FieldRole, self.debug_enabled_checkbox)

        self.label_sharing = QLabel(self.settings_card)
        self.label_sharing.setObjectName(u"label_sharing")
        self.label_sharing.setMinimumSize(QSize(128, 0))
        self.label_sharing.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.settings_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_sharing)

        self.dir_row = QHBoxLayout()
        self.dir_row.setSpacing(6)
        self.dir_row.setObjectName(u"dir_row")
        self.sharing_dir_edit = QLineEdit(self.settings_card)
        self.sharing_dir_edit.setObjectName(u"sharing_dir_edit")

        self.dir_row.addWidget(self.sharing_dir_edit)

        self.browse_dir_btn = QPushButton(self.settings_card)
        self.browse_dir_btn.setObjectName(u"browse_dir_btn")
        self.browse_dir_btn.setAutoDefault(False)

        self.dir_row.addWidget(self.browse_dir_btn)


        self.settings_form.setLayout(1, QFormLayout.ItemRole.FieldRole, self.dir_row)

        self.label_quota = QLabel(self.settings_card)
        self.label_quota.setObjectName(u"label_quota")
        self.label_quota.setMinimumSize(QSize(128, 0))
        self.label_quota.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.settings_form.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_quota)

        self.quota_row = QHBoxLayout()
        self.quota_row.setObjectName(u"quota_row")
        self.user_quota_btn = QPushButton(self.settings_card)
        self.user_quota_btn.setObjectName(u"user_quota_btn")
        self.user_quota_btn.setAutoDefault(False)

        self.quota_row.addWidget(self.user_quota_btn)

        self.quota_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.quota_row.addItem(self.quota_spacer)


        self.settings_form.setLayout(2, QFormLayout.ItemRole.FieldRole, self.quota_row)


        self.card_layout.addLayout(self.settings_form)


        self.root_layout.addWidget(self.settings_card)

        self.footer_row = QHBoxLayout()
        self.footer_row.setSpacing(8)
        self.footer_row.setObjectName(u"footer_row")
        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_row.addItem(self.footer_spacer)

        self.cancel_btn = QPushButton(SettingsDialog)
        self.cancel_btn.setObjectName(u"cancel_btn")
        self.cancel_btn.setAutoDefault(False)

        self.footer_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton(SettingsDialog)
        self.save_btn.setObjectName(u"save_btn")

        self.footer_row.addWidget(self.save_btn)


        self.root_layout.addLayout(self.footer_row)

        QWidget.setTabOrder(self.debug_enabled_checkbox, self.sharing_dir_edit)
        QWidget.setTabOrder(self.sharing_dir_edit, self.browse_dir_btn)
        QWidget.setTabOrder(self.browse_dir_btn, self.user_quota_btn)
        QWidget.setTabOrder(self.user_quota_btn, self.save_btn)
        QWidget.setTabOrder(self.save_btn, self.cancel_btn)

        self.retranslateUi(SettingsDialog)

        self.save_btn.setDefault(True)


        QMetaObject.connectSlotsByName(SettingsDialog)
    # setupUi

    def retranslateUi(self, SettingsDialog):
        SettingsDialog.setWindowTitle(QCoreApplication.translate("SettingsDialog", u"Settings", None))
        self.title_label.setText(QCoreApplication.translate("SettingsDialog", u"Settings", None))
        self.title_label.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"dialog-title", None))
        self.settings_card.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"card", None))
        self.section_heading.setText(QCoreApplication.translate("SettingsDialog", u"General & Storage", None))
        self.section_heading.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"section-eyebrow", None))
        self.label_debug.setText(QCoreApplication.translate("SettingsDialog", u"Diagnostics", None))
        self.label_debug.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"field-label", None))
        self.debug_enabled_checkbox.setText(QCoreApplication.translate("SettingsDialog", u"Debug logging", None))
        self.label_sharing.setText(QCoreApplication.translate("SettingsDialog", u"Sharing directory", None))
        self.label_sharing.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"field-label", None))
        self.sharing_dir_edit.setPlaceholderText(QCoreApplication.translate("SettingsDialog", u"e.g. C:\\sharing", None))
#if QT_CONFIG(tooltip)
        self.browse_dir_btn.setToolTip(QCoreApplication.translate("SettingsDialog", u"Select sharing directory", None))
#endif // QT_CONFIG(tooltip)
        self.browse_dir_btn.setText(QCoreApplication.translate("SettingsDialog", u"Browse...", None))
        self.browse_dir_btn.setProperty(u"variant", QCoreApplication.translate("SettingsDialog", u"compact", None))
        self.label_quota.setText(QCoreApplication.translate("SettingsDialog", u"Storage quota", None))
        self.label_quota.setProperty(u"role", QCoreApplication.translate("SettingsDialog", u"field-label", None))
#if QT_CONFIG(tooltip)
        self.user_quota_btn.setToolTip(QCoreApplication.translate("SettingsDialog", u"Open user storage quota configuration file", None))
#endif // QT_CONFIG(tooltip)
        self.user_quota_btn.setText(QCoreApplication.translate("SettingsDialog", u"Open Quota Config", None))
        self.user_quota_btn.setProperty(u"variant", QCoreApplication.translate("SettingsDialog", u"secondary", None))
        self.cancel_btn.setText(QCoreApplication.translate("SettingsDialog", u"Cancel", None))
        self.cancel_btn.setProperty(u"variant", QCoreApplication.translate("SettingsDialog", u"secondary", None))
        self.save_btn.setText(QCoreApplication.translate("SettingsDialog", u"Save", None))
        self.save_btn.setProperty(u"variant", QCoreApplication.translate("SettingsDialog", u"primary", None))
    # retranslateUi

