import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const API = process.env.RELAY_API_URL ?? 'http://localhost:8000'
export const BASE_URL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:3000'

export interface TestCredentials {
  email: string
  password: string
}

/**
 * One session per Playwright worker process. Resources are owner-scoped, so
 * each worker's seeds and UI mutations stay inside its own user's workspace;
 * reusing one session per worker keeps /auth/signup (rate-limited per client
 * IP) from being exhausted by a fully parallel suite.
 */
let cachedSession: { token: string; credentials: TestCredentials } | null = null

async function createSession(
  request: APIRequestContext,
): Promise<{ token: string; credentials: TestCredentials }> {
  const email = `ui-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`
  const password = 'correct horse battery staple'
  const response = await request.post(`${API}/api/v1/auth/signup`, {
    data: {
      email,
      password,
      display_name: 'UI Tester',
    },
  })
  expect(response.ok(), await response.text()).toBeTruthy()
  const body = (await response.json()) as { session_token: string }
  return { token: body.session_token, credentials: { email, password } }
}

/**
 * The worker's session, created on first use. Seeding via the raw API must
 * authenticate with this token: unauthenticated dev-bypass requests create
 * platform-owned (unscoped) resources that the session-scoped UI cannot see.
 */
export async function ensureSession(
  request: APIRequestContext,
): Promise<{ token: string; credentials: TestCredentials }> {
  if (!cachedSession) {
    cachedSession = await createSession(request)
  }
  return cachedSession
}

export async function authenticate(
  page: Page,
  request: APIRequestContext,
): Promise<TestCredentials> {
  const session = await ensureSession(request)
  await page.context().addCookies([
    {
      name: 'relay_session',
      value: session.token,
      url: new URL(BASE_URL).origin,
      httpOnly: true,
      sameSite: 'Lax',
    },
  ])
  return session.credentials
}