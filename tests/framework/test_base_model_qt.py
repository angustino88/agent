"""mvc.BaseMainModel: nested batches, tracked subscriptions and thread-safe undo/redo (needs QtCore)."""

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
pytest.importorskip("croniter")

from src.mvc.base_model import BaseMainModel, BaseModel  # noqa: E402
from src.mvc.command import Command  # noqa: E402
from src.mvc.event_bus import EventBus  # noqa: E402


class Counter(BaseModel):
    def init(self):
        self.value = 0
        self.seen = []
        self.bus_subscribe("counter.ping", self.on_ping)

    def on_ping(self, payload):
        self.seen.append(payload)


class AppModel(BaseMainModel):
    def _setup(self):
        self.counter = self._make(Counter)


class Increment(Command):
    def __init__(self, counter):
        self.counter = counter

    def execute(self):
        self.counter.value += 1
        return self.counter.value

    def undo(self):
        self.counter.value -= 1

    def can_undo(self):
        return True


@pytest.fixture
def app():
    _ = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    model = AppModel(EventBus())
    yield model
    model.teardown()
    model.bus.shutdown()


def test_nested_batch_flushes_once_at_outermost_exit(app):
    events = []
    app.bus.subscribe("counter.*", lambda p: events.append(p))
    with app.counter.batch():
        app.counter.set_field("value", 1)
        with app.counter.batch():
            app.counter.set_field("value", 2)
        assert events == []  # inner exit must not flush
        app.counter.set_field("value", 3)
    assert events == [1, 2, 3]


def test_tracked_bound_method_subscription_is_removed(app):
    app.bus.emit("counter.ping", 1)
    app.counter.bus_unsubscribe("counter.ping", app.counter.on_ping)
    app.bus.emit("counter.ping", 2)
    assert app.counter.seen == [1]
    assert app.counter._subscriptions == []


def test_undo_redo_round_trip(app):
    assert app.execute(Increment(app.counter)) == 1
    assert app.execute(Increment(app.counter)) == 2
    assert app.undo() and app.counter.value == 1
    assert app.redo() and app.counter.value == 2
    assert app.undo() and app.undo() and not app.undo()
    assert app.counter.value == 0 and app.can_redo


def test_failed_undo_keeps_history(app):
    class Fragile(Increment):
        def undo(self):
            raise RuntimeError("cannot undo")

    app.execute(Fragile(app.counter))
    with pytest.raises(RuntimeError):
        app.undo()
    assert app.can_undo and not app.can_redo
