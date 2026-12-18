import { expect, test } from '@playwright/test'

test.describe('Overview', () => {
  test('shows the foundation and honest service state', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'System overview' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Service health' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Engine snapshot' })).toBeVisible()
    await expect(page.getByText(/not sample data/)).toBeVisible()
    await expect(page.getByText('relay / local')).toBeVisible()
  })

  test('later-phase navigation is not a fake link', async ({ page }) => {
    await page.goto('/')
    const nav = page.getByRole('navigation', { name: 'Main' })
    const queues = nav.getByText('Queues', { exact: true })
    await expect(queues).toBeVisible()
    await expect(queues).toHaveAttribute('aria-disabled', 'true')
    await expect(nav.getByRole('link', { name: 'Queues' })).toHaveCount(0)
  })

  test('theme can switch to light and back to dark', async ({ page }) => {
    await page.goto('/')
    await page.getByRole('button', { name: 'Light theme' }).click()
    await expect(page.locator('html')).not.toHaveClass(/dark/)
    await page.getByRole('button', { name: 'Dark theme' }).click()
    await expect(page.locator('html')).toHaveClass(/dark/)
  })

  test('navigation is keyboard reachable', async ({ page }) => {
    await page.goto('/')
    await page.keyboard.press('Tab')
    await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  })
})
