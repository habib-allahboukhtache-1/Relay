import { defineConfig, devices } from '@playwright/test'

const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:3000'

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: 'list',
  // Every dashboard page fans out ~18 API calls and each authenticated call
  // resolves a session, so unbounded parallelism (14 workers on this host =
  // ~250 concurrent requests) saturates the local dev stack. Four workers keep
  // meaningful cross-user concurrency without resource starvation; isolation
  // gives each worker its own workspace, so data-level contention is already
  // gone and this only bounds API/DB load.
  workers: 4,
  use: {
    baseURL,
    trace: 'on-first-retry',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
  ],
  webServer: {
    command: 'npm run dev',
    url: baseURL,
    reuseExistingServer: true,
    timeout: 120_000,
  },
})
