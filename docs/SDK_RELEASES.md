# SDK releases

## Versioning

Both SDKs follow semantic versioning independently of the Relay server and of each other.

- **Patch:** bug fixes, no API change.
- **Minor:** additive methods, fields, or types.
- **Major:** breaking API, type, or runtime changes.

Each release documents the targeted `/api/v1` contract. SDKs retry only safe operations: reads and writes that carry an idempotency key.

## Current status

`relay-sdk` (Python) and `@relay/sdk` (TypeScript) are local packages at version `0.1.0` in this repository. They have **not** been published to PyPI or npm. No registry credentials or release automation exist in this phase.

## Local verification

```sh
# Python
cd relay-python && uv sync --group dev && uv run pytest

# TypeScript
cd relay-js && npm install && npm run build && npm test
```

Package builds were verified locally. Do not claim a package is available from a registry until an authorized release is actually made.