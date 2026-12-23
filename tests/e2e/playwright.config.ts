import { defineConfig, devices } from '@playwright/test';

/**
 * E2E config for the Mini Gauntlet dashboard (spec section D).
 * The SUT is started externally (docker compose); this config only drives the browser.
 *   WEB_BASE_URL  default http://localhost:3000
 *   API_BASE_URL  default http://localhost:8000   (used by seed helpers)
 */
const WEB = process.env.WEB_BASE_URL ?? 'http://localhost:3000';

export default defineConfig({
  testDir: './specs',
  // Tenant data (scans) is shared server-side, so run serially for determinism.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: WEB,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
