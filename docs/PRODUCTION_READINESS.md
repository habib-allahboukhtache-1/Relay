# Production readiness audit

## Verdict

Relay is production-prepared at the application level, with the unresolved risks below stated explicitly. It is **not** claimed to be risk-free or fully hardened for an untrusted public internet without TLS, operator authentication, secret-at-rest protection, and a license decision.

## Findings by severity

| Severity | Finding | Resolution |
| --- | --- | --- |
| Critical | First API key could not be created once auth was enforced | **Fixed:** `relay-admin create-api-key` bootstraps a hashed, scoped key directly in the database |
| High | Webhook signing secrets are stored reversibly in PostgreSQL | **Open:** required to compute HMAC; restrict DB access, encrypt volumes, and add envelope encryption before hostile multi-tenant use |
| High | No TLS termination is provided by Compose | **Open (deployment responsibility):** terminate TLS at a reverse proxy/load balancer; HSTS is sent in production |
| High | No user-level administrator identity; a key with `api_keys:manage` can mint more keys | **Accepted for the trusted single control plane:** document least privilege and rotate keys; revisit for multi-user deployments |
| High | No license has been selected | **Open:** repository-owner decision; do not publish a release without it |
| Medium | Residual DNS-rebinding risk between webhook validation and connection | **Mitigated:** revalidate before delivery, disable redirects, reject private/loopback/link-local; add egress policy |
| Medium | Rate limiting fails open when Redis is unavailable | **Accepted trade-off:** availability over strict throttling; documented and validated |
| Medium | Python async SDK is a thread-offloaded facade | **Documented:** awaitable API, no event-loop blocking, not native async transport |
| Medium | Worker execution spans are not persisted | **Documented:** trace context propagates into API spans and logs |
| Medium | Alert notification delivery lacks a live-receiver end-to-end test | **Documented:** outbox and dispatcher implemented |
| Medium | Container images are pinned by tag, not digest | **Open:** pin digests in a release process |
| Low | Development Compose disables API authentication | **Intentional:** production settings validator rejects this when `RELAY_ENV=production` |
| Low | No automated Helm/Kubernetes manifest | **Out of scope:** Compose is the supported deployment in this phase |

## Implemented hardening

- Production settings validator rejects development credentials, disabled API auth, missing metrics token, wildcard hosts, localhost CORS, private webhook networks, and non-JSON logs.
- Security headers, HSTS in production, TrustedHost middleware, and request body-size limits.
- Multi-stage non-root backend image with healthcheck and no build toolchain at runtime.
- Production Compose stack with required secrets, internal-only PostgreSQL/Redis, migrations gate, worker profile, and health dependencies.
- `relay-admin` bootstrap CLI and pluggable worker task modules.
- CI validates backend, frontend, Compose, both SDKs, and the production Compose configuration.
- Dependency audits: npm production/development audit clean after Vitest upgrade; `pip-audit` found no known Python vulnerabilities.
- Logical PostgreSQL backup/restore executed successfully, including Alembic version and a sentinel row.
- Redis outage validated: liveness stayed 200, readiness was 503, job submission still worked, readiness recovered after Redis restarted.

## Checklist

- [x] Configuration validation and documented environment
- [x] Secrets not committed; `.env` ignored
- [x] API key hashing, scopes, revocation, rotation
- [x] Worker/API credential separation
- [x] Webhook HMAC, retry, SSRF controls
- [x] Migrations up/down verified
- [x] Backup and restore verified
- [x] Redis failure behavior verified
- [x] Docker production configuration
- [x] CI for all components
- [x] Health/readiness and metrics
- [x] Dependency audits
- [x] Deployment and operations documentation
- [ ] Webhook secrets encrypted at rest
- [ ] License selected
- [ ] Digest-pinned images
- [ ] Multi-host load test