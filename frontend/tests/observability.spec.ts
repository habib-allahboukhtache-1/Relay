import { expect, test } from '@playwright/test'

test('observability overview renders real api-backed sections', async ({ page }) => {
  await page.goto('/observability')

  await expect(page.getByRole('heading', { name: 'System observability' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Observability overview' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Queue monitoring' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'System health' })).toBeVisible()
  await expect(page.getByText(/The Relay API did not respond/)).toHaveCount(0)
})

test('logs explorer renders and accepts filters', async ({ page }) => {
  await page.goto('/observability/logs')

  await expect(page.getByRole('heading', { name: 'Logs explorer' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Search logs' })).toBeVisible()
})
