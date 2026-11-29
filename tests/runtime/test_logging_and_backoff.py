import json
import logging

from src.core.runtime import (
    FailureTracker,
    JsonLineFormatter,
    RetryPolicy,
    SecretRedactingFilter,
    configure_agent_logging,
    jittered_interval,
    redact_secrets,
)


def test_redact_secrets_scrubs_grants_tokens_signatures_and_pem():
    raw = (
        "token eg_BareGrant98765 "
        "grant=eg_SuperSecretGrant12345 "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
        "X-Agent-Signature: abcdefgh12345678 "
        '{"private_key": "rawkeybytes"}'
    )
    scrubbed = redact_secrets(raw)
    assert "BareGrant98765" not in scrubbed
    assert "SuperSecretGrant" not in scrubbed
    assert "eyJhbGciOiJIUzI1NiJ9" not in scrubbed
    assert "abcdefgh12345678" not in scrubbed
    assert "rawkeybytes" not in scrubbed
    assert "eg_[REDACTED]" in scrubbed
    assert "[REDACTED]" in scrubbed


def test_secret_redacting_filter_and_json_formatter_never_leak(tmp_path):
    logger, log_path = configure_agent_logging(
        tmp_path / "logs",
        logger_name="test.runtime.json",
        level="INFO",
        json_logs=True,
        console=False,
    )
    assert log_path is not None and log_path.exists()
    logger.info("Using grant %s with Bearer token", "eg_SensitiveGrant99999")
    for h in logger.handlers:
        h.flush()

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["level"] == "INFO"
    assert "SensitiveGrant99999" not in entry["msg"]
    assert "eg_[REDACTED]" in entry["msg"]
    assert isinstance(entry["pid"], int)

    # Also verify standalone filter + formatter directly
    flt = SecretRedactingFilter()
    rec = logging.LogRecord("x", logging.WARNING, __file__, 1, "secret=%s", ("eg_Another12345",), None)
    assert flt.filter(rec) is True
    assert "Another12345" not in JsonLineFormatter().format(rec)


def test_jittered_interval_stays_within_bounds():
    assert jittered_interval(60.0, jitter_ratio=0.15, rand_uniform=lambda a, b: a) == 51.0
    assert jittered_interval(60.0, jitter_ratio=0.15, rand_uniform=lambda a, b: b) == 69.0
    assert jittered_interval(0.1, jitter_ratio=0.5, min_interval_s=1.0, rand_uniform=lambda a, b: a) == 1.0


def test_retry_policy_exponential_backoff_and_retry_after_precedence():
    policy = RetryPolicy(base_s=5.0, max_s=60.0, factor=2.0, jitter_ratio=0.0)
    assert policy.delay_for_attempt(1) == 5.0
    assert policy.delay_for_attempt(2) == 10.0
    assert policy.delay_for_attempt(3) == 20.0
    assert policy.delay_for_attempt(10) == 60.0

    # Retry-After always wins over exponential backoff
    delay = policy.delay_for_attempt(1, retry_after=120.0, rand_uniform=lambda a, b: 0.0)
    assert delay == 120.0


def test_failure_tracker_trips_auth_circuit_breaker_and_resets_on_success():
    policy = RetryPolicy(base_s=5.0, max_s=60.0, jitter_ratio=0.0, auth_backoff_s=300.0)
    tracker = FailureTracker(policy, auth_trip_threshold=3)

    assert tracker.record_failure("401", is_auth_error=True) == 5.0
    assert not tracker.is_auth_tripped
    assert tracker.record_failure("401", is_auth_error=True) == 10.0
    assert not tracker.is_auth_tripped
    assert tracker.record_failure("401", is_auth_error=True) == 300.0
    assert tracker.is_auth_tripped

    tracker.record_success()
    assert not tracker.is_auth_tripped
    assert tracker.consecutive_failures == 0
    assert tracker.last_error is None
