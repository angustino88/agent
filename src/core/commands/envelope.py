"""Signed backend commands: the exact bytes the backend signs, and the checks before anything runs.

The backend (lab-mango ``core/agents/features/commands/signing.py``) signs, NUL-joined::

    b"labmango-agent-command-v1", backend_key, agent_uid, command_id, action,
    sha256_hex(canonical_json(params)), issued_at, expires_at

``canonical_json`` is sorted keys, no spaces, UTF-8 (not ASCII-escaped). Times are UTC
``YYYY-MM-DDTHH:MM:SSZ`` exactly as they appear in the envelope. The golden vector
``tests/commands/command_signature_vector.json`` is a byte-for-byte copy of the backend's; both repositories
check it. Any change here must be mirrored on the backend.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..agent_api.signing import b64url_decode

COMMAND_SIGNATURE_CONTEXT = b"labmango-agent-command-v1"
ENVELOPE_VERSION = 1
# Each typed action and the parameters it may carry; anything else is refused (lab-mango ACTION_RULES).
_WARNED = frozenset({"delay_seconds", "notify_message"})
ACTION_PARAMS: dict[str, frozenset[str]] = {
    "restart": _WARNED,
    "shutdown": _WARNED,
    "logoff": _WARNED,
    "lock": frozenset(),
    "restart_agent": frozenset(),
    "collect_logs": frozenset({"lines"}),
    "list_processes": frozenset(),
    "run_command": frozenset({"shell", "command_line", "timeout_seconds"}),
}
SUPPORTED_ACTIONS = frozenset(ACTION_PARAMS)
MIN_LOG_LINES = 1
MAX_LOG_LINES = 5000
WIRE_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
MAX_CLOCK_SKEW_SECONDS = 60.0
MAX_LIFETIME = timedelta(minutes=30)  # the backend's longest TTL
CLOCK_TOLERANCE = timedelta(seconds=60)
MIN_DELAY_SECONDS = 10
MAX_DELAY_SECONDS = 600
SHELLS = frozenset({"cmd", "powershell"})
MAX_COMMAND_LINE = 8000
MIN_COMMAND_TIMEOUT_SECONDS = 5
MAX_COMMAND_TIMEOUT_SECONDS = 600


class RejectReason:
    """``result_code`` values sent with ``rejected_by_agent``."""

    MALFORMED = "malformed_envelope"
    UNSUPPORTED_VERSION = "unsupported_version"
    UNSUPPORTED_ACTION = "unsupported_action"
    NO_PINNED_KEY = "no_pinned_key"
    UNKNOWN_KEY = "unknown_key_id"
    BAD_SIGNATURE = "bad_signature"
    WRONG_AGENT = "wrong_agent"
    WRONG_BACKEND = "wrong_backend"
    EXPIRED = "expired"
    INVALID_LIFETIME = "invalid_lifetime"
    CLOCK_UNTRUSTED = "clock_untrusted"
    INVALID_PARAMS = "invalid_params"


class CommandRejected(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail or reason


def canonical_params(params: Mapping[str, Any]) -> bytes:
    return json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def command_message(
    *,
    backend_key: str,
    agent_uid: str,
    command_id: str,
    action: str,
    params: Mapping[str, Any],
    issued_at: str,
    expires_at: str,
) -> bytes:
    return b"\0".join(
        (
            COMMAND_SIGNATURE_CONTEXT,
            backend_key.encode("utf-8"),
            agent_uid.encode("utf-8"),
            command_id.encode("utf-8"),
            action.encode("utf-8"),
            hashlib.sha256(canonical_params(params)).hexdigest().encode("ascii"),
            issued_at.encode("ascii"),
            expires_at.encode("ascii"),
        )
    )


def parse_wire_time(value: str) -> datetime:
    return datetime.strptime(value, WIRE_TIME_FORMAT).replace(tzinfo=timezone.utc)


def wire_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime(WIRE_TIME_FORMAT)


@dataclass(frozen=True)
class CommandEnvelope:
    version: int
    backend_key: str
    agent_uid: str
    command_id: str
    action: str
    params: dict
    issued_at: str
    expires_at: str
    key_id: str
    sig: str

    @property
    def expires(self) -> datetime:
        return parse_wire_time(self.expires_at)

    @property
    def delay_seconds(self) -> int:
        return int(self.params.get("delay_seconds", 30))

    @property
    def lines(self) -> int:
        return int(self.params.get("lines", 500))

    @property
    def shell(self) -> str:
        return str(self.params.get("shell", "cmd"))

    @property
    def command_line(self) -> str:
        return str(self.params.get("command_line", ""))

    @property
    def timeout_seconds(self) -> int:
        return int(self.params.get("timeout_seconds", 60))

    @property
    def notify_message(self) -> str:
        return str(self.params.get("notify_message", "") or "")

    def message(self) -> bytes:
        return command_message(
            backend_key=self.backend_key,
            agent_uid=self.agent_uid,
            command_id=self.command_id,
            action=self.action,
            params=self.params,
            issued_at=self.issued_at,
            expires_at=self.expires_at,
        )

    @classmethod
    def parse(cls, data: Any) -> "CommandEnvelope":
        if not isinstance(data, dict):
            raise CommandRejected(RejectReason.MALFORMED, "envelope is not an object")
        try:
            envelope = cls(
                version=int(data["v"]),
                backend_key=_text(data, "backend_key"),
                agent_uid=_text(data, "agent_uid"),
                command_id=str(uuid.UUID(_text(data, "command_id"))),
                action=_text(data, "action"),
                params=dict(data.get("params") or {}),
                issued_at=_text(data, "issued_at"),
                expires_at=_text(data, "expires_at"),
                key_id=_text(data, "key_id"),
                sig=_text(data, "sig"),
            )
            parse_wire_time(envelope.issued_at)
            parse_wire_time(envelope.expires_at)
        except CommandRejected:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise CommandRejected(RejectReason.MALFORMED, f"malformed envelope: {type(error).__name__}") from None
        return envelope


def _text(data: Mapping[str, Any], name: str) -> str:
    value = data[name]
    if not isinstance(value, str) or not value:
        raise ValueError(name)
    return value


def load_public_key(value: str) -> Ed25519PublicKey:
    key = serialization.load_der_public_key(b64url_decode(value))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("not an Ed25519 key")
    return key


def verify_envelope(
    envelope: CommandEnvelope,
    *,
    pinned_keys: Mapping[str, str],
    agent_uid: str,
    backend_key: str,
    server_now: datetime | None,
) -> None:
    """Raise :class:`CommandRejected` unless the envelope may run on this computer now (design AC6).

    ``server_now`` is local time corrected by the measured offset to the backend; ``None`` when the offset is
    unknown or larger than :data:`MAX_CLOCK_SKEW_SECONDS`.
    """
    if envelope.version != ENVELOPE_VERSION:
        raise CommandRejected(RejectReason.UNSUPPORTED_VERSION, f"envelope version {envelope.version}")
    if not pinned_keys:
        raise CommandRejected(RejectReason.NO_PINNED_KEY, "no command key pinned on this computer")
    public = pinned_keys.get(envelope.key_id)
    if public is None:
        raise CommandRejected(RejectReason.UNKNOWN_KEY, f"key {envelope.key_id[:32]} is not pinned")
    try:
        load_public_key(public).verify(b64url_decode(envelope.sig), envelope.message())
    except (InvalidSignature, ValueError):
        raise CommandRejected(RejectReason.BAD_SIGNATURE, "signature does not verify") from None
    if envelope.agent_uid != agent_uid:
        raise CommandRejected(RejectReason.WRONG_AGENT, "command is for another agent")
    if envelope.backend_key != backend_key:
        raise CommandRejected(RejectReason.WRONG_BACKEND, "command is from another backend")
    if server_now is None:
        raise CommandRejected(RejectReason.CLOCK_UNTRUSTED, "offset to the backend clock is unknown or too large")
    issued = parse_wire_time(envelope.issued_at)
    # The journal remembers a command for 60 min, so a command must not be able to live longer than that.
    if issued > server_now + CLOCK_TOLERANCE or envelope.expires - issued > MAX_LIFETIME + CLOCK_TOLERANCE:
        raise CommandRejected(RejectReason.INVALID_LIFETIME, "issued in the future or valid for too long")
    if envelope.expires <= server_now:
        raise CommandRejected(RejectReason.EXPIRED, "command has expired")
    if envelope.action not in SUPPORTED_ACTIONS:
        raise CommandRejected(RejectReason.UNSUPPORTED_ACTION, f"action {envelope.action[:32]} is not supported")
    allowed = ACTION_PARAMS[envelope.action]
    unexpected = sorted(set(envelope.params) - allowed)
    if unexpected:
        raise CommandRejected(RejectReason.INVALID_PARAMS, f"{envelope.action} does not take {unexpected[0][:32]}")
    if "delay_seconds" in allowed:
        delay = envelope.params.get("delay_seconds", 30)
        if not _is_int(delay) or not MIN_DELAY_SECONDS <= delay <= MAX_DELAY_SECONDS:
            raise CommandRejected(RejectReason.INVALID_PARAMS, "delay_seconds out of range")
    if not isinstance(envelope.params.get("notify_message", ""), str):
        raise CommandRejected(RejectReason.INVALID_PARAMS, "notify_message is not text")
    if "lines" in allowed:
        lines = envelope.params.get("lines", 500)
        if not _is_int(lines) or not MIN_LOG_LINES <= lines <= MAX_LOG_LINES:
            raise CommandRejected(RejectReason.INVALID_PARAMS, "lines out of range")
    if "command_line" in allowed:
        if envelope.params.get("shell", "cmd") not in SHELLS:
            raise CommandRejected(RejectReason.INVALID_PARAMS, "unknown shell")
        line = envelope.params.get("command_line")
        if not isinstance(line, str) or not line.strip() or len(line) > MAX_COMMAND_LINE or "\x00" in line:
            raise CommandRejected(RejectReason.INVALID_PARAMS, "command_line is missing or invalid")
        timeout = envelope.params.get("timeout_seconds", 60)
        if not _is_int(timeout) or not MIN_COMMAND_TIMEOUT_SECONDS <= timeout <= MAX_COMMAND_TIMEOUT_SECONDS:
            raise CommandRejected(RejectReason.INVALID_PARAMS, "timeout_seconds out of range")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
