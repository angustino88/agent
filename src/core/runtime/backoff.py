"""Bounded exponential backoff, fleet jitter, and auth-revocation circuit breaker.

Follows ``docs/agent-platform/device-design.md`` (bounded exponential backoff with jitter,
``Retry-After`` wins, revocation stops aggressive retries) and ``agent-cli.md`` (heartbeat
interval with jitter).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Optional

RandFn = Callable[[float, float], float]


def jittered_interval(
    interval_s: float,
    *,
    jitter_ratio: float = 0.15,
    min_interval_s: float = 1.0,
    rand_uniform: RandFn = random.uniform,
) -> float:
    """Return *interval_s* perturbed by ``±jitter_ratio`` to avoid fleet-wide thundering herds."""
    base = max(min_interval_s, float(interval_s))
    ratio = max(0.0, min(0.5, float(jitter_ratio)))
    if ratio == 0.0:
        return base
    span = base * ratio
    return max(min_interval_s, base + rand_uniform(-span, span))


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded exponential backoff policy with jitter and server ``Retry-After`` precedence."""

    base_s: float = 5.0
    max_s: float = 300.0
    factor: float = 2.0
    jitter_ratio: float = 0.2
    auth_backoff_s: float = 300.0  # slow probe cadence after repeated 401 Unauthenticated

    def delay_for_attempt(
        self,
        attempt: int,
        *,
        retry_after: Optional[float] = None,
        rand_uniform: RandFn = random.uniform,
    ) -> float:
        """Compute wait time in seconds for 1-based failure *attempt*.

        When the backend supplies ``Retry-After``, it always takes precedence (clamped to ``>= 1s``).
        """
        if retry_after is not None and retry_after > 0:
            # Add small positive jitter (0..10%) so clients released at the same Retry-After stagger.
            extra = rand_uniform(0.0, max(0.5, min(10.0, retry_after * 0.1)))
            return max(1.0, float(retry_after) + extra)
        exp = max(0, int(attempt) - 1)
        raw = min(self.max_s, self.base_s * (self.factor**exp))
        return jittered_interval(raw, jitter_ratio=self.jitter_ratio, min_interval_s=1.0, rand_uniform=rand_uniform)


class FailureTracker:
    """Tracks consecutive transient vs authentication failures for one background loop."""

    def __init__(self, policy: Optional[RetryPolicy] = None, *, auth_trip_threshold: int = 3):
        self.policy = policy or RetryPolicy()
        self.auth_trip_threshold = max(1, int(auth_trip_threshold))
        self.consecutive_failures: int = 0
        self.consecutive_auth_failures: int = 0
        self.last_error: Optional[str] = None

    @property
    def is_auth_tripped(self) -> bool:
        return self.consecutive_auth_failures >= self.auth_trip_threshold

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.consecutive_auth_failures = 0
        self.last_error = None

    def record_failure(
        self,
        error: str,
        *,
        is_auth_error: bool = False,
        retry_after: Optional[float] = None,
        rand_uniform: RandFn = random.uniform,
    ) -> float:
        """Record a failed attempt and return the recommended delay before the next attempt."""
        self.consecutive_failures += 1
        self.last_error = str(error)[:300]
        if is_auth_error:
            self.consecutive_auth_failures += 1
            if self.is_auth_tripped:
                return jittered_interval(
                    self.policy.auth_backoff_s,
                    jitter_ratio=self.policy.jitter_ratio,
                    min_interval_s=5.0,
                    rand_uniform=rand_uniform,
                )
        else:
            self.consecutive_auth_failures = 0
        return self.policy.delay_for_attempt(
            self.consecutive_failures, retry_after=retry_after, rand_uniform=rand_uniform
        )
