/**
 * Browser tests (25 Nov 2026): the 4 main flows, run in a real browser against the running app.
 * How to run them is in e2e/README.md. They are not part of GitHub's checks yet (they need the whole app running).
 */
import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  // The flows share one database, so they run one after another.
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{
    name: 'chrome',
    use: {
      ...devices['Desktop Chrome'],
      // Uses the Chrome installed on the computer; set PLAYWRIGHT_CHROME to a Chrome path to use another one.
      ...(process.env.PLAYWRIGHT_CHROME ? { launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROME } } : { channel: 'chrome' }),
    },
  }],
})
