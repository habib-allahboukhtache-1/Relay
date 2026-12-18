import random

import pytest
from pydantic import ValidationError

from relay.domain.retry import RetryPolicy, RetryStrategy


def policy(**overrides) -> RetryPolicy:
    values = {
        "max_attempts": 4,
        "strategy": RetryStrategy.EXPONENTIAL,
        "initial_delay_seconds": 2.0,
        "max_delay_seconds": 20.0,
        "backoff_multiplier": 3.0,
        "jitter": 0.0,
    }
    values.update(overrides)
    return RetryPolicy(**values)


def test_fixed_delay_does_not_grow() -> None:
    retry = policy(strategy=RetryStrategy.FIXED, initial_delay_seconds=5)

    assert retry.delay_for_attempt(1) == 5
    assert retry.delay_for_attempt(3) == 5


def test_exponential_delay_grows_and_caps() -> None:
    retry = policy()

    assert retry.delay_for_attempt(1) == 2
    assert retry.delay_for_attempt(2) == 6
    assert retry.delay_for_attempt(3) == 18
    assert retry.delay_for_attempt(4) == 20


def test_jitter_stays_within_bounds() -> None:
    retry = policy(jitter=1.0, max_delay_seconds=100)
    rng = random.Random(7)
    base = 2.0

    delays = [retry.delay_for_attempt(2, rng=rng) for _ in range(100)]

    assert all(0 <= delay <= base * 3 for delay in delays)
    assert len(set(delays)) > 1


def test_attempt_number_must_be_positive() -> None:
    with pytest.raises(ValueError):
        policy().delay_for_attempt(0)


def test_invalid_policy_is_rejected() -> None:
    with pytest.raises(ValidationError):
        policy(max_attempts=0)
    with pytest.raises(ValidationError):
        policy(initial_delay_seconds=30, max_delay_seconds=10)
    with pytest.raises(ValidationError):
        policy(jitter=2)
