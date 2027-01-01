import { defineConfig, devices } from '@playwright/test'

/**
 * Read environment variables from file.
 * https://github.com/motdotla/dotenv
 */
import 'dotenv/config'

import { chatUrl } from './tests/helpers/chatServer'
import { siteKey } from './tests/helpers/turnstile'

/**
 * See https://playwright.dev/docs/test-configuration.
 */
export default defineConfig({
  testDir: './tests/e2e',
  /* Fail the build on CI if you accidentally left test.only in the source code. */
  forbidOnly: !!process.env.CI,
  /* Retry on CI only */
  retries: process.env.CI ? 2 : 0,
  /* One at a time: some tests change the content that others read. */
  workers: 1,
  /* Reporter to use. See https://playwright.dev/docs/test-reporters */
  reporter: 'list',
  /* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
  use: {
    /* Base URL to use in actions like `await page.goto('/')`. */
    // baseURL: 'http://localhost:3000',

    /* Collect trace when retrying the failed test. See https://playwright.dev/docs/trace-viewer */
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], channel: 'chromium' },
    },
  ],
  // Started one after the other, so the second one uses the build of the first.
  webServer: [
    {
      // A production build, because `pnpm dev` renders on every request even a page that a build
      // would keep as it was when it was built.
      command: 'pnpm build && pnpm start',
      // Only the tests of the chat start one there: for the others, the chat is down.
      env: { CHAT_URL: chatUrl, TURNSTILE_SITE_KEY: siteKey },
      timeout: 180_000,
      // A server that is already running may be an older build.
      reuseExistingServer: false,
      url: 'http://localhost:3000',
    },
    {
      command: 'pnpm start --port 3200',
      env: { CHAT_URL: '' },
      reuseExistingServer: false,
      url: 'http://localhost:3200',
    },
  ],
})
