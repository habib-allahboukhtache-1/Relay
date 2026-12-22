import { expect, test } from '@playwright/test'

import { API } from './auth'

test('unauthenticated visitors see the landing page and public docs', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Enqueue the work. Relay runs it.' })).toBeVisible()
  await expect(page.getByText('pip install relay-queue')).toBeVisible()
  await expect(page.getByText('npm install relay-queue')).toBeVisible()

  await page.getByRole('link', { name: 'Read the quickstart' }).first().click()
  await expect(page).toHaveURL(/\/docs$/)
  await expect(page.getByRole('heading', { name: 'Quickstart' })).toBeVisible()

  await page.getByRole('link', { name: 'Python SDK' }).first().click()
  await expect(page).toHaveURL(/\/docs\/python$/)
  await expect(page.getByText('pip install relay-queue')).toBeVisible()
})

test('unauthenticated visitors are redirected to login from protected pages', async ({ page }) => {
  await page.goto('/queues')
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
  await page.getByRole('button', { name: 'Create account' }).click()

  // This assertion covers the whole chain: signup (bcrypt hashing ~1-3s),
  // the 303 redirect to /onboarding, and the force-dynamic onboarding page
  // fetching the user plus their queue/key state. Under parallel worker load
  // that exceeds the default 5s.
  await expect(page.getByRole('heading', { name: 'Get started with Relay' })).toBeVisible({
    timeout: 20_000,
  })
  await expect(page.getByText('Welcome, Flow.').first()).toBeVisible()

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
