# Authentication

## API keys

External integrations authenticate to `/api/v1` with an API key:

```
X-API-Key: rk_...
```

or

```
Authorization: Bearer rk_...
```

Keys are generated as `rk_` plus 32 random URL-safe bytes. Relay stores only the SHA-256 hash and a short display prefix. The complete secret is returned exactly once, at creation or rotation.

Each key has a name, description, scopes, optional expiry, creation time, last-used time, and revocation time.

## Lifecycle

- Create: `POST /api/v1/api-keys`
- List: `GET /api/v1/api-keys` (prefix only, never the secret)
- Get: `GET /api/v1/api-keys/{id}`
- Revoke: `POST /api/v1/api-keys/{id}/revoke`
- Rotate: `POST /api/v1/api-keys/{id}/rotate` (revokes the old key, returns a new secret)

Expired and revoked keys return `401` with `api_key_expired` or `api_key_revoked`. Unknown keys return `invalid_api_key`.

## Development mode

`RELAY_REQUIRE_API_AUTH=false` allows unauthenticated access with all scopes. Development Compose sets this. It must be `true` outside a trusted environment. Supplying an invalid key is rejected even in development mode.

## Worker authentication

Workers use a separate per-worker bearer token under `/internal/v1`. Worker tokens are not API keys, are never accepted by `/api/v1`, and are stored as hashes after one-time registration.

## Bootstrap

Key management is itself an API resource. In a production deployment, provision the first key out of band or through an operator-only mechanism before enabling external access. User-level admin authentication is a later production-readiness concern.