"""mvc.Signal: weak slots, disconnect, blocking and emit-time mutation."""

import gc

import pytest

from src.mvc.signal import Signal


class _Receiver:
    def __init__(self):
        self.values = []

    def slot(self, value):
        self.values.append(value)


def test_bound_method_slot_disconnects():
    signal, receiver = Signal(int), _Receiver()
    signal.connect(receiver.slot)
    assert signal.disconnect(receiver.slot) is True
    signal.emit(1)
    assert receiver.values == []
    assert signal.disconnect(receiver.slot) is False


def test_connect_is_idempotent():
    signal, receiver = Signal(), _Receiver()
    signal.connect(receiver.slot)
    signal.connect(receiver.slot)
    signal.emit("x")
    assert receiver.values == ["x"]
    assert signal.slot_count == 1


def test_bound_slots_are_weak():
    signal, receiver = Signal(), _Receiver()
    signal.connect(receiver.slot)
    del receiver
    gc.collect()
    signal.emit("x")
    assert signal.slot_count == 0


def test_slot_may_disconnect_itself_during_emit():
    signal = Signal()
    calls = []

    def once(value):
        calls.append(value)
        signal.disconnect(once)

    signal.connect(once)
    signal.connect(calls.append)
    signal.emit(1)
    signal.emit(2)
    assert calls == [1, 1, 2]


def test_slot_connected_during_emit_is_kept():
    signal = Signal()
    late = []

    def connect_late(_):
        signal.connect(late.append)

    signal.connect(connect_late)
    signal.emit(1)
    signal.emit(2)
    assert late == [2]


def test_blocked_is_nesting_safe():
    signal, calls = Signal(), []
    signal.connect(calls.append)
    with signal.blocked():
        with signal.blocked():
            signal.emit(1)
        signal.emit(2)  # still inside the outer block
    signal.emit(3)
    assert calls == [3]


def test_type_checking():
    signal = Signal(int, str)
    with pytest.raises(TypeError):
        signal.emit(1)
    with pytest.raises(TypeError):
        signal.emit("1", "a")
