"""Typed actions beyond restart: per-action checks, how each is carried out, and what is reported."""

from __future__ import annotations
import json

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.core.agent_api import errors
from src.core.commands import CommandExecutor, Phase, RejectReason
from src.core.commands.actions import OsActions
from src.core.commands.os_hooks import ActionResult, notify_text, read_log_tail
from tests.commands.helpers import AGENT_UID, BACKEND_KEY, KEY_ID, SIGNER, make_envelope, public_text
from tests.commands.test_executor import FakeClient

T0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)
BOOT_BEFORE = datetime(2026, 12, 21, 8, 0, 0, tzinfo=timezone.utc)


class Fakes:
    """The OS side, recorded."""

    def __init__(self):
        self.now = T0
        self.boot = BOOT_BEFORE
        self.process_start = T0 - timedelta(hours=1)
        self.calls: list[tuple] = []
        self.scheduled: list[tuple[float, object]] = []
        self.lock_result = ActionResult(True)
        self.logoff_result = ActionResult(True)

    def actions(self, **overrides) -> OsActions:
        def power(name):
            def run(delay, message):
                self.calls.append((name, delay, message))
                return True, ""

            return run

        def record(name, result):
            def run(*args):
                self.calls.append((name, *args))
                return result() if callable(result) else result

            return run

        base = {
            "restart": power("restart"),
            "shutdown": power("shutdown"),
            "warn_user": record("warn", ActionResult(True)),
            "logoff": record("logoff", lambda: self.logoff_result),
            "lock": record("lock", lambda: self.lock_result),
            "restart_agent": record("restart_agent", ActionResult(True)),
            "process_started_at": lambda: self.process_start,
            "collect_logs": record("collect_logs", {"lines": ["a", "b"], "is_truncated": False}),
            "list_processes": record(
                "list_processes", {"processes": [{"pid": 4, "name": "System"}], "is_truncated": False}
            ),
        }
        base.update(overrides)
        return OsActions(**base)


@pytest.fixture
def fakes():
    return Fakes()


@pytest.fixture
def client():
    return FakeClient()


def make(tmp_path, fakes, client, **overrides) -> CommandExecutor:
    return CommandExecutor(
        client,
        tmp_path,
        agent_uid=AGENT_UID,
        backend_key=BACKEND_KEY,
        pinned_keys=lambda: {KEY_ID: public_text(SIGNER)},
        server_now=lambda: fakes.now,
        boot_time=lambda: fakes.boot,
        actions=fakes.actions(**overrides),
        clock=lambda: fakes.now,
        scheduler=lambda delay, callback: fakes.scheduled.append((delay, callback)),
    )


def envelope(action: str, params: dict) -> dict:
    raw = make_envelope(issued=T0 - timedelta(seconds=5), action=action, params=params)
    raw.pop("_key")
    return raw


def bodies(client, status):
    return [body for _, body, _ in client.reports if body["status"] == status]


# --- verification ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "params"),
    [
        ("lock", {"delay_seconds": 30}),
        ("list_processes", {"lines": 5}),
        ("collect_logs", {"lines": 0}),
        ("collect_logs", {"lines": True}),
        ("restart_agent", {"notify_message": "x"}),
        ("format_disk", {}),
    ],
)
def test_unexpected_parameters_and_unknown_actions_are_refused(tmp_path, fakes, client, action, params):
    outcome = make(tmp_path, fakes, client).handle(envelope(action, params))
    assert outcome.status == "rejected_by_agent"
    assert outcome.result_code in (RejectReason.INVALID_PARAMS, RejectReason.UNSUPPORTED_ACTION)
    assert fakes.calls == []
    assert client.statuses() == ["rejected_by_agent"]


# --- each action ---------------------------------------------------------------------------------------------------


def test_shutdown_is_scheduled_after_the_ack_and_reports_reboot_pending(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    outcome = executor.handle(envelope("shutdown", {"delay_seconds": 60, "notify_message": "Closing"}))
    assert outcome.status == Phase.RESTARTING
    assert client.statuses() == ["acked", "reboot_pending"]
    assert fakes.calls == [("shutdown", 60, "Closing")]
    # Still running after delay + 5 min: the shutdown did not happen.
    fakes.now = T0 + timedelta(minutes=7)
    assert executor.resume().result_code == "shutdown_did_not_happen"


def test_shutdown_powered_on_later_reports_succeeded(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("shutdown", {"delay_seconds": 30}))
    fakes.boot = T0 + timedelta(hours=2)
    fakes.now = T0 + timedelta(hours=2, minutes=1)
    # The backend may already have confirmed it by silence; a 409 just closes it here.
    client.fail["succeeded"] = errors.Conflict("closed", status=409, code="invalid_transition")
    outcome = executor.resume()
    assert outcome.status == "succeeded"
    assert executor.load_checkpoint() is None


def test_logoff_warns_now_and_logs_off_when_the_timer_fires(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    outcome = executor.handle(envelope("logoff", {"delay_seconds": 45, "notify_message": ""}))
    assert outcome.status == Phase.RUNNING
    assert fakes.calls == [("warn", notify_text("", 45, "logoff"), 45)]
    assert [delay for delay, _ in fakes.scheduled] == [45.0]
    assert executor.resume() is None  # not due yet: nothing reported

    fakes.scheduled[0][1]()  # the timer fires

    assert ("logoff",) in fakes.calls
    assert client.statuses() == ["acked", "succeeded"]
    assert executor.load_checkpoint() is None


def test_logoff_runs_once_even_if_the_timer_and_resume_both_fire(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("logoff", {"delay_seconds": 10}))
    fakes.now = T0 + timedelta(seconds=11)
    executor.resume()
    fakes.scheduled[0][1]()
    assert fakes.calls.count(("logoff",)) == 1
    assert len(bodies(client, "succeeded")) == 1


def test_logoff_after_an_agent_restart_is_done_by_resume(tmp_path, fakes, client):
    make(tmp_path, fakes, client).handle(envelope("logoff", {"delay_seconds": 30}))
    restarted = make(tmp_path, fakes, client)  # the timer died with the old process
    fakes.now = T0 + timedelta(seconds=31)
    assert restarted.resume().status == "succeeded"
    assert fakes.calls.count(("logoff",)) == 1


def test_lock_reports_what_windows_said(tmp_path, fakes, client):
    fakes.lock_result = ActionResult(False, "session_still_active")
    outcome = make(tmp_path, fakes, client).handle(envelope("lock", {}))
    assert outcome.status == "failed"
    assert bodies(client, "failed") == [{"status": "failed", "result_code": "session_still_active"}]


def test_lock_with_nobody_signed_in_succeeds(tmp_path, fakes, client):
    fakes.lock_result = ActionResult(True, "nobody_signed_in")
    make(tmp_path, fakes, client).handle(envelope("lock", {}))
    assert bodies(client, "succeeded") == [{"status": "succeeded", "result_code": "nobody_signed_in"}]


def test_collect_logs_returns_the_lines_it_was_asked_for(tmp_path, fakes, client):
    make(tmp_path, fakes, client).handle(envelope("collect_logs", {"lines": 200}))
    assert ("collect_logs", 200) in fakes.calls
    assert bodies(client, "succeeded") == [
        {"status": "succeeded", "result": {"lines": ["a", "b"], "is_truncated": False}}
    ]


def test_list_processes_returns_the_list(tmp_path, fakes, client):
    make(tmp_path, fakes, client).handle(envelope("list_processes", {}))
    assert bodies(client, "succeeded")[0]["result"]["processes"] == [{"pid": 4, "name": "System"}]


def test_a_failing_read_is_a_failed_command_not_a_crash(tmp_path, fakes, client):
    def broken(_lines):
        raise PermissionError("denied")

    outcome = make(tmp_path, fakes, client, collect_logs=broken).handle(envelope("collect_logs", {"lines": 10}))
    assert outcome.status == "failed"
    assert bodies(client, "failed") == [
        {"status": "failed", "result_code": "collect_logs_failed", "detail": "PermissionError"}
    ]


def test_a_lost_result_report_is_resent_with_the_same_body(tmp_path, fakes, client):
    client.fail["succeeded"] = errors.AgentApiError("down", status=503)
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("list_processes", {}))
    assert executor.load_checkpoint() is not None
    executor.resume()
    first, second = bodies(client, "succeeded")
    assert first == second
    keys = [key for _, body, key in client.reports if body["status"] == "succeeded"]
    assert keys[0] == keys[1]
    assert executor.load_checkpoint() is None
    assert fakes.calls.count(("list_processes",)) == 1


def test_restart_agent_exits_and_the_new_process_reports(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    outcome = executor.handle(envelope("restart_agent", {}))
    assert outcome.status == Phase.RUNNING
    assert ("restart_agent",) in fakes.calls
    assert client.statuses() == ["acked"]

    fakes.process_start = T0 + timedelta(seconds=8)  # started again by the service manager
    fakes.now = T0 + timedelta(seconds=20)
    assert make(tmp_path, fakes, client).resume().status == "succeeded"
    assert bodies(client, "succeeded") == [{"status": "succeeded", "result_code": "agent_restarted"}]


def test_restart_agent_that_never_restarted_fails(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("restart_agent", {}))
    fakes.now = T0 + timedelta(minutes=6)
    assert executor.resume().result_code == "restart_agent_did_not_happen"


def test_restart_agent_outside_the_service_host_is_refused_after_the_ack(tmp_path, fakes, client):
    make(tmp_path, fakes, client, restart_agent=None).handle(envelope("restart_agent", {}))
    assert bodies(client, "failed") == [{"status": "failed", "result_code": "not_running_as_service"}]


def test_an_action_the_os_cannot_do_fails_cleanly(tmp_path, fakes, client):
    make(tmp_path, fakes, client, lock=None).handle(envelope("lock", {}))
    assert bodies(client, "failed") == [{"status": "failed", "result_code": "action_unavailable"}]


def test_cancel_wins_before_any_action_runs(tmp_path, fakes, client):
    client.fail["acked"] = errors.Conflict("cancelled", status=409, code="invalid_transition")
    make(tmp_path, fakes, client).handle(envelope("list_processes", {}))
    assert fakes.calls == []
    assert client.statuses() == ["acked"]


# --- os helpers that run anywhere ---------------------------------------------------------------------------------


def test_read_log_tail_returns_the_last_lines(tmp_path: Path):
    log = tmp_path / "agent.log"
    log.write_text("".join(f"line {n}\n" for n in range(1, 2001)), encoding="utf-8")
    tail = read_log_tail(log, 3)
    assert tail == {"lines": ["line 1998", "line 1999", "line 2000"], "is_truncated": True}
    assert read_log_tail(log, 5000)["lines"][0] == "line 1"


def test_read_log_tail_caps_the_characters(tmp_path: Path):
    log = tmp_path / "agent.log"
    log.write_text("x" * 100 + "\n" + "y" * 100 + "\n", encoding="utf-8")
    tail = read_log_tail(log, 10, max_chars=150)
    assert tail == {"lines": ["y" * 100], "is_truncated": True}


def test_notify_text_defaults_per_action():
    assert "shuts this computer down in 30" in notify_text("", 30, "shutdown")
    assert "signs you out" in notify_text(" ", 20, "logoff")
    assert notify_text("Bye\x07", 20, "logoff") == "Bye"


def test_logoff_is_not_repeated_while_its_report_is_still_unsent(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("logoff", {"delay_seconds": 10}))
    client.fail["succeeded"] = errors.AgentApiError("down", status=503)
    fakes.now = T0 + timedelta(seconds=11)
    executor.resume()  # logs off, the report fails, the result waits in the checkpoint
    assert executor.load_checkpoint().final_report == {"status": "succeeded"}

    fakes.scheduled[0][1]()  # the timer fires afterwards

    assert fakes.calls.count(("logoff",)) == 1
    executor.resume()  # the next cycle resends the stored result
    assert executor.load_checkpoint() is None
    assert fakes.calls.count(("logoff",)) == 1


def test_a_late_logoff_is_dropped_instead_of_signing_out_the_next_user(tmp_path, fakes, client):
    make(tmp_path, fakes, client).handle(envelope("logoff", {"delay_seconds": 30}))
    fakes.now = T0 + timedelta(minutes=10)
    outcome = make(tmp_path, fakes, client).resume()
    assert (outcome.status, bodies(client, "failed")[0]["result_code"]) == ("failed", "interrupted")
    assert ("logoff",) not in fakes.calls


def test_a_logoff_overtaken_by_a_computer_restart_counts_as_done(tmp_path, fakes, client):
    make(tmp_path, fakes, client).handle(envelope("logoff", {"delay_seconds": 30}))
    fakes.now = T0 + timedelta(days=3)
    fakes.boot = fakes.now - timedelta(minutes=5)
    make(tmp_path, fakes, client).resume()
    assert bodies(client, "succeeded")[0]["result_code"] == "signed_out_by_restart"
    assert ("logoff",) not in fakes.calls


def test_a_logoff_cut_short_is_not_repeated(tmp_path, fakes, client):
    class Killed(BaseException):
        pass

    def die():
        fakes.calls.append(("logoff",))
        raise Killed

    executor = make(tmp_path, fakes, client, logoff=die)
    executor.handle(envelope("logoff", {"delay_seconds": 10}))
    fakes.now = T0 + timedelta(seconds=11)
    with pytest.raises(Killed):
        executor.resume()

    assert make(tmp_path, fakes, client).resume().status == "failed"
    assert fakes.calls.count(("logoff",)) == 1


def test_a_stale_logoff_timer_does_not_touch_the_next_command(tmp_path, fakes, client):
    executor = make(tmp_path, fakes, client)
    executor.handle(envelope("logoff", {"delay_seconds": 10}))
    fakes.now = T0 + timedelta(seconds=11)
    executor.resume()
    executor.handle(envelope("logoff", {"delay_seconds": 60}))
    fakes.scheduled[0][1]()  # the first command's timer
    assert fakes.calls.count(("logoff",)) == 1


def test_logs_fit_the_result_limit_as_json_and_hold_no_nul(tmp_path):
    path = tmp_path / "agent.log"
    path.write_text("\n".join('{"level":"INFO","msg":"a\\\\b"}' for _ in range(5000)), encoding="utf-8")
    result = read_log_tail(path, 5000, max_chars=100_000)
    assert result["is_truncated"] and result["lines"]
    assert len(json.dumps(result["lines"], ensure_ascii=False)) <= 100_000

    path.write_bytes(b"first\n\x00\x00\x00last")
    assert read_log_tail(path, 10)["lines"] == ["first", "last"]
