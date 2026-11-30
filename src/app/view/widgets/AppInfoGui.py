# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'AppInfoGui.ui'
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
    QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget)
from qt_embedded import resources

class Ui_AppInfoDialog(object):
    def setupUi(self, AppInfoDialog):
        if not AppInfoDialog.objectName():
            AppInfoDialog.setObjectName(u"AppInfoDialog")
        AppInfoDialog.resize(490, 390)
        AppInfoDialog.setMinimumSize(QSize(460, 360))
        icon = QIcon()
        icon.addFile(u":/icons/mango.svg", QSize(), QIcon.Mode.Normal, QIcon.State.Off)
        AppInfoDialog.setWindowIcon(icon)
        self.root_layout = QVBoxLayout(AppInfoDialog)
        self.root_layout.setSpacing(0)
        self.root_layout.setObjectName(u"root_layout")
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.header_widget = QWidget(AppInfoDialog)
        self.header_widget.setObjectName(u"header_widget")
        self.header_layout = QHBoxLayout(self.header_widget)
        self.header_layout.setSpacing(14)
        self.header_layout.setObjectName(u"header_layout")
        self.header_layout.setContentsMargins(20, 16, 20, 16)
        self.icon_label = QLabel(self.header_widget)
        self.icon_label.setObjectName(u"icon_label")
        self.icon_label.setMinimumSize(QSize(46, 46))
        self.icon_label.setMaximumSize(QSize(46, 46))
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
        self.body_layout.setSpacing(12)
        self.body_layout.setObjectName(u"body_layout")
        self.body_layout.setContentsMargins(18, 16, 18, 16)
        self.details_card = QFrame(AppInfoDialog)
        self.details_card.setObjectName(u"details_card")
        self.details_card_layout = QVBoxLayout(self.details_card)
        self.details_card_layout.setSpacing(12)
        self.details_card_layout.setObjectName(u"details_card_layout")
        self.details_card_layout.setContentsMargins(18, 14, 18, 16)
        self.app_title_label = QLabel(self.details_card)
        self.app_title_label.setObjectName(u"app_title_label")

        self.details_card_layout.addWidget(self.app_title_label)

        self.details_form = QFormLayout()
        self.details_form.setObjectName(u"details_form")
        self.details_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.details_form.setFormAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        self.details_form.setHorizontalSpacing(18)
        self.details_form.setVerticalSpacing(10)
        self.details_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.label_build_mode = QLabel(self.details_card)
        self.label_build_mode.setObjectName(u"label_build_mode")
        self.label_build_mode.setMinimumSize(QSize(96, 0))
        self.label_build_mode.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.details_form.setWidget(0, QFormLayout.ItemRole.LabelRole, self.label_build_mode)

        self.build_mode_value = QLabel(self.details_card)
        self.build_mode_value.setObjectName(u"build_mode_value")
        self.build_mode_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.details_form.setWidget(0, QFormLayout.ItemRole.FieldRole, self.build_mode_value)

        self.label_build_date = QLabel(self.details_card)
        self.label_build_date.setObjectName(u"label_build_date")
        self.label_build_date.setMinimumSize(QSize(96, 0))
        self.label_build_date.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.details_form.setWidget(1, QFormLayout.ItemRole.LabelRole, self.label_build_date)

        self.build_date_value = QLabel(self.details_card)
        self.build_date_value.setObjectName(u"build_date_value")
        self.build_date_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.details_form.setWidget(1, QFormLayout.ItemRole.FieldRole, self.build_date_value)

        self.label_git_branch = QLabel(self.details_card)
        self.label_git_branch.setObjectName(u"label_git_branch")
        self.label_git_branch.setMinimumSize(QSize(96, 0))
        self.label_git_branch.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.details_form.setWidget(2, QFormLayout.ItemRole.LabelRole, self.label_git_branch)

        self.git_branch_value = QLabel(self.details_card)
        self.git_branch_value.setObjectName(u"git_branch_value")
        self.git_branch_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.details_form.setWidget(2, QFormLayout.ItemRole.FieldRole, self.git_branch_value)

        self.label_git_commit = QLabel(self.details_card)
        self.label_git_commit.setObjectName(u"label_git_commit")
        self.label_git_commit.setMinimumSize(QSize(96, 0))
        self.label_git_commit.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.details_form.setWidget(3, QFormLayout.ItemRole.LabelRole, self.label_git_commit)

        self.git_commit_value = QLabel(self.details_card)
        self.git_commit_value.setObjectName(u"git_commit_value")
        self.git_commit_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.details_form.setWidget(3, QFormLayout.ItemRole.FieldRole, self.git_commit_value)

        self.label_agent_uid = QLabel(self.details_card)
        self.label_agent_uid.setObjectName(u"label_agent_uid")
        self.label_agent_uid.setMinimumSize(QSize(96, 0))
        self.label_agent_uid.setAlignment(Qt.AlignmentFlag.AlignLeading|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)

        self.details_form.setWidget(4, QFormLayout.ItemRole.LabelRole, self.label_agent_uid)

        self.agent_uid_value = QLabel(self.details_card)
        self.agent_uid_value.setObjectName(u"agent_uid_value")
        self.agent_uid_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.details_form.setWidget(4, QFormLayout.ItemRole.FieldRole, self.agent_uid_value)


        self.details_card_layout.addLayout(self.details_form)


        self.body_layout.addWidget(self.details_card)

        self.copyright_label = QLabel(AppInfoDialog)
        self.copyright_label.setObjectName(u"copyright_label")

        self.body_layout.addWidget(self.copyright_label)

        self.body_bottom_spacer = QSpacerItem(20, 6, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)

        self.body_layout.addItem(self.body_bottom_spacer)

        self.footer_layout = QHBoxLayout()
        self.footer_layout.setSpacing(8)
        self.footer_layout.setObjectName(u"footer_layout")
        self.copy_btn = QPushButton(AppInfoDialog)
        self.copy_btn.setObjectName(u"copy_btn")
        self.copy_btn.setAutoDefault(False)

        self.footer_layout.addWidget(self.copy_btn)

        self.footer_spacer = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.footer_layout.addItem(self.footer_spacer)

        self.close_btn = QPushButton(AppInfoDialog)
        self.close_btn.setObjectName(u"close_btn")
        self.close_btn.setAutoDefault(False)

        self.footer_layout.addWidget(self.close_btn)


        self.body_layout.addLayout(self.footer_layout)


        self.root_layout.addLayout(self.body_layout)

        QWidget.setTabOrder(self.close_btn, self.copy_btn)

        self.retranslateUi(AppInfoDialog)

        QMetaObject.connectSlotsByName(AppInfoDialog)
    # setupUi

    def retranslateUi(self, AppInfoDialog):
        AppInfoDialog.setWindowTitle(QCoreApplication.translate("AppInfoDialog", u"About Lab Mango", None))
        self.header_widget.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"header", None))
        self.name_label.setText(QCoreApplication.translate("AppInfoDialog", u"Lab Mango Agent", None))
        self.name_label.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"dialog-title", None))
        self.version_label.setText(QCoreApplication.translate("AppInfoDialog", u"Version", None))
        self.version_label.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.details_card.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"card", None))
        self.app_title_label.setText(QCoreApplication.translate("AppInfoDialog", u"Build Details", None))
        self.app_title_label.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"section-eyebrow", None))
        self.label_build_mode.setText(QCoreApplication.translate("AppInfoDialog", u"Build Mode", None))
        self.label_build_mode.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.build_mode_value.setText(QCoreApplication.translate("AppInfoDialog", u"-", None))
        self.label_build_date.setText(QCoreApplication.translate("AppInfoDialog", u"Build Date", None))
        self.label_build_date.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.build_date_value.setText(QCoreApplication.translate("AppInfoDialog", u"-", None))
        self.label_git_branch.setText(QCoreApplication.translate("AppInfoDialog", u"Git Branch", None))
        self.label_git_branch.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.git_branch_value.setText(QCoreApplication.translate("AppInfoDialog", u"-", None))
        self.label_git_commit.setText(QCoreApplication.translate("AppInfoDialog", u"Git Commit", None))
        self.label_git_commit.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.git_commit_value.setText(QCoreApplication.translate("AppInfoDialog", u"-", None))
        self.git_commit_value.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"value", None))
        self.label_agent_uid.setText(QCoreApplication.translate("AppInfoDialog", u"Agent UID", None))
        self.label_agent_uid.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.agent_uid_value.setText(QCoreApplication.translate("AppInfoDialog", u"-", None))
        self.agent_uid_value.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"value", None))
        self.copyright_label.setText(QCoreApplication.translate("AppInfoDialog", u"\u00a9 Lab Mango. All rights reserved.", None))
        self.copyright_label.setProperty(u"role", QCoreApplication.translate("AppInfoDialog", u"hint", None))
        self.copy_btn.setText(QCoreApplication.translate("AppInfoDialog", u"Copy Details", None))
        self.copy_btn.setProperty(u"variant", QCoreApplication.translate("AppInfoDialog", u"secondary", None))
        self.close_btn.setText(QCoreApplication.translate("AppInfoDialog", u"Close", None))
        self.close_btn.setProperty(u"variant", QCoreApplication.translate("AppInfoDialog", u"secondary", None))
    # retranslateUi

