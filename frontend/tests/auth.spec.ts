import { expect, test } from '@playwright/test'

import { API } from './auth'

test('unauthenticated visitors are redirected to login', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
})

test('signup creates a session and logout clears it', async ({ page, request }) => {
  const email = `flow-${Date.now()}@example.com`
  const password = 'correct horse battery staple'
  await page.goto('/signup')
  await page.getByLabel('Display name').fill('Flow Tester')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByLabel('Invite code').fill(process.env.RELAY_SIGNUP_CODE ?? 'relay-dev-signup')
  await page.getByRole('button', { name: 'Create account' }).click()

  // This assertion covers the whole chain: signup (bcrypt hashing ~1-3s),
  // the 303 redirect, and the force-dynamic overview page fanning out to
  // ~18 API calls. Under parallel worker load that exceeds the default 5s.
  await expect(page.getByRole('heading', { name: 'Operations overview' })).toBeVisible({
    timeout: 20_000,
  })
  await expect(page.getByText('Flow Tester').first()).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).first().click()
  await expect(page).toHaveURL(/\/login/)

  const login = await request.post(`${API}/api/v1/auth/login`, {
    data: { email, password },
  })
  expect(login.ok()).toBeTruthy()
})

test('invalid login shows a useful error', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill('nobody@example.com')
  await page.getByLabel('Password').fill('wrong password')
  await page.getByRole('button', { name: 'Sign in' }).click()

  // The real alert is a <p role="alert">; Next.js also renders an empty
  // aria-live announcer div with role="alert", so scope to the paragraph.
  await expect(page.locator('p[role="alert"]')).toContainText('Email or password is incorrect.')
})
