"""mvc.Command / MacroCommand / MiddlewarePipeline."""

import pytest

from src.mvc.command import Command, MacroCommand
from src.mvc.middleware import LoggingMiddleware, Middleware, MiddlewarePipeline


class Append(Command):
    def __init__(self, target, value, fail=False):
        self.target, self.value, self.fail = target, value, fail

    def execute(self):
        if self.fail:
            raise RuntimeError("boom")
        self.target.append(self.value)
        return self.value

    def undo(self):
        self.target.remove(self.value)

    def can_undo(self):
        return True


def test_macro_executes_in_order_and_undoes_in_reverse():
    items = []
    macro = MacroCommand([Append(items, 1), Append(items, 2)])
    assert macro.execute() == [1, 2]
    assert macro.can_undo()
    macro.undo()
    assert items == []


def test_macro_rolls_back_on_failure():
    items = []
    macro = MacroCommand([Append(items, 1), Append(items, 2), Append(items, 3, fail=True)])
    with pytest.raises(RuntimeError, match="boom"):
        macro.execute()
    assert items == []


def test_pipeline_runs_after_hooks_in_reverse_and_reraises():
    log = []

    class Tag(Middleware):
        def __init__(self, name):
            self.name = name

        def before(self, cmd):
            log.append(f"before:{self.name}")
            return True

        def after(self, cmd, result, error):
            log.append(f"after:{self.name}:{type(error).__name__ if error else result}")

    pipeline = MiddlewarePipeline()
    pipeline.add(Tag("outer"))
    pipeline.add(Tag("inner"))
    assert pipeline.run(Append([], 7), lambda: 7) == 7
    assert log == ["before:outer", "before:inner", "after:inner:7", "after:outer:7"]

    log.clear()
    with pytest.raises(RuntimeError):
        pipeline.run(Append([], 1, fail=True), Append([], 1, fail=True).execute)
    assert log[-1] == "after:outer:RuntimeError"


def test_pipeline_blocking_middleware_skips_execution():
    class Deny(Middleware):
        def before(self, cmd):
            return False

    executed = []
    pipeline = MiddlewarePipeline()
    pipeline.add(Deny())
    assert pipeline.run(Append([], 1), lambda: executed.append(1)) is None
    assert executed == []


def test_logging_middleware_writes_to_sink():
    lines = []
    pipeline = MiddlewarePipeline()
    pipeline.add(LoggingMiddleware(lines.append))
    pipeline.run(Append([], 1), lambda: 1)
    assert lines == ["[CMD] execute  Append", "[CMD] done     Append"]
