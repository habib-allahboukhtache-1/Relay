# SDK releases

## Versioning

Both SDKs follow semantic versioning independently of the Relay server and of each other.

- **Patch:** bug fixes, no API change.
- **Minor:** additive methods, fields, or types.
- **Major:** breaking API, type, or runtime changes.

Each release documents the targeted `/api/v1` contract. SDKs retry only safe operations: reads and writes that carry an idempotency key.

## Current status

`relay-queue` `0.1.0` is published and installs cleanly from both registries:

- **PyPI:** `pip install relay-queue` (verified from a clean venv, Dec 2026)
- **npm:** `npm install relay-queue` (verified from a clean install, Dec 2026)

Publishing is manual per release (`uv publish` for Python; `npm publish` for TypeScript, which requires an account with 2FA enabled). Resolved the PyPI token after first publish and scoped future tokens to the project.

## Local verification

```sh
# Python
cd relay-python && uv sync --group dev && uv run pytest

# TypeScript
cd relay-js && npm install && npm run build && npm test
```

Package builds were verified locally. Do not claim a package is available from a registry until an authorized release is actually made.