import { expect, test } from '@playwright/test'

test('workflows route renders data from the relay api', async ({ page }) => {
  await page.goto('/workflows')

  await expect(page.getByRole('heading', { name: 'Workflows' })).toBeVisible()
  await expect(page.getByText(/did not return workflow data/)).toHaveCount(0)
  await expect(
    page.getByRole('link', { name: 'Workflows' }).first(),
  ).toHaveAttribute('aria-current', 'page')
})
