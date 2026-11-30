"""Operator screens follow the Lab Mango role; booking refusals tell the user why."""

from datetime import datetime
from types import SimpleNamespace

import pytest

from src.app.model.backend_model import BackendModel
from src.app.model.types.booking import GENERIC_BOOKING_REFUSAL, BookingRefused
from src.core.agent_api import UserAccess, errors


class _Client:
    is_enrolled = True

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def check_user_access(self, username):
        self.calls.append(username)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _model(answers, *, supports=True):
    model = BackendModel()
    model._client = _Client(answers)
    model._logger = SimpleNamespace(warning=lambda *_: None, info=lambda *_: None)
    model.supports = lambda capability: supports and capability == "user_access"
    return model


def _access(is_known=True, is_operator=False):
    return UserAccess(username="x", is_known=is_known, is_active=is_known, is_lab_operator=is_operator)


def test_backend_answer_is_used_and_cached():
    model = _model([_access(is_operator=True)])
    assert model.lab_operator_status("Ann") is True
    assert model.lab_operator_status("ann") is True
    assert model._client.calls == ["ann"]  # one call; the name is lower-cased


def test_cache_expires(monkeypatch):
    model = _model([_access(is_operator=True), _access(is_operator=False)])
    assert model.lab_operator_status("ann") is True
    monkeypatch.setattr(BackendModel, "OPERATOR_TTL_S", -1)
    assert model.lab_operator_status("ann") is False  # role removed in Lab Mango


def test_unknown_user_is_left_to_the_local_list():
    assert _model([_access(is_known=False)]).lab_operator_status("adminlab") is None


def test_old_backend_or_failure_gives_no_answer():
    assert _model([], supports=False).lab_operator_status("ann") is None
    assert _model([errors.BackendUnreachable("down")]).lab_operator_status("ann") is None


def test_failure_keeps_the_last_answer(monkeypatch):
    model = _model([_access(is_operator=True), errors.BackendUnreachable("down")])
    assert model.lab_operator_status("ann") is True
    monkeypatch.setattr(BackendModel, "OPERATOR_TTL_S", -1)
    assert model.lab_operator_status("ann") is True


@pytest.mark.parametrize(
    "code, expected",
    [
        ("not_found", "No booking has this code"),
        ("wrong_computer", "another computer"),
        ("pending_approval", "waiting for approval"),
        ("check_in_window_closed", "Check-in closed"),
    ],
)
def test_refusal_messages_name_the_reason(code, expected):
    assert expected in str(BookingRefused(code, "server text"))


def test_not_started_says_when_to_come_back():
    refused = BookingRefused(
        "not_started", "", starts_at=datetime(2026, 11, 30, 14, 0), ends_at=datetime(2026, 11, 30, 15, 0)
    )
    assert "It starts at 2026-11-30 14:00" in str(refused)


def test_unknown_code_uses_the_backend_message_and_old_backends_the_generic_one():
    assert str(BookingRefused("new_reason", "Server says no.")) == "Server says no."
    assert str(BookingRefused()) == GENERIC_BOOKING_REFUSAL
    assert isinstance(BookingRefused(), PermissionError)
