from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QDateTime
from PySide6.QtWidgets import QDialog

from src.app.model.types.booking import BookingAction
from src.app.view.widgets.BookingUpdateGui import Ui_BookingUpdateDialog
from src.mvc.base_view import BaseView
from src.mvc.event_logger import log_events
from src.utils.dialog_layout import fit_dialog_height
from src.utils.metaclass import metaclass_factory


def _repolish(widget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


@log_events("showEvent", "closeEvent", logger_name="view.logger")
class BookingUpdateView(QDialog, BaseView, metaclass=metaclass_factory(QDialog, BaseView)):
    def __init__(self):
        super().__init__()
        self.ui = Ui_BookingUpdateDialog()
        self.ui.setupUi(self)
        self.ui.validation_label.hide()
        self.ui.booking_status_combo.currentIndexChanged.connect(lambda _: self._on_action_changed())
        self.ui.to_datetime_edit.dateTimeChanged.connect(lambda _: self._validate())

    def init(self):
        self.ui.booking_status_combo.clear()
        for action in BookingAction:
            self.ui.booking_status_combo.addItem(action.value, action)
        self.set_minimum_ends_at_now()
        self._on_action_changed()

    # ------------------------------------------------------------------ internals

    def _on_action_changed(self) -> None:
        is_extend = self.get_action() is BookingAction.EXTEND
        self.ui.to_datetime_edit.setEnabled(is_extend)
        self.ui.update_btn.setText("Extend Booking" if is_extend else "End Booking")
        self.ui.update_btn.setProperty("variant", "primary" if is_extend else "danger")
        _repolish(self.ui.update_btn)
        self._validate()

    def _validate(self) -> bool:
        is_extend = self.get_action() is BookingAction.EXTEND
        ok = True
        message = ""
        if is_extend and self.ui.to_datetime_edit.dateTime() <= self.ui.from_datetime_edit.dateTime():
            ok = False
            message = "End time must be later than the booking start time."
        self.ui.to_datetime_edit.setProperty("invalid", not ok)
        _repolish(self.ui.to_datetime_edit)
        self.ui.validation_label.setText(message)
        self.ui.validation_label.setVisible(not ok)
        fit_dialog_height(self)
        self.ui.update_btn.setEnabled(ok)
        return ok

    @staticmethod
    def _to_qt(value: datetime) -> QDateTime:
        return QDateTime.fromSecsSinceEpoch(int(value.timestamp()))

    # ------------------------------------------------------------------ API

    def set_minimum_ends_at_now(self) -> None:
        self.ui.to_datetime_edit.setMinimumDateTime(QDateTime.currentDateTime())

    def set_window(self, starts_at: datetime | None, ends_at: datetime | None) -> None:
        if starts_at:
            self.ui.from_datetime_edit.setDateTime(self._to_qt(starts_at))
        if ends_at:
            self.ui.to_datetime_edit.setDateTime(self._to_qt(ends_at))
        self._validate()

    def set_action(self, action: BookingAction) -> None:
        index = self.ui.booking_status_combo.findData(action)
        if index >= 0:
            self.ui.booking_status_combo.setCurrentIndex(index)
        self._on_action_changed()

    def get_action(self) -> BookingAction:
        # Qt returns item data of a ``str`` enum as a plain ``str``: convert it back, or an identity
        # check against BookingAction.EXTEND fails (end time disabled, Update would end the booking).
        data = self.ui.booking_status_combo.currentData()
        try:
            return BookingAction(data)
        except ValueError:
            return BookingAction.EXTEND

    def get_ends_at(self) -> datetime | None:
        """The chosen end time (naive local time), or ``None`` when it is not after the start."""
        return self.ui.to_datetime_edit.dateTime().toPython() if self._validate() else None

    def set_update_enabled(self, enabled: bool) -> None:
        self.ui.update_btn.setEnabled(enabled)
