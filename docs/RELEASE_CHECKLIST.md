# Release checklist

Relay version: **0.1.0 (unreleased)**.

## Blocking decisions

- [ ] Select a license. No license has been chosen; do not publish without the repository owner's decision.
- [ ] Confirm the supported deployment topology and TLS owner.
- [ ] Decide whether webhook secrets require envelope encryption before release.
- [ ] Authorize any package publication; none has been performed.

## Verification

- [x] Backend tests pass (296 at the Phase 9 checkpoint; rerun after final changes)
- [x] Frontend lint, typecheck, and production build pass
- [x] Playwright dashboard suite passes (13)
- [x] Python SDK tests and wheel build pass
- [x] TypeScript SDK build and tests pass
- [x] Alembic fresh upgrade, downgrade, and upgrade pass
- [x] Production Compose configuration validates
- [x] PostgreSQL logical backup/restore verified
- [x] Redis outage behavior verified
- [x] Dependency audits recorded
- [x] Deployment/operations/security documentation exists

## Release preparation

- [x] Changelog created
- [x] `.env.example` documents required configuration
- [x] Production settings validation rejects unsafe defaults
- [x] Non-root backend image builds
- [x] Bootstrap API key CLI works
- [x] CI covers backend, frontend, SDKs, and Compose
- [ ] Tag a release
- [ ] Publish container images (requires authorization)
- [ ] Publish SDK packages (requires authorization)

## Rollback

Keep the previous application image and a verified database backup. Prefer restoring the backup over an untested schema downgrade after production data exists.