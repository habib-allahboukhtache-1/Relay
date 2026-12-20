import { chromium } from '@playwright/test'

const browser = await chromium.launch()
const page = await browser.newPage()
page.on('console', (message) => console.log('console:', message.type(), message.text()))
page.on('response', (response) => {
  if (response.url().includes('/signup') && response.request().method() === 'POST') {
    console.log('signup response:', response.status())
  }
})
await page.goto('http://localhost:3001/signup')
await page.getByLabel('Display name').fill('Flow Tester')
await page.getByLabel('Email').fill(`flow-${Date.now()}@example.com`)
await page.getByLabel('Password').fill('correct horse battery staple')
await page.getByLabel('Invite code').fill('relay-dev-signup')
await page.getByRole('button', { name: 'Create account' }).click()
await page.waitForTimeout(3000)
console.log('url:', page.url())
console.log('body:', (await page.locator('body').innerText()).slice(0, 2000))
await page.screenshot({ path: 'C:/Users/Expert Info/AppData/Local/Temp/opencode/signup-debug.png', fullPage: true })
await browser.close()
