"""Sequence numbers of reports: the time in milliseconds, so they keep increasing without any stored state."""

_MAX_LEAD_MS = 9 * 60 * 1000  # the backend refuses numbers more than ten minutes ahead of its time


def next_sequence(last: int, now: float) -> int:
    """The number after ``last`` at the time ``now`` (seconds)."""
    now_ms = int(now * 1000)
    if last > now_ms + _MAX_LEAD_MS:
        last = 0  # taken while this computer's clock was ahead
    return max(last + 1, now_ms)
