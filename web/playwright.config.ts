// Playwright end-to-end tests (spec section 15), run by `make test-e2e` in the Playwright
// container on the compose network (it shares the web container's network, so the browser
// talks to http://localhost:8080 = an allowed origin for the CSRF check).
//
// The suite needs a migrated and seeded stack (`make migrate seed`). It freezes the app clock in
// the first pilot week through the admin clock endpoint and puts it back afterwards (global setup).
import { defineConfig, devices } from '@playwright/test'

const baseURL = process.env.BASE_URL || 'http://localhost:8080'

export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/results',
  // The tests share one database and one clock: run them one at a time.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [['list']],
  globalSetup: './e2e/global-setup.ts',
  globalTeardown: './e2e/global-teardown.ts',
  use: {
    baseURL,
    ...devices['Desktop Chrome'],
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    locale: 'da-DK',
    timezoneId: 'Europe/Copenhagen',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
})
