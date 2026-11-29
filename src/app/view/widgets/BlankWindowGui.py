# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'BlankWindowGui.ui'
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
from PySide6.QtWidgets import (QApplication, QDialog, QSizePolicy, QVBoxLayout,
    QWidget)
from qt_embedded import resources

class Ui_BlankDialog(object):
    def setupUi(self, BlankDialog):
        if not BlankDialog.objectName():
            BlankDialog.setObjectName(u"BlankDialog")
        BlankDialog.resize(640, 400)
        self.blank_layout = QVBoxLayout(BlankDialog)
        self.blank_layout.setObjectName(u"blank_layout")

        self.retranslateUi(BlankDialog)

        QMetaObject.connectSlotsByName(BlankDialog)
    # setupUi

    def retranslateUi(self, BlankDialog):
        BlankDialog.setWindowTitle(QCoreApplication.translate("BlankDialog", u"Lab Mango", None))
    # retranslateUi

