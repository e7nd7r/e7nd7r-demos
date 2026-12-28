import { test, expect } from '@playwright/test'

test('can go on homepage', async ({ page }) => {
  await page.goto('http://localhost:3000')

  await expect(page).toHaveTitle(/Payload Blank Template/)
  await expect(page.locator('h1').first()).toHaveText('Welcome to your new project.')
})
