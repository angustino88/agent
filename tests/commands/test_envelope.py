"""Envelope signature format (golden vector shared with lab-mango) and the AC6 checks before anything runs."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.core.agent_api.signing import b64url
from src.core.commands import CommandEnvelope, CommandRejected, RejectReason, command_message, verify_envelope
from src.core.commands.envelope import wire_time
from src.core.commands.keys import PinnedCommandKeys
from tests.commands.helpers import AGENT_UID, BACKEND_KEY, KEY_ID, make_envelope, public_text

VECTOR = json.loads((Path(__file__).parent / "command_signature_vector.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 21, 10, 0, 30, tzinfo=timezone.utc)


def test_message_bytes_match_the_backend_golden_vector():
    assert command_message(**VECTOR["fields"]).hex() == VECTOR["message_hex"]


def test_golden_vector_signature_verifies():
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(VECTOR["private_key_seed_hex"]))
    assert public_text(key) == VECTOR["public_key"]
    envelope = CommandEnvelope.parse({"v": 1, **VECTOR["fields"], "key_id": "k1", "sig": VECTOR["signature"]})
    verify_envelope(
        envelope,
        pinned_keys={"k1": VECTOR["public_key"]},
        agent_uid=VECTOR["fields"]["agent_uid"],
        backend_key=VECTOR["fields"]["backend_key"],
        server_now=datetime(2026, 12, 21, 10, 1, tzinfo=timezone.utc),
    )


def _verify(raw, *, keys=None, server_now=NOW, agent_uid=AGENT_UID, backend_key=BACKEND_KEY):
    verify_envelope(
        CommandEnvelope.parse(raw),
        pinned_keys=keys if keys is not None else {KEY_ID: public_text(raw["_key"])},
        agent_uid=agent_uid,
        backend_key=backend_key,
        server_now=server_now,
    )


def _reason(raw, **kwargs) -> str:
    with pytest.raises(CommandRejected) as caught:
        _verify(raw, **kwargs)
    return caught.value.reason


def test_valid_envelope_passes():
    _verify(make_envelope(issued=NOW))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"agent_uid": "00000000-0000-4000-8000-000000000000"}, RejectReason.WRONG_AGENT),
        ({"backend_key": "dept_b"}, RejectReason.WRONG_BACKEND),
        ({"action": "wipe"}, RejectReason.UNSUPPORTED_ACTION),
        ({"params": {"delay_seconds": 5}}, RejectReason.INVALID_PARAMS),
        ({"params": {"delay_seconds": True}}, RejectReason.INVALID_PARAMS),
    ],
)
def test_signed_but_wrong_fields_are_refused(change, reason):
    """Each of these is correctly signed, so only the field check can refuse it."""
    assert _reason(make_envelope(issued=NOW, **change)) == reason


def test_tampered_params_break_the_signature():
    raw = make_envelope(issued=NOW)
    raw["params"] = {"delay_seconds": 600}
    assert _reason(raw) == RejectReason.BAD_SIGNATURE


def test_key_from_another_signer_is_refused():
    raw = make_envelope(issued=NOW)
    assert _reason(raw, keys={KEY_ID: public_text(Ed25519PrivateKey.generate())}) == RejectReason.BAD_SIGNATURE


def test_unknown_key_id_and_no_pinned_key():
    raw = make_envelope(issued=NOW)
    assert _reason(raw, keys={"other": public_text(raw["_key"])}) == RejectReason.UNKNOWN_KEY
    assert _reason(raw, keys={}) == RejectReason.NO_PINNED_KEY


def test_expired_by_server_time():
    raw = make_envelope(issued=NOW - timedelta(minutes=10), ttl=timedelta(minutes=5))
    assert _reason(raw) == RejectReason.EXPIRED


def test_unknown_clock_offset_is_refused():
    assert _reason(make_envelope(issued=NOW), server_now=None) == RejectReason.CLOCK_UNTRUSTED


@pytest.mark.parametrize("raw", [None, [], {"v": 1}, {"v": "x"}, {**{"v": 1}, "command_id": "not-a-uuid"}], ids=str)
def test_malformed_envelopes(raw):
    with pytest.raises(CommandRejected) as caught:
        CommandEnvelope.parse(raw)
    assert caught.value.reason == RejectReason.MALFORMED


def test_wrong_version_is_refused():
    raw = make_envelope(issued=NOW)
    raw["v"] = 2
    assert _reason(raw) == RejectReason.UNSUPPORTED_VERSION


def test_wire_time_round_trip():
    assert wire_time(NOW) == "2026-12-21T10:00:30Z"


# --- pinned keys --------------------------------------------------------------------------------------------------


def test_pin_once_and_never_replaced_by_a_fetch(tmp_path):
    pins = PinnedCommandKeys(tmp_path)
    first = [{"key_id": "a", "public_key": public_text(Ed25519PrivateKey.generate())}]
    second = [{"key_id": "b", "public_key": public_text(Ed25519PrivateKey.generate())}]

    assert pins.pin(first, source="tls_fetch") is True
    assert pins.pin(second, source="tls_fetch") is False
    assert set(pins.load()) == {"a"}
    assert pins.pin(second, source="enrollment", replace=True) is True
    assert set(pins.load()) == {"b"}
    assert pins.source() == "enrollment"


def test_invalid_keys_are_never_pinned(tmp_path):
    pins = PinnedCommandKeys(tmp_path)
    assert pins.pin([{"key_id": "a", "public_key": b64url(b"junk")}, "x", {"key_id": 3}], source="t") is False
    assert pins.load() == {}


def test_corrupt_pin_file_trusts_nothing(tmp_path):
    (tmp_path / "command_keys.json").write_text("{not json", encoding="utf-8")
    assert PinnedCommandKeys(tmp_path).load() == {}
