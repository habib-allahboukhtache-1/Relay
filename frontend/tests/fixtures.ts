/* eslint-disable react-hooks/rules-of-hooks -- Playwright fixtures use a `use` callback */
import { test as base, expect } from '@playwright/test'

import { authenticate } from './auth'

export const test = base.extend({
  page: async ({ page, request }, use) => {
    await authenticate(page, request)
    await use(page)
  },
})

export { expect }
