"""Build signed envelopes the way the backend's signing worker does."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core.agent_api.signing import b64url
from src.core.commands import command_message
from src.core.commands.envelope import wire_time
from tests.fakes import AGENT_UID, BACKEND_KEY

KEY_ID = "cmd-test-1"
SIGNER = Ed25519PrivateKey.generate()

__all__ = ["AGENT_UID", "BACKEND_KEY", "KEY_ID", "SIGNER", "make_envelope", "public_text"]


def public_text(key: Ed25519PrivateKey) -> str:
    return b64url(
        key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    )


def make_envelope(
    *,
    issued: datetime,
    ttl: timedelta = timedelta(minutes=5),
    key: Ed25519PrivateKey = SIGNER,
    command_id: str | None = None,
    **overrides,
) -> dict:
    fields = {
        "backend_key": BACKEND_KEY,
        "agent_uid": AGENT_UID,
        "command_id": command_id or str(uuid.uuid4()),
        "action": "restart",
        "params": {"delay_seconds": 30, "notify_message": "Restart for maintenance"},
        "issued_at": wire_time(issued),
        "expires_at": wire_time(issued + ttl),
    }
    fields.update(overrides)
    envelope = {"v": 1, **fields, "key_id": KEY_ID, "sig": b64url(key.sign(command_message(**fields)))}
    envelope["_key"] = key  # test-only handle; ignored by the parser
    return envelope
