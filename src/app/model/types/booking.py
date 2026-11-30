from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


BOOKING_CODE_PREFIX = "BOOKING-"  # backend-generated codes: "BOOKING-" + 14 hex characters


def parse_booking_code(text: str) -> Optional[str]:
    """The booking code typed on the login screen; ``None`` when the text is a username.

    Only the prefix is normalised: the backend matches codes exactly, so the rest is kept as typed.
    """
    text = (text or "").strip()
    if not text.upper().startswith(BOOKING_CODE_PREFIX) or len(text) == len(BOOKING_CODE_PREFIX):
        return None
    return BOOKING_CODE_PREFIX + text[len(BOOKING_CODE_PREFIX) :]


class BookingStatus(str, Enum):
    """Bench booking status, as the backend's ``BookingStatus``."""

    RESERVED = "reserved"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass(frozen=True)
class Booking:
    """A bench booking as the agent API returns it (``/agent/bookings/actions/*``).

    Identified by its code only. The backend checks approval, the computer's bench and the time
    window, so a booking returned here is eligible on this computer. Times are naive local time.
    """

    booking_code: str
    booked_for: str
    starts_at: Optional[datetime]
    ends_at: Optional[datetime]
    status: BookingStatus = BookingStatus.RESERVED


# Why the backend refused a booking code at login (``refusal.code`` of validate / check-in), with
# what the user should do. The backend's own message is used for a code this agent does not know.
BOOKING_REFUSAL_HINTS = {
    "not_found": "No booking has this code. Check the code and try again.",
    "computer_not_placed": "This computer is not assigned to a bench yet. Contact a lab operator.",
    "wrong_computer": "This booking is for another computer. Sign in on the computer you booked.",
    "pending_approval": "This booking is still waiting for approval.",
    "rejected": "This booking was rejected. See the booking in the web app.",
    "cancelled": "This booking was cancelled.",
    "completed": "This booking has already ended.",
    "expired": "This booking expired because nobody checked in within 10 minutes of its start.",
    "not_started": "This booking has not started yet.",
    "check_in_window_closed": "Check-in closed 10 minutes after the booking started.",
    "ended": "This booking has already ended.",
}
GENERIC_BOOKING_REFUSAL = (
    "This booking code cannot be used on this computer now.\n"
    "Check the code, that the booking is approved, and its start time."
)


class BookingRefused(PermissionError):
    """The backend refused a booking code at login; ``code`` is its reason (empty from older backends).

    ``starts_at`` / ``ends_at`` (naive local time) are set only for a booking on this computer's bench.
    """

    def __init__(
        self,
        code: str = "",
        message: str = "",
        starts_at: Optional[datetime] = None,
        ends_at: Optional[datetime] = None,
    ):
        self.code = code
        self.starts_at = starts_at
        self.ends_at = ends_at
        self.message = self._readable(code, message)
        super().__init__(self.message)

    def _readable(self, code: str, message: str) -> str:
        text = BOOKING_REFUSAL_HINTS.get(code) or message or GENERIC_BOOKING_REFUSAL
        if code == "not_started" and self.starts_at is not None:
            text += f"\nIt starts at {self.starts_at:%Y-%m-%d %H:%M}. Sign in again then."
        elif self.starts_at is not None and self.ends_at is not None:
            text += f"\nBooking: {self.starts_at:%Y-%m-%d %H:%M} - {self.ends_at:%H:%M}"
        return text


class BookingAction(str, Enum):
    """What the agent can do to a running booking; values are the labels shown to the user."""

    EXTEND = "Extend booking"
    COMPLETE = "End booking now"
