import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class RateLimiter:
    """Fixed-window limiter backed by Redis.

    Redis unavailability fails open so an infrastructure outage does not take
    down the control plane. Worker traffic does not pass through this limiter.
    """

    def __init__(self, redis: Any, *, limit_per_minute: int) -> None:
        self.redis = redis
        self.limit = limit_per_minute

    async def check(self, identifier: str) -> RateLimitResult:
        now = time.time()
        window = int(now // 60)
        retry_after = max(1, 60 - int(now % 60))
        key = f"relay:ratelimit:{identifier}:{window}"
        try:
            count = int(await self.redis.incr(key))
            if count == 1:
                await self.redis.expire(key, 61)
            if count > self.limit:
                ttl = int(await self.redis.ttl(key))
                return RateLimitResult(
                    allowed=False,
                    limit=self.limit,
                    remaining=0,
                    retry_after=ttl if ttl > 0 else retry_after,
                )
            return RateLimitResult(
                allowed=True,
                limit=self.limit,
                remaining=max(0, self.limit - count),
                retry_after=retry_after,
            )
        except Exception:  # noqa: BLE001 - rate limiting must fail open
            return RateLimitResult(
                allowed=True,
                limit=self.limit,
                remaining=self.limit,
                retry_after=retry_after,
            )
