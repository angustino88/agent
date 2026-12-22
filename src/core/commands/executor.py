"""Carries out signed backend commands (design: lab-mango docs/proposals/agent-remote-restart.md).

Order for each claimed envelope:

1. Verify (:func:`verify_envelope`). A refusal is reported as ``rejected_by_agent`` with a reason code.
2. Record the boot time and write a checkpoint (atomic) *before* acknowledging.
3. Report ``acked`` and **act only after the backend accepts it**. ``409`` means the command was cancelled or
   expired meanwhile: stop. No answer: the checkpoint keeps the envelope and :meth:`CommandExecutor.resume` sends
   the ack again every cycle until ``expires_at`` (the backend may have recorded the first one, and then offers
   the command no more).
4. Carry the action out (:class:`OsActions`):
   - ``restart`` / ``shutdown``: report ``reboot_pending`` (best effort) and schedule it with the Windows warning.
     After it (:meth:`CommandExecutor.resume`, every cycle and at start) a newer boot time reports
     ``succeeded``; the same boot time after delay + 5 min reports ``failed`` (``<action>_did_not_happen``).
     A computer that stays off cannot report: the backend confirms a shutdown by the missing heartbeats.
   - ``logoff``: warn the signed-in user now, log off after the delay (a timer, or ``resume`` if the agent was
     restarted meanwhile). More than :data:`LOGOFF_GRACE` late it is dropped as ``interrupted``: somebody else may
     be signed in by then. A computer restart signs the user out, so it counts as done.
   - ``restart_agent``: exit so the service manager starts the agent again; the new process reports.
   - ``lock``, ``collect_logs``, ``list_processes``: run at once and report the result.
   - ``run_command``: run the signed command line once, on a background thread (the heartbeat goes on), as the
     agent service account, with its timeout. ``succeeded`` with the exit code and output whatever the exit
     code; ``failed`` (``command_timed_out``) with the output so far. If the agent stops meanwhile, the command
     is reported ``interrupted`` and never run again.
5. The final report is stored in the checkpoint before it is sent, so a retry sends the same body. One the
   backend refuses for good is not repeated: a result is dropped and reported as ``failed`` (``result_refused``).

The main loop, the logoff timer and the command thread take turns: one lock covers every step except running a
command line. The timer and the thread touch only their own command.

A journal of handled ``command_id`` values (kept 60 min, twice the longest TTL) stops a command from running
twice. Files live in ``<agent_home>/commands`` (``storage.py``): ``command_checkpoint.json`` and
``command_journal.json``. The checkpoint holds the envelope only until the ack is accepted. The agent does no
booking or activity check of its own: the backend guards that (design D5).
"""

from __future__ import annotations

import json
import uuid
import threading
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from ..agent_api import errors
from ..agent_api.identity import atomic_write
from .actions import OsActions
from .envelope import CommandEnvelope, CommandRejected, RejectReason, parse_wire_time, verify_envelope, wire_time
from .os_hooks import ActionResult, notify_text

CHECKPOINT_FILE = "command_checkpoint.json"
JOURNAL_FILE = "command_journal.json"
_UNSIGNED_REASONS = frozenset(
    {
        RejectReason.MALFORMED,
        RejectReason.UNSUPPORTED_VERSION,
        RejectReason.NO_PINNED_KEY,
        RejectReason.UNKNOWN_KEY,
        RejectReason.BAD_SIGNATURE,
    }
)
JOURNAL_RETENTION = timedelta(minutes=60)
RESTART_GRACE = timedelta(minutes=5)
LOGOFF_GRACE = timedelta(minutes=2)  # longer than one heartbeat cycle, the slowest regular retry
# A 4xx that a later attempt can still turn into a success; every other one is final.
RETRYABLE_STATUSES = frozenset({401, 403, 408, 425, 429})
REQUEST_IN_PROGRESS = "request_in_progress"  # 409: our first attempt is still being handled
POWER_ACTIONS = frozenset({"restart", "shutdown"})
IMMEDIATE_ACTIONS = frozenset({"lock", "collect_logs", "list_processes"})
# psutil derives the boot time from the uptime, which can move by a second between calls.
BOOT_TOLERANCE = timedelta(seconds=5)
_REPORT_NAMESPACE = uuid.UUID("0d7a3a7e-5a43-4c55-9a43-6c1f0f7b5c11")


class Phase:
    ACKING = "acking"  # checkpoint written, ``acked`` not accepted yet
    RESTARTING = "restarting"  # ``acked`` accepted, restart or shutdown scheduled
    RUNNING = "running"  # ``acked`` accepted, another action under way
    EXECUTING = "executing"  # the logoff was called; its outcome is not stored yet
    DONE = "done"


@dataclass
class Checkpoint:
    command_id: str
    action: str
    phase: str
    expires_at: str
    delay_seconds: int
    pre_boot: Optional[str] = None
    initiated_at: Optional[str] = None
    final_report: Optional[dict] = None  # decided once, so a retried report sends the same body
    reference: Optional[str] = None  # restart_agent: start time of the process that acknowledged it
    envelope: Optional[dict] = None  # only while ``acking``, to send the ack again

    @classmethod
    def from_dict(cls, raw: Any) -> Optional["Checkpoint"]:
        if not isinstance(raw, dict):
            return None
        try:
            return cls(**{name: raw.get(name) for name in cls.__dataclass_fields__})
        except TypeError:
            return None


@dataclass
class CommandOutcome:
    command_id: str
    status: str
    result_code: str = ""
    detail: str = ""


class CommandExecutor:
    def __init__(
        self,
        client: Any,
        directory: str | Path,
        *,
        agent_uid: str,
        backend_key: str,
        pinned_keys: Callable[[], dict[str, str]],
        server_now: Callable[[], Optional[datetime]],
        boot_time: Callable[[], Optional[datetime]],
        restarter: Optional[Callable[[int, str], tuple[bool, str]]] = None,
        actions: Optional[OsActions] = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        logger: Any = None,
        scheduler: Optional[Callable[[float, Callable[[], None]], None]] = None,
    ):
        self._client = client
        self._dir = Path(directory)
        self._agent_uid = agent_uid
        self._backend_key = backend_key
        self._pinned_keys = pinned_keys
        self._server_now = server_now
        self._boot_time = boot_time
        if actions is None:
            actions = OsActions(restart=restarter)
        elif restarter is not None:
            actions = replace(actions, restart=restarter)
        self._actions = actions
        self._clock = clock
        self._logger = logger
        self._schedule = scheduler or _start_timer
        self._running: set[str] = set()  # run_command ids whose process runs in this agent process
        # The main loop, the logoff timer and the run_command thread all finish commands; one at a time.
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ persistence

    @property
    def checkpoint_path(self) -> Path:
        return self._dir / CHECKPOINT_FILE

    @property
    def journal_path(self) -> Path:
        return self._dir / JOURNAL_FILE

    def load_checkpoint(self) -> Optional[Checkpoint]:
        try:
            return Checkpoint.from_dict(json.loads(self.checkpoint_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None

    def _save_checkpoint(self, checkpoint: Checkpoint) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        atomic_write(self.checkpoint_path, json.dumps(asdict(checkpoint), indent=2, sort_keys=True))

    def _clear_checkpoint(self, command_id: str) -> None:
        checkpoint = self.load_checkpoint()
        if checkpoint is not None and checkpoint.command_id != command_id:
            return  # another command's
        try:
            self.checkpoint_path.unlink()
        except FileNotFoundError:
            pass

    def _journal(self) -> dict[str, dict]:
        try:
            raw = json.loads(self.journal_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}

    def _record(self, command_id: str, phase: str, status: str = "", result_code: str = "") -> None:
        now = self._clock()
        entries = {
            key: value
            for key, value in self._journal().items()
            if _parse(value.get("at")) is None or now - _parse(value.get("at")) < JOURNAL_RETENTION  # type: ignore[operator]
        }
        entries[command_id] = {"phase": phase, "status": status, "result_code": result_code, "at": now.isoformat()}
        self._dir.mkdir(parents=True, exist_ok=True)
        atomic_write(self.journal_path, json.dumps(entries, indent=2, sort_keys=True))

    # ------------------------------------------------------------------ reporting

    def _report(self, command_id: str, status: str, **fields: Any) -> Any:
        body = {"status": status, **{k: v for k, v in fields.items() if v not in (None, "")}}
        key = uuid.uuid5(_REPORT_NAMESPACE, f"{command_id}:{json.dumps(body, sort_keys=True)}")
        return self._client.report_command(command_id, body, idempotency_key=key)

    def _log(self, level: str, message: str, *args: Any) -> None:
        if self._logger is not None:
            getattr(self._logger, level)(message, *args)

    # ------------------------------------------------------------------ claim and run

    def handle(self, raw: Any) -> CommandOutcome:
        """Verify and carry out one claimed envelope. Never raises for backend or OS errors."""
        with self._lock:
            return self._handle(raw)

    def _is_ack_pending(self, command_id: str) -> bool:
        checkpoint = self.load_checkpoint()
        return checkpoint is not None and checkpoint.command_id == command_id and checkpoint.phase == Phase.ACKING

    def _ignore_copy(self, command_id: str, rejection: CommandRejected) -> CommandOutcome:
        """Not the envelope accepted before, only its ID: neither forget nor refuse the real one."""
        self._log("warning", "[Commands] Ignored an unsigned copy of %s (%s).", command_id, rejection.reason)
        return CommandOutcome(command_id, Phase.ACKING, rejection.reason)

    def _handle(self, raw: Any) -> CommandOutcome:
        command_id = str(raw.get("command_id", "")) if isinstance(raw, dict) else ""
        try:
            envelope = CommandEnvelope.parse(raw)
        except CommandRejected as rejection:
            if self._is_ack_pending(command_id):
                return self._ignore_copy(command_id, rejection)
            return self._reject(command_id, rejection, verified=False)

        entry = self._journal().get(envelope.command_id)
        checkpoint = self.load_checkpoint()
        resuming_ack = self._is_ack_pending(envelope.command_id)
        if entry is not None and not resuming_ack:
            # Already handled: never run twice. Re-send a lost refusal so the backend can close the command.
            if entry.get("phase") == Phase.DONE and entry.get("status") == "rejected_by_agent":
                self._send_quietly(envelope.command_id, "rejected_by_agent", result_code=entry.get("result_code"))
            return CommandOutcome(envelope.command_id, str(entry.get("status") or entry.get("phase")), "already_seen")

        try:
            verify_envelope(
                envelope,
                pinned_keys=self._pinned_keys(),
                agent_uid=self._agent_uid,
                backend_key=self._backend_key,
                server_now=self._server_now(),
            )
        except CommandRejected as rejection:
            if resuming_ack:
                if rejection.reason in _UNSIGNED_REASONS:
                    return self._ignore_copy(envelope.command_id, rejection)
                self._clear_checkpoint(envelope.command_id)
            return self._reject(envelope.command_id, rejection, verified=rejection.reason not in _UNSIGNED_REASONS)

        if not resuming_ack:
            pre_boot = self._boot_time()
            checkpoint = Checkpoint(
                command_id=envelope.command_id,
                action=envelope.action,
                phase=Phase.ACKING,
                expires_at=envelope.expires_at,
                delay_seconds=envelope.delay_seconds,
                pre_boot=wire_time(pre_boot) if pre_boot else None,
                envelope=raw,
            )
            self._save_checkpoint(checkpoint)
            self._record(envelope.command_id, Phase.ACKING)
        assert checkpoint is not None

        try:
            self._report(envelope.command_id, "acked")
        except errors.AgentApiError as error:
            if _is_final(error):
                self._log("info", "[Commands] Backend refused the ack for %s: %s", envelope.command_id, error)
                self._clear_checkpoint(envelope.command_id)
                self._record(envelope.command_id, Phase.DONE, "not_acked", error.code or "conflict")
                return CommandOutcome(envelope.command_id, "not_acked", error.code or "conflict")
            self._log("warning", "[Commands] Ack for %s not accepted yet (%s); will retry.", envelope.command_id, error)
            return CommandOutcome(envelope.command_id, Phase.ACKING, "ack_pending")

        power = envelope.action in POWER_ACTIONS
        checkpoint = replace(
            checkpoint,
            phase=Phase.RESTARTING if power else Phase.RUNNING,
            initiated_at=self._clock().isoformat(),
            envelope=None,
        )
        self._save_checkpoint(checkpoint)
        self._record(envelope.command_id, checkpoint.phase, "acked")
        if power:
            return self._start_power(envelope, checkpoint)
        return self._start_other(envelope, checkpoint)

    def _start_power(self, envelope: CommandEnvelope, checkpoint: Checkpoint) -> CommandOutcome:
        action = envelope.action
        run = self._actions.restart if action == "restart" else self._actions.shutdown
        if checkpoint.pre_boot:
            self._send_quietly(envelope.command_id, "reboot_pending", boot_time=checkpoint.pre_boot)
        if run is None:
            return self._finish(checkpoint, {"status": "failed", "result_code": "action_unavailable"})
        started, detail = run(envelope.delay_seconds, envelope.notify_message)
        if not started:
            self._log("error", "[Commands] %s for %s did not start: %s", action, envelope.command_id, detail)
            return self._finish(
                checkpoint, {"status": "failed", "result_code": f"{action}_not_started", "detail": detail[:1024]}
            )
        self._log(
            "warning",
            "[Commands] %s %s scheduled in %ds by the backend.",
            action.capitalize(),
            envelope.command_id,
            envelope.delay_seconds,
        )
        return CommandOutcome(envelope.command_id, Phase.RESTARTING)

    def _start_other(self, envelope: CommandEnvelope, checkpoint: Checkpoint) -> CommandOutcome:
        action = envelope.action
        if action == "logoff":
            if self._actions.logoff is None:
                return self._finish(checkpoint, {"status": "failed", "result_code": "action_unavailable"})
            if self._actions.warn_user is not None:
                text = notify_text(envelope.notify_message, envelope.delay_seconds, "logoff")
                warned = self._actions.warn_user(text, envelope.delay_seconds)
                if not warned.ok:
                    self._log("warning", "[Commands] Logoff warning not shown: %s", warned.detail or warned.code)
            command_id = envelope.command_id
            self._schedule(float(envelope.delay_seconds), lambda: self._perform_due(command_id))
            self._log("warning", "[Commands] Logoff %s in %ds by the backend.", command_id, envelope.delay_seconds)
            return CommandOutcome(command_id, Phase.RUNNING)
        if action == "restart_agent":
            if self._actions.restart_agent is None:
                return self._finish(checkpoint, {"status": "failed", "result_code": "not_running_as_service"})
            checkpoint = replace(checkpoint, reference=self._actions.process_started_at().isoformat())
            self._save_checkpoint(checkpoint)
            self._log("warning", "[Commands] Restarting the agent for %s.", envelope.command_id)
            exited = self._actions.restart_agent()
            if not exited.ok:
                return self._finish(
                    checkpoint, {"status": "failed", "result_code": exited.code or "restart_agent_failed"}
                )
            return CommandOutcome(envelope.command_id, Phase.RUNNING)
        if action == "run_command":
            if self._actions.run_command is None:
                return self._finish(checkpoint, {"status": "failed", "result_code": "action_unavailable"})
            command_id = envelope.command_id
            self._running.add(command_id)
            self._log(
                "warning",
                "[Commands] Running a %s command line for %s (timeout %ds).",
                envelope.shell,
                command_id,
                envelope.timeout_seconds,
            )
            self._schedule(0.0, lambda: self._perform_run(envelope))
            return CommandOutcome(command_id, Phase.RUNNING)
        return self._finish(checkpoint, self._run_now(envelope))

    def _perform_run(self, envelope: CommandEnvelope) -> None:
        """Background thread for run_command: run it, store the final report, send it."""
        command_id = envelope.command_id
        try:
            final = self._run_command_line(envelope)
            with self._lock:
                self._running.discard(command_id)
                checkpoint = self._own_checkpoint(command_id)
                if checkpoint is not None:
                    self._finish(checkpoint, final)
        except Exception as error:
            self._log("error", "[Commands] Command line %s failed: %s", command_id, error)
        finally:
            with self._lock:
                self._running.discard(command_id)

    def _own_checkpoint(self, command_id: str) -> Optional[Checkpoint]:
        """The checkpoint if it is still this command's and undecided."""
        checkpoint = self.load_checkpoint()
        if checkpoint is None or checkpoint.command_id != command_id or checkpoint.final_report is not None:
            return None
        return checkpoint

    def _run_command_line(self, envelope: CommandEnvelope) -> dict:
        assert self._actions.run_command is not None
        try:
            output = self._actions.run_command(envelope.shell, envelope.command_line, envelope.timeout_seconds)
        except Exception as error:  # the shell could not be started
            return {"status": "failed", "result_code": "command_not_started", "detail": type(error).__name__}
        if output.get("is_timed_out"):
            return {"status": "failed", "result_code": "command_timed_out", "result": output}
        return {"status": "succeeded", "result_code": f"exit_code_{output.get('exit_code')}"[:64], "result": output}

    def _run_now(self, envelope: CommandEnvelope) -> dict:
        """lock, collect_logs, list_processes: the final report body."""
        try:
            if envelope.action == "lock":
                if self._actions.lock is None:
                    return {"status": "failed", "result_code": "action_unavailable"}
                return _from_result(self._actions.lock())
            if envelope.action == "collect_logs":
                if self._actions.collect_logs is None:
                    return {"status": "failed", "result_code": "log_unavailable"}
                return {"status": "succeeded", "result": self._actions.collect_logs(envelope.lines)}
            if self._actions.list_processes is None:
                return {"status": "failed", "result_code": "action_unavailable"}
            return {"status": "succeeded", "result": self._actions.list_processes()}
        except Exception as error:  # an OS failure is the command's result, not the agent's crash
            self._log("warning", "[Commands] %s failed: %s", envelope.action, error)
            return {"status": "failed", "result_code": f"{envelope.action}_failed", "detail": type(error).__name__}

    def _finish(self, checkpoint: Checkpoint, final: dict) -> CommandOutcome:
        """Store the final report, then send it (``resume`` retries it next cycle if sending fails)."""
        self._save_checkpoint(replace(checkpoint, final_report=final))
        outcome = self.resume()
        return outcome or CommandOutcome(checkpoint.command_id, str(final.get("status")), "report_pending")

    def _perform_due(self, command_id: str) -> None:
        """Timer callback for a delayed logoff. Runs at most once per command."""
        try:
            with self._lock:
                if self._own_checkpoint(command_id) is not None:
                    self._resume(is_due=True)
        except Exception as error:
            self._log("error", "[Commands] Delayed action %s failed: %s", command_id, error)

    def _logoff(self, checkpoint: Checkpoint) -> dict:
        if self._actions.logoff is None:
            return {"status": "failed", "result_code": "action_unavailable"}
        # If the agent stops before the outcome is stored, the logoff is not repeated on whoever is signed in then.
        self._save_checkpoint(replace(checkpoint, phase=Phase.EXECUTING))
        try:
            return _from_result(self._actions.logoff())
        except Exception as error:
            return {"status": "failed", "result_code": "logoff_failed", "detail": type(error).__name__}

    def _reject(self, command_id: str, rejection: CommandRejected, *, verified: bool) -> CommandOutcome:
        """Only a command whose signature verified is remembered: otherwise a forged envelope could use up a real
        command's ID and keep it from running."""
        self._log("warning", "[Commands] Refused command %s: %s", command_id or "?", rejection.reason)
        if not command_id:
            return CommandOutcome("", "rejected_by_agent", rejection.reason, rejection.detail)
        if verified:
            self._record(command_id, Phase.DONE, "rejected_by_agent", rejection.reason)
        self._send_quietly(command_id, "rejected_by_agent", result_code=rejection.reason, detail=rejection.detail)
        return CommandOutcome(command_id, "rejected_by_agent", rejection.reason, rejection.detail)

    def _send_quietly(self, command_id: str, status: str, **fields: Any) -> bool:
        try:
            self._report(command_id, status, **fields)
            return True
        except errors.AgentApiError as error:
            self._log("warning", "[Commands] Report %s for %s failed: %s", status, command_id, error)
            return False

    # ------------------------------------------------------------------ after the restart

    def resume(self) -> Optional[CommandOutcome]:
        """Finish a command from its checkpoint: send the ack again, or report how the action ended."""
        with self._lock:
            return self._resume()

    def _resume(self, *, is_due: bool = False) -> Optional[CommandOutcome]:
        """``is_due``: the action's own timer fired, whatever the wall clock says."""
        checkpoint = self.load_checkpoint()
        if checkpoint is None:
            return None
        now = self._clock()
        if checkpoint.phase == Phase.ACKING:
            expires = _parse_wire(checkpoint.expires_at)
            if expires is None or expires <= now:
                self._clear_checkpoint(checkpoint.command_id)
                self._record(checkpoint.command_id, Phase.DONE, "expired_before_ack")
                return CommandOutcome(checkpoint.command_id, "expired_before_ack")
            if checkpoint.envelope is None or self._server_now() is None:
                return None  # without the backend's time the envelope cannot be judged; wait for the next cycle
            return self._handle(checkpoint.envelope)
        if checkpoint.phase not in (Phase.RESTARTING, Phase.RUNNING, Phase.EXECUTING):
            self._clear_checkpoint(checkpoint.command_id)
            return None

        final = checkpoint.final_report
        if final is None:
            final = self._decide(checkpoint, now, is_due=is_due)
            if final is None:
                return None  # still waiting for the action
            checkpoint = replace(checkpoint, final_report=final)
            self._save_checkpoint(checkpoint)

        body = dict(final)
        status = body.pop("status")
        try:
            self._report(checkpoint.command_id, status, **body)
        except errors.AgentApiError as error:
            if not _is_final(error):
                self._log("warning", "[Commands] Report %s for %s failed; will retry.", status, checkpoint.command_id)
                return CommandOutcome(checkpoint.command_id, Phase.RESTARTING, "report_pending")
            self._log("warning", "[Commands] Backend refused %s for %s: %s", status, checkpoint.command_id, error)
            if "result" in final and error.status not in (404, 409):
                # The report itself is the problem. Without its result the command can still be closed.
                reason = f"The backend refused the result ({error.code or error.status})."
                return self._finish(checkpoint, {"status": "failed", "result_code": "result_refused", "detail": reason})
            # Otherwise the backend already closed the command (for example timed_out); nothing more to say.
        self._clear_checkpoint(checkpoint.command_id)
        self._record(checkpoint.command_id, Phase.DONE, status, str(final.get("result_code") or ""))
        self._log("info", "[Commands] Command %s finished: %s", checkpoint.command_id, status)
        return CommandOutcome(checkpoint.command_id, status, str(final.get("result_code") or ""))

    def _decide(self, checkpoint: Checkpoint, now: datetime, *, is_due: bool = False) -> Optional[dict]:
        """The final report once the action's outcome is known; None while it is still under way."""
        action = checkpoint.action or "restart"
        initiated = _parse(checkpoint.initiated_at) or now
        delay = timedelta(seconds=checkpoint.delay_seconds or 0)
        if action in POWER_ACTIONS:
            # ``succeeded`` once the computer booted after the action was scheduled; ``failed`` after the window.
            current = self._boot_time()
            # Without a boot time from before the action, the scheduling time is the reference.
            reference = _parse_wire(checkpoint.pre_boot) or initiated
            if current is not None and current > reference + BOOT_TOLERANCE:
                return {"status": "succeeded", "boot_time": wire_time(current)}
            if now >= initiated + delay + RESTART_GRACE:
                return {"status": "failed", "result_code": f"{action}_did_not_happen"}
            return None
        if action == "logoff":
            current = self._boot_time()
            reference = _parse_wire(checkpoint.pre_boot) or initiated
            if current is not None and current > reference + BOOT_TOLERANCE:
                return {"status": "succeeded", "result_code": "signed_out_by_restart"}
            if checkpoint.phase == Phase.EXECUTING or now > initiated + delay + LOGOFF_GRACE:
                return {"status": "failed", "result_code": "interrupted"}
            return self._logoff(checkpoint) if is_due or now >= initiated + delay else None
        if action == "restart_agent":
            started = self._actions.process_started_at()
            reference = _parse(checkpoint.reference)
            if reference is not None and started > reference + timedelta(seconds=1):
                return {"status": "succeeded", "result_code": "agent_restarted"}
            if now >= initiated + RESTART_GRACE:
                return {"status": "failed", "result_code": "restart_agent_did_not_happen"}
            return None
        if action == "run_command" and checkpoint.command_id in self._running:
            return None  # still running on its thread
        # An immediate action (or a command line) whose result was never stored: the agent stopped while running
        # it. It is never started again.
        return {"status": "failed", "result_code": "interrupted"}


def _is_final(error: errors.AgentApiError) -> bool:
    """Whether repeating the same report is pointless. Not for: no answer, a server error, a temporary refusal."""
    if error.code == REQUEST_IN_PROGRESS:
        return False
    if isinstance(error, errors.Conflict):
        return True
    return error.status is not None and 400 <= error.status < 500 and error.status not in RETRYABLE_STATUSES


def _from_result(result: ActionResult) -> dict:
    report: dict = {"status": "succeeded" if result.ok else "failed"}
    if result.code:
        report["result_code"] = result.code
    if result.detail:
        report["detail"] = result.detail[:1024]
    return report


def _start_timer(delay_seconds: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(delay_seconds, callback)
    timer.daemon = True
    timer.start()


def _parse(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_wire(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        return parse_wire_time(value)
    except ValueError:
        return None


__all__ = ["Checkpoint", "CommandExecutor", "CommandOutcome", "Phase", "RejectReason"]
