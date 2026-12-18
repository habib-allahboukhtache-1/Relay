# Rate limiting

## Behavior

- Fixed one-minute window per API-key ID, or per client IP in development mode.
- Default limit: 600 requests per minute (`RELAY_API_RATE_LIMIT_PER_MINUTE`).
- Toggle: `RELAY_RATE_LIMIT_ENABLED`.
- Successful responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset`.
- Exceeding the limit returns `429 rate_limited` with `Retry-After`.

Only `/api/v1` traffic is limited. Worker registration, claim, heartbeat, and report traffic under `/internal/v1` is separate and is not throttled by the developer API limiter.

The limiter uses Redis counters. If Redis is unavailable, it fails open (requests are allowed) so an infrastructure outage does not stop the API; this is logged as a resilience trade-off rather than a strict guarantee.

## Other protections

- Job payloads are limited to 256 KiB.
- List endpoints cap `limit` at 100.
- Request schemas forbid unknown fields on write bodies.
- Webhook deliveries have per-endpoint timeouts.
- Worker concurrency is capped at 64.

A reverse proxy should still enforce a global body-size limit and TLS in production.