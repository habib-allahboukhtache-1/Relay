# API versioning

## Namespaces

- `/api/v1` is the public application API.
- `/internal/v1` is Relay's worker protocol.
- `/health/*` is operational and unversioned.

The two versioned namespaces evolve independently: a worker runtime upgrade does not require an SDK release, and an SDK release does not change worker transport.

## Compatibility policy

Within `v1` Relay makes additive changes only:

- New optional request fields.
- New response fields (clients must tolerate unknown fields).
- New endpoints and resources.
- New enum values where documented as open.

Breaking changes require a new path version (`/api/v2`). Relay will keep `v1` available through a documented deprecation window with `Deprecation` and `Sunset` response headers.

## SDK versions

SDKs are independently versioned (`relay-sdk` Python, `@relay/sdk` TypeScript) and target an API namespace. Patch releases fix bugs, minor releases add endpoints or types, and major releases may require a new API version. SDKs must not silently retry unsafe writes.

## Unsupported versions

Unknown API versions return `404`. Clients should pin both the SDK version and the API base URL and read `/openapi.json` for the deployed contract.