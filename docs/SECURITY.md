# Security

## Authentication model

- External clients use API keys (`rk_...`) through `X-API-Key` or `Authorization: Bearer`.
- Workers use separate one-time bearer tokens under `/internal/v1`.
- API key secrets are stored as SHA-256 hashes with a short display prefix.
- Scopes are enforced centrally by one guard on every public router.
- Development mode may disable API authentication; production configuration validation refuses to start when it is disabled.

## Key lifecycle

Create, list (prefix only), revoke, and rotate through `/api/v1/api-keys`. The full secret is returned once. Rotate revokes the old key and returns a replacement. Keys may expire. `last_used_at` is updated on successful authentication.

Bootstrap the first key with:

```sh
relay-admin create-api-key --name bootstrap
```

## Webhooks

- HMAC-SHA256 over `timestamp.body`.
- Stable event ID for deduplication.
- Previous signature remains valid as `v1_old` for 24 hours after rotation.
- Destinations reject credentials, fragments, non-HTTP(S) schemes, and private/loopback/link-local/reserved addresses at registration and again before delivery.
- Redirects are disabled.
- Retryable failures use capped exponential backoff.

Residual risk: DNS rebinding between resolution and connection. Use egress network policy.

## Network and headers

- Security headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`; HSTS in production.
- TrustedHost is enforced when explicit allowed hosts are configured.
- Request bodies are limited by `RELAY_MAX_REQUEST_BODY_BYTES`; job payloads have a stricter 256 KiB limit.
- CORS is explicit; production validation rejects wildcards and localhost.
- PostgreSQL and Redis are not published in the production Compose stack.
- Reverse-proxy TLS is required in real deployments.

## Secrets

Never commit `.env`, API keys, worker tokens, webhook secrets, or database passwords. The API returns webhook and API key secrets only at creation/rotation. Structured logs redact secret-keyed fields recursively.

## Known security limitations

- Webhook signing secrets are stored reversibly in the database.
- API-key management has no separate human administrator identity.
- Rate limiting fails open when Redis is unavailable.
- Metrics are unauthenticated unless `RELAY_METRICS_TOKEN` is configured.
- Container images are not digest-pinned.
- No formal penetration test or third-party security audit has been performed.