import { expect, test } from '@playwright/test'

import { API, BASE_URL } from './auth'

test('a new user creates their first queue from the onboarding checklist', async ({
  page,
  request,
}) => {
  // A fresh account keeps the checklist deterministic: the shared per-worker
  // session may already own queues/keys from earlier tests in this worker.
  const email = `onboard-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`
  const signup = await request.post(`${API}/api/v1/auth/signup`, {
    data: { email, password: 'correct horse battery staple', display_name: 'Onboard Tester' },
  })
  expect(signup.ok(), await signup.text()).toBeTruthy()
  const { session_token } = (await signup.json()) as { session_token: string }
  await page.context().addCookies([
    {
      name: 'relay_session',
      value: session_token,
      url: new URL(BASE_URL).origin,
      httpOnly: true,
      sameSite: 'Lax',
    },
  ])

  await page.goto('/onboarding')
  await expect(page.getByRole('heading', { name: 'Get started with Relay' })).toBeVisible()

  const queueName = `onboard-queue-${Date.now()}`
  // Scope to the queue form: the embedded API-key form also has a "Name" field.
  const queueForm = page
    .locator('form')
    .filter({ has: page.getByRole('button', { name: 'Create queue' }) })
  await queueForm.getByLabel('Name').fill(queueName)
  await queueForm.getByRole('button', { name: 'Create queue' }).click()

  // The queue step flips to done once the control plane confirms the queue.
  await expect(page.getByText('You already have a queue.')).toBeVisible({ timeout: 15_000 })

  // End-to-end proof the queue really exists, not just the checklist state.
  await page.goto('/queues')
  await expect(page.getByRole('link', { name: queueName })).toBeVisible()
})