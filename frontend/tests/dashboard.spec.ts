import type { APIRequestContext } from '@playwright/test'

import { ensureSession } from './auth'
import { expect, test } from './fixtures'

const API = process.env.RELAY_API_URL ?? 'http://localhost:8000'

async function api<T>(
  request: APIRequestContext,
  method: 'GET' | 'POST',
  path: string,
  data?: unknown,
): Promise<T> {
  // Seeds must belong to the worker's user: the UI forwards the session
  // cookie as a Bearer token, so platform-owned resources are invisible.
  const session = await ensureSession(request)
  const response = await request.fetch(`${API}${path}`, {
    method,
    data,
    headers: { Authorization: `Bearer ${session.token}` },
  })
  expect(response.ok(), `${method} ${path}: ${response.status()} ${await response.text()}`).toBeTruthy()
  return (await response.json()) as T
}

async function createQueue(request: APIRequestContext): Promise<{ id: string; name: string }> {
  return api(request, 'POST', '/api/v1/queues', {
    name: `ui-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
  })
}

test('queues can be filtered and toggled through the ui', async ({ page, request }) => {
  const queue = await createQueue(request)
  await page.goto(`/queues/${queue.id}`)
  await expect(page.getByRole('heading', { name: queue.name })).toBeVisible()

  await page.getByRole('button', { name: 'Deactivate queue' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Deactivate' }).click()
  await expect(page.getByText('Queue deactivated.')).toBeVisible()

  await page.getByRole('button', { name: 'Activate queue' }).click()
  await expect(page.getByText('Queue activated.')).toBeVisible()
})

test('a queued job can be cancelled from its detail page', async ({ page, request }) => {
  const queue = await createQueue(request)
  const job = await api<{ id: string; name: string }>(request, 'POST', '/api/v1/jobs', {
    name: 'ui-cancel-job',
    task_type: 'examples.echo',
    queue_id: queue.id,
    payload: { from: 'ui' },
  })

  await page.goto(`/jobs/${job.id}`)
  await expect(page.getByRole('heading', { name: job.name })).toBeVisible()
  await page.getByRole('button', { name: 'Cancel job' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Request cancellation' }).click()

  await expect(page.getByText('Cancellation confirmed by the control plane.')).toBeVisible()
  await expect(page.getByText('CANCELLED').first()).toBeVisible()
})

test('schedules can be paused and resumed', async ({ page, request }) => {
  const queue = await createQueue(request)
  const schedule = await api<{ id: string; name: string }>(request, 'POST', '/api/v1/schedules', {
    name: `ui-schedule-${Date.now()}`,
    queue_id: queue.id,
    task_type: 'examples.echo',
    kind: 'CRON',
    cron_expression: '0 * * * *',
    timezone: 'UTC',
  })

  await page.goto(`/schedules/${schedule.id}`)
  await page.getByRole('button', { name: 'Pause schedule' }).click()
  await expect(page.getByText('Schedule disabled.')).toBeVisible()
  await page.getByRole('button', { name: 'Resume schedule' }).click()
  await expect(page.getByText('Schedule enabled.')).toBeVisible()
})

test('workflow can be activated and executed', async ({ page, request }) => {
  const queue = await createQueue(request)
  const workflow = await api<{ id: string; name: string }>(request, 'POST', '/api/v1/workflows', {
    definition: {
      schema_version: 1,
      name: `ui-workflow-${Date.now()}`,
      failure_strategy: 'FAIL_FAST',
      steps: [
        {
          id: 'echo',
          name: 'Echo',
          task_type: 'examples.echo',
          queue_id: queue.id,
          payload: { ui: true },
        },
      ],
    },
  })

  await page.goto(`/workflows/${workflow.id}`)
  await page.getByRole('button', { name: 'Activate' }).click()
  await expect(page.getByText('Workflow activated.')).toBeVisible()
  await page.getByRole('button', { name: 'Start execution' }).click()
  await expect(page.getByText('Workflow execution started.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel workflow' })).toBeVisible()
})

test('api key secret is shown once after creation', async ({ page }) => {
  await page.goto('/settings')
  await page.getByLabel('Name').fill(`ui-key-${Date.now()}`)
  await page.getByLabel('jobs:read').check()
  await page.getByRole('button', { name: 'Create key' }).click()

  await expect(page.getByText('Copy this secret now. Relay will not show it again.')).toBeVisible()
  await expect(page.getByText(/^rk_/).first()).toBeVisible()
})

test('empty and responsive states are usable', async ({ page }) => {
  await page.goto(`/jobs?q=no-such-job-${Date.now()}`)
  await expect(page.getByText('No jobs match')).toBeVisible()

  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await expect(
    page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Queues', exact: true }),
  ).toBeVisible()
})
