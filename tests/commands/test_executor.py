"""CommandExecutor: ack before restart, cancel wins, never twice, result reported after the reboot."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from src.core.agent_api import errors
from src.core.commands import CommandExecutor, Phase, RejectReason
from tests.commands.helpers import AGENT_UID, BACKEND_KEY, KEY_ID, SIGNER, make_envelope, public_text

T0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)
BOOT_BEFORE = datetime(2026, 12, 21, 8, 0, 0, tzinfo=timezone.utc)


class FakeClient:
    def __init__(self):
        self.reports: list[tuple[str, dict, str]] = []
        self.fail: dict[str, Exception] = {}  # status -> error to raise once

    def report_command(self, command_id, body, *, idempotency_key):
        self.reports.append((command_id, dict(body), str(idempotency_key)))
        error = self.fail.pop(body["status"], None)
        if error is not None:
            raise error
        return {"command_id": command_id, "status": {"value": body["status"]}}

    def statuses(self):
        return [body["status"] for _, body, _ in self.reports]


class World:
    """Clock, boot time and restart calls the executor sees."""

    def __init__(self):
        self.now = T0
        self.boot = BOOT_BEFORE
        self.restarts: list[tuple[int, str]] = []
        self.restart_result = (True, "")
        self.server_offset_known = True


@pytest.fixture
def world():
    return World()


@pytest.fixture
def client():
    return FakeClient()


@pytest.fixture
def executor(tmp_path, world, client):
    return make_executor(tmp_path, world, client)


def make_executor(tmp_path, world, client, keys=None):
    def restarter(delay, message):
        world.restarts.append((delay, message))
        return world.restart_result

    return CommandExecutor(
        client,
        tmp_path,
        agent_uid=AGENT_UID,
        backend_key=BACKEND_KEY,
        pinned_keys=lambda: keys if keys is not None else {KEY_ID: public_text(SIGNER)},
        server_now=lambda: world.now if world.server_offset_known else None,
        boot_time=lambda: world.boot,
        restarter=restarter,
        clock=lambda: world.now,
    )


def envelope(**kwargs):
    raw = make_envelope(issued=T0 - timedelta(seconds=5), **kwargs)
    raw.pop("_key")
    return raw


def test_acks_then_restarts_and_reports_success_after_the_reboot(executor, client, world):
    raw = envelope()

    outcome = executor.handle(raw)

    assert outcome.status == Phase.RESTARTING
    assert client.statuses() == ["acked", "reboot_pending"]
    assert client.reports[1][1]["boot_time"] == "2026-12-21T08:00:00Z"
    assert world.restarts == [(30, "Restart for maintenance")]
    assert executor.load_checkpoint().phase == Phase.RESTARTING

    # Before the reboot nothing is reported.
    world.now = T0 + timedelta(seconds=20)
    assert executor.resume() is None
    # After the reboot (new process, same files).
    world.boot = T0 + timedelta(seconds=60)
    world.now = T0 + timedelta(seconds=90)
    done = executor.resume()

    assert done.status == "succeeded"
    assert client.reports[-1][1] == {"status": "succeeded", "boot_time": "2026-12-21T10:01:00Z"}
    assert executor.load_checkpoint() is None
    assert executor.resume() is None


def test_checkpoint_is_written_before_the_ack_is_sent(executor, client, world):
    seen = []
    original = client.report_command

    def spy(command_id, body, *, idempotency_key):
        if body["status"] == "acked":
            seen.append(executor.load_checkpoint())
        return original(command_id, body, idempotency_key=idempotency_key)

    client.report_command = spy
    executor.handle(envelope())
    assert seen and seen[0].phase == Phase.ACKING and seen[0].pre_boot == "2026-12-21T08:00:00Z"


def test_cancel_that_wins_the_race_stops_the_restart(executor, client, world):
    client.fail["acked"] = errors.Conflict("cancelled", status=409, code="invalid_transition")

    outcome = executor.handle(envelope())

    assert outcome.status == "not_acked"
    assert world.restarts == []
    assert executor.load_checkpoint() is None


def test_unanswered_ack_keeps_the_checkpoint_and_retries_without_restarting(executor, client, world):
    raw = envelope()
    client.fail["acked"] = errors.BackendUnreachable("down")

    assert executor.handle(raw).status == Phase.ACKING
    assert world.restarts == []

    retried = executor.handle(raw)  # the claim within the lease returns the same envelope

    assert retried.status == Phase.RESTARTING
    assert len(world.restarts) == 1
    ack_keys = [key for _, body, key in client.reports if body["status"] == "acked"]
    assert len(ack_keys) == 2 and ack_keys[0] == ack_keys[1]  # same Idempotency-Key on retry


def test_ack_attempt_is_dropped_once_the_command_expires(executor, client, world):
    raw = envelope()
    client.fail["acked"] = errors.BackendUnreachable("down")
    executor.handle(raw)

    world.now = T0 + timedelta(minutes=6)
    assert executor.resume().status == "expired_before_ack"
    assert executor.load_checkpoint() is None
    assert world.restarts == []


def test_a_command_never_runs_twice(executor, client, world):
    raw = envelope()
    executor.handle(raw)
    world.boot = T0 + timedelta(seconds=60)
    executor.resume()

    again = executor.handle(raw)

    assert again.result_code == "already_seen"
    assert len(world.restarts) == 1


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        (lambda w, kw: kw.update(agent_uid="00000000-0000-4000-8000-000000000000"), RejectReason.WRONG_AGENT),
        (lambda w, kw: setattr(w, "server_offset_known", False), RejectReason.CLOCK_UNTRUSTED),
        (lambda w, kw: kw.update(ttl=timedelta(seconds=1)), RejectReason.EXPIRED),
    ],
)
def test_refusals_are_reported_and_nothing_runs(executor, client, world, setup, reason):
    kwargs: dict = {}
    setup(world, kwargs)
    outcome = executor.handle(envelope(**kwargs))

    assert outcome.status == "rejected_by_agent" and outcome.result_code == reason
    assert client.statuses() == ["rejected_by_agent"]
    assert client.reports[0][1]["result_code"] == reason
    assert world.restarts == []
    assert executor.load_checkpoint() is None


def test_no_pinned_key_is_refused(tmp_path, world, client):
    outcome = make_executor(tmp_path, world, client, keys={}).handle(envelope())
    assert outcome.result_code == RejectReason.NO_PINNED_KEY
    assert world.restarts == []


def test_lost_refusal_is_sent_again_when_the_command_is_offered_again(executor, client, world):
    raw = envelope(agent_uid="00000000-0000-4000-8000-000000000000")
    client.fail["rejected_by_agent"] = errors.BackendUnreachable("down")
    executor.handle(raw)

    executor.handle(raw)

    assert client.statuses() == ["rejected_by_agent", "rejected_by_agent"]


def test_restart_that_did_not_happen_is_reported_failed(executor, client, world):
    executor.handle(envelope())
    world.now = T0 + timedelta(seconds=30) + timedelta(minutes=5, seconds=1)

    assert executor.resume().status == "failed"
    assert client.reports[-1][1] == {"status": "failed", "result_code": "restart_did_not_happen"}


def test_shutdown_that_fails_to_start_is_reported_failed(executor, client, world):
    world.restart_result = (False, "shutdown.exe exit 1190")
    outcome = executor.handle(envelope())

    assert outcome.status == "failed"
    assert client.reports[-1][1]["result_code"] == "restart_not_started"
    assert executor.load_checkpoint() is None


def test_final_report_is_retried_with_the_same_body(executor, client, world):
    executor.handle(envelope())
    world.boot = T0 + timedelta(seconds=60)
    client.fail["succeeded"] = errors.BackendUnreachable("down")

    assert executor.resume().result_code == "report_pending"
    world.boot = T0 + timedelta(seconds=61)  # psutil jitter must not change the retried body
    assert executor.resume().status == "succeeded"

    first, second = [(body, key) for _, body, key in client.reports if body["status"] == "succeeded"]
    assert first == second


def test_backend_that_already_closed_the_command_ends_the_checkpoint(executor, client, world):
    executor.handle(envelope())
    world.boot = T0 + timedelta(seconds=60)
    client.fail["succeeded"] = errors.Conflict("timed out", status=409)

    executor.resume()

    assert executor.load_checkpoint() is None


def test_journal_holds_no_envelope_or_signature(executor, client, world, tmp_path):
    raw = envelope()
    executor.handle(raw)
    stored = (tmp_path / "command_journal.json").read_text() + (tmp_path / "command_checkpoint.json").read_text()
    assert raw["sig"] not in stored
    assert json.loads((tmp_path / "command_journal.json").read_text())[raw["command_id"]]["phase"] == Phase.RESTARTING


def test_a_recorded_ack_whose_answer_was_lost_is_sent_again_without_a_new_claim(executor, client, world):
    """The backend offers an acknowledged command no more, so ``resume`` alone must get on with it."""
    client.fail["acked"] = errors.BackendUnreachable("timeout")
    executor.handle(envelope())
    assert world.restarts == []

    world.now = T0 + timedelta(seconds=60)
    assert executor.resume().status == Phase.RESTARTING

    assert len(world.restarts) == 1
    ack_keys = [key for _, body, key in client.reports if body["status"] == "acked"]
    assert len(ack_keys) == 2 and ack_keys[0] == ack_keys[1]
    assert executor.load_checkpoint().envelope is None  # needed for the ack only


def test_the_ack_is_not_repeated_while_the_backend_clock_is_unknown(executor, client, world):
    client.fail["acked"] = errors.BackendUnreachable("timeout")
    executor.handle(envelope())
    world.server_offset_known = False

    assert executor.resume() is None
    assert executor.load_checkpoint().phase == Phase.ACKING
    assert client.statuses() == ["acked"]


@pytest.mark.parametrize("status", ["acked", "succeeded"])
def test_request_in_progress_is_retried(executor, client, world, status):
    client.fail[status] = errors.Conflict("busy", status=409, code="request_in_progress")
    executor.handle(envelope())
    executor.resume()
    world.boot = T0 + timedelta(seconds=60)
    world.now = T0 + timedelta(seconds=90)
    executor.resume()
    executor.resume()

    assert client.statuses().count(status) == 2
    assert client.statuses()[-1] == "succeeded"
    assert len(world.restarts) == 1
    assert executor.load_checkpoint() is None


def test_a_refused_ack_never_runs_the_command(executor, client, world):
    client.fail["acked"] = errors.AgentApiError("invalid", status=400, code="validation_error")
    assert executor.handle(envelope()).status == "not_acked"
    assert world.restarts == [] and executor.load_checkpoint() is None


@pytest.mark.parametrize(("status", "kept"), [(401, True), (429, True), (503, True), (400, False), (404, False)])
def test_only_final_refusals_end_a_report(executor, client, world, status, kept):
    executor.handle(envelope())
    world.boot = T0 + timedelta(seconds=60)
    client.fail["succeeded"] = errors.AgentApiError("no", status=status)
    executor.resume()
    assert (executor.load_checkpoint() is not None) is kept


@pytest.mark.parametrize(
    "timing",
    [
        {"issued": T0 + timedelta(minutes=3)},
        {"issued": T0 - timedelta(seconds=5), "ttl": timedelta(minutes=32)},
    ],
)
def test_a_command_from_the_future_or_valid_for_hours_is_refused(executor, client, world, timing):
    raw = make_envelope(**timing)
    raw.pop("_key")
    assert executor.handle(raw).result_code == RejectReason.INVALID_LIFETIME
    assert world.restarts == []


def test_a_slightly_fast_backend_clock_and_the_longest_ttl_are_accepted(executor, world):
    raw = make_envelope(issued=T0 + timedelta(seconds=30), ttl=timedelta(minutes=30))
    raw.pop("_key")
    assert executor.handle(raw).status == Phase.RESTARTING


def test_clearing_one_command_leaves_another_ones_checkpoint(executor):
    executor.handle(envelope())
    kept = executor.load_checkpoint()
    executor._clear_checkpoint("some-other-command")
    assert executor.load_checkpoint() == kept


def test_a_forged_envelope_does_not_use_up_the_real_commands_id(executor, world):
    raw = make_envelope(issued=T0)
    raw.pop("_key", None)
    for forged in ({**raw, "sig": "A" * 86}, {**raw, "key_id": "other"}, {**raw, "v": 9}, {**raw, "params": "x"}):
        assert executor.handle(forged).status == "rejected_by_agent"
    assert world.restarts == []
    assert executor.handle(raw).status == Phase.RESTARTING
    assert len(world.restarts) == 1


@pytest.mark.parametrize("change", [{"sig": "A" * 86}, {"v": 9}])
def test_a_forged_copy_does_not_disturb_a_command_waiting_for_its_ack(executor, client, world, change):
    raw = envelope()
    client.fail["acked"] = errors.BackendUnreachable("down")
    assert executor.handle(raw).result_code == "ack_pending"
    executor.handle({**raw, **change})
    assert "rejected_by_agent" not in client.statuses()
    assert executor.handle(raw).status == Phase.RESTARTING
    assert len(world.restarts) == 1
