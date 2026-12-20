import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const API = process.env.RELAY_API_URL ?? 'http://localhost:8000'
export const BASE_URL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:3000'

export interface TestCredentials {
  email: string
  password: string
}

export async function authenticate(
  page: Page,
  request: APIRequestContext,
): Promise<TestCredentials> {
  const email = `ui-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`
  const password = 'correct horse battery staple'
  const response = await request.post(`${API}/api/v1/auth/signup`, {
    data: {
      email,
      password,
      display_name: 'UI Tester',
      invite_code: process.env.RELAY_SIGNUP_CODE ?? 'relay-dev-signup',
    },
  })
  expect(response.ok(), await response.text()).toBeTruthy()
  const body = (await response.json()) as { session_token: string }
  await page.context().addCookies([
    {
      name: 'relay_session',
      value: body.session_token,
      url: new URL(BASE_URL).origin,
      httpOnly: true,
      sameSite: 'Lax',
    },
  ])
  return { email, password }
}
