"""service_gateway.RetryPolicy and pkgman.Version."""

import pytest

from src.service_gateway.retry import RetryPolicy


def test_retry_policy_backoff_sequence():
    policy = RetryPolicy(max_retries=3, backoff_factor=0.5)
    assert [policy.delay_for(n) for n in (1, 2, 3, 4)] == [0.0, 0.5, 1.0, 2.0]
    assert RetryPolicy(backoff_factor=0).delay_for(5) == 0.0


def test_retry_policy_status_matching():
    policy = RetryPolicy(retry_on_status=[503])
    assert policy.retry_on_status == (503,)
    assert policy.should_retry_response(503)
    assert not policy.should_retry_response(500)
    assert not policy.should_retry_response(None)


@pytest.mark.parametrize("kwargs", [{"max_retries": -1}, {"backoff_factor": -0.1}])
def test_retry_policy_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        RetryPolicy(**kwargs)


def test_pkgman_version_ordering():
    pytest.importorskip("dirsync")
    from src.pkgman.version import InvalidVersion, Version

    assert Version("1.2.10") > Version("1.2.9")
    assert Version("2.0.0-rc1") < Version("2.0.0")
    assert Version("2.0.0-rc1").is_prerelease
    assert (Version("1.2.3").major, Version("1.2.3").minor, Version("1.2.3").patch) == (1, 2, 3)
    assert len({Version("1.0.0"), Version("1.0.0")}) == 1
    with pytest.raises(InvalidVersion):
        Version("1.2")
