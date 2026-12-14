"""mvc.EventBus: subscription semantics, wildcard routing, priorities and teardown."""

import gc
import threading

import pytest

from src.mvc.event_bus import EventBus
from src.mvc.event_def import EventDef


class _Listener:
    def __init__(self):
        self.calls = []

    def on_event(self, payload):
        self.calls.append(payload)


@pytest.fixture
def bus():
    bus = EventBus()
    yield bus
    bus.shutdown()


def test_subscribe_once_fires_a_single_time(bus):
    calls = []
    bus.subscribe_once("ready", calls.append)
    bus.emit("ready", 1)
    bus.emit("ready", 2)
    assert calls == [1]
    assert bus.subscriber_count("ready") == 0


def test_bound_method_can_be_unsubscribed(bus):
    listener = _Listener()
    bus.subscribe("tick", listener.on_event)
    bus.unsubscribe("tick", listener.on_event)  # a *new* bound-method object
    bus.emit("tick", 1)
    assert listener.calls == []
    assert "tick" not in bus.events()


def test_bound_method_is_deduplicated(bus):
    listener = _Listener()
    bus.subscribe("tick", listener.on_event)
    bus.subscribe("tick", listener.on_event)
    bus.emit("tick", "x")
    assert listener.calls == ["x"]


def test_weak_subscription_is_dropped_after_gc(bus):
    listener = _Listener()
    bus.subscribe("tick", listener.on_event, weak=True)
    del listener
    gc.collect()
    bus.emit("tick", 1)
    assert bus.subscriber_count("tick") == 0


def test_priority_orders_exact_and_wildcard_handlers_together(bus):
    order = []
    bus.subscribe("app.started", lambda _: order.append("exact-low"), priority=0)
    bus.subscribe("app.*", lambda _: order.append("wildcard-high"), priority=10)
    bus.subscribe("app.started", lambda _: order.append("exact-mid"), priority=5)
    bus.emit("app.started")
    assert order == ["wildcard-high", "exact-mid", "exact-low"]


def test_wildcards_are_case_sensitive_on_every_platform(bus):
    calls = []
    bus.subscribe("app.*", calls.append)
    bus.emit("APP.started", "upper")
    bus.emit("app.started", "lower")
    assert calls == ["lower"]


def test_handler_errors_are_isolated_and_reported(bus):
    errors, calls = [], []
    bus.set_error_handler(lambda event, handler, exc: errors.append((event, str(exc))))
    bus.subscribe("e", lambda _: 1 / 0, priority=1)
    bus.subscribe("e", calls.append)
    bus.emit("e", "ok")
    assert calls == ["ok"]
    assert errors == [("e", "division by zero")]


def test_event_def_validates_payload_type(bus):
    imported = EventDef("signals.imported", list)
    calls = []
    bus.subscribe(imported, calls.append)
    bus.emit(imported, ["a"])
    with pytest.raises(TypeError):
        bus.emit(imported, "not a list")
    assert calls == [["a"]]


def test_emit_collect_and_request(bus):
    bus.subscribe("sum", lambda xs: sum(xs))
    bus.subscribe("sum", lambda xs: len(xs))
    assert sorted(bus.emit_collect("sum", [1, 2, 3])) == [3, 6]

    bus.subscribe("get:answer", lambda msg: msg["future"].set_result(msg["payload"] * 2))
    assert bus.request("get:answer", 21) == 42


def test_emit_async_runs_off_thread(bus):
    seen = []
    bus.subscribe("work", lambda _: seen.append(threading.current_thread() is threading.main_thread()))
    bus.emit_async("work").result(timeout=2)
    assert seen == [False]


def test_once_handler_runs_once_under_concurrent_emits(bus):
    calls = []
    lock = threading.Lock()

    def handler(_):
        with lock:
            calls.append(1)

    bus.subscribe_once("race", handler)
    threads = [threading.Thread(target=bus.emit, args=("race",)) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == [1]
