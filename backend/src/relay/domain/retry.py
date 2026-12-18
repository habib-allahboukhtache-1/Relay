import random
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RetryStrategy(StrEnum):
    FIXED = "FIXED"
    EXPONENTIAL = "EXPONENTIAL"


class RetryPolicy(BaseModel):
    """Validated retry configuration stored as JSON on queues and jobs.

    ``max_attempts`` counts the first execution. ``delay_for_attempt`` is
    called with the number of the attempt that just failed.
    """

    model_config = ConfigDict(extra="forbid")

    max_attempts: int = Field(default=3, ge=1, le=20)
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL
    initial_delay_seconds: float = Field(default=5.0, ge=0, le=3600)
    max_delay_seconds: float = Field(default=300.0, ge=0, le=86_400)
    backoff_multiplier: float = Field(default=2.0, ge=1.0, le=10.0)
    jitter: float = Field(default=0.2, ge=0, le=1)

    @model_validator(mode="after")
    def max_delay_covers_initial_delay(self) -> "RetryPolicy":
        if self.max_delay_seconds < self.initial_delay_seconds:
            raise ValueError("max_delay_seconds must be at least initial_delay_seconds.")
        return self

    def delay_for_attempt(self, attempt_number: int, *, rng: random.Random | None = None) -> float:
        if attempt_number < 1:
            raise ValueError("attempt_number must be at least 1.")

        if self.strategy is RetryStrategy.FIXED:
            base = self.initial_delay_seconds
        else:
            base = self.initial_delay_seconds * (self.backoff_multiplier ** (attempt_number - 1))
        base = min(base, self.max_delay_seconds)

        if self.jitter > 0 and base > 0:
            source = rng or random
            base = max(0.0, base - source.uniform(0, base * self.jitter))

        return round(min(base, self.max_delay_seconds), 3)


DEFAULT_RETRY_POLICY = RetryPolicy()
