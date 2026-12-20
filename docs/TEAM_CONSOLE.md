# Team console authentication

## What it is

Relay now supports user accounts and sessions for a **single trusted team workspace**. It is authentication, not multi-tenancy.

Every signed-in user can operate the same Relay data: the same queues, jobs, workers, workflows, schedules, API keys, and webhooks. Do not invite untrusted users.

## Accounts

- Email and display name, unique lowercase email.
- Passwords are hashed with Argon2id; plaintext is never stored.
- Accounts can be deactivated by an operator in the database.
- The **first** account can sign up without a code.
- Later accounts require the deployment's `RELAY_SIGNUP_CODE`, when configured. If no code is configured after the first user, signup is closed.

## Sessions

- Opaque random session tokens.
- Only a SHA-256 hash is stored in `user_sessions`.
- Seven-day default lifetime (`RELAY_SESSION_TTL_HOURS`).
- Revocation on logout.
- The dashboard stores the token in an `HttpOnly`, `SameSite=Lax` cookie, marked `Secure` when the request is HTTPS.

## API

- `POST /api/v1/auth/signup`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`

Auth endpoints are separate from API-key-protected management routes and from worker authentication. They are rate-limited per client IP in Redis (fail-open if Redis is unavailable).

The dashboard's server actions set and clear the browser cookie. The Relay API key remains server-side.

## Dashboard protection

Next.js middleware redirects visitors without a session cookie to `/login`. The dashboard shell then validates the session against the Relay API and redirects invalid or expired sessions. Every mutation server action also requires a valid user session.

## Not implemented

- Workspaces or organizations.
- Per-user data isolation.
- Roles or permissions between users.
- Email verification or password reset.
- OAuth/SSO.
- Invitations beyond the shared signup code.

These are required before treating the console as a multi-customer SaaS.
