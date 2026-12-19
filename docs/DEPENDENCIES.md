# Dependency and supply-chain review

## Results

| Ecosystem | Command | Result |
| --- | --- | --- |
| Backend Python | `pip-audit` against exported production requirements | No known vulnerabilities |
| Frontend npm | `npm audit --omit=dev` | 0 vulnerabilities |
| TypeScript SDK npm | `npm audit` after Vitest 5.1.2 upgrade | 0 vulnerabilities |

The TypeScript SDK's development-only Vitest/tinypool advisories were resolved by upgrading Vitest from 3.x to 5.1.2; build and all 4 SDK tests pass.

## Inventory

- Backend: FastAPI, SQLAlchemy 2, asyncpg, Alembic, Pydantic, pydantic-settings, structlog, redis, httpx, uvicorn, croniter, python-dateutil, tzdata, OpenTelemetry, prometheus-client.
- Frontend: Next.js 16, React 19, Tailwind CSS 4, lucide-react, clsx, tailwind-merge, @xyflow/react, TypeScript, ESLint, Playwright.
- Python SDK: httpx, pydantic.
- TypeScript SDK: no runtime dependencies; TypeScript and Vitest for development.
- Base images: `python:3.12-slim`, `node:24-alpine`, `postgres:16-alpine`, `redis:7-alpine`.
- GitHub Actions: `actions/checkout@v4`, `actions/setup-node@v4`, `astral-sh/setup-uv@v5`.

## Supply-chain controls

- Lockfiles: `backend/uv.lock`, `relay-python/uv.lock`, `frontend/package-lock.json`, `relay-js/package-lock.json`.
- CI installs with lockfile-based commands.
- No packages are published and no registry credentials are configured.
- The backend runtime image excludes the build toolchain.

## Remaining concerns

- Container images are pinned by tag, not digest.
- GitHub Actions are pinned by major tag, not commit SHA.
- No automated dependency-update bot or SBOM/provenance attestation is configured.
- No third-party penetration test or formal threat model review has been performed.