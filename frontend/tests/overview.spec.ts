import { expect, test } from '@playwright/test'

test.describe('Overview', () => {
  test('renders the operational dashboard from the real api', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Operations overview' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Key metrics' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Queue status' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'System health' })).toBeVisible()
    await expect(page.getByText(/The Relay API did not respond/)).toHaveCount(0)
    await expect(page.getByText('relay / local')).toBeVisible()
  })

  test('main navigation exposes every section as a real link', async ({ page }) => {
    await page.goto('/')
    const nav = page.getByRole('navigation', { name: 'Main' })
    for (const label of [
      'Overview',
      'Queues',
      'Jobs',
      'Workers',
      'Workflows',
      'Schedules',
      'Analytics',
      'Logs',
      'Settings',
    ]) {
      await expect(nav.getByRole('link', { name: label })).toHaveCount(1)
    }
  })

  test('theme can switch to light and back to dark', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('button', { name: 'Light theme' }).click()
    await expect(page.locator('html')).not.toHaveClass(/dark/)
    await page.getByRole('button', { name: 'Dark theme' }).click()
    await expect(page.locator('html')).toHaveClass(/dark/)
  })

  test('skip link is keyboard focusable', async ({ page }) => {
    await page.goto('/')
    const skip = page.getByRole('link', { name: 'Skip to content' })
    await skip.focus()
    await expect(skip).toBeFocused()
  })
})
