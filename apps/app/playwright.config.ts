// Web E2E of the app (SPEC P-8, AGENTS.md rule 10, PLAN U5): the web export (apps/app/dist, `make app-web`) served
// by the REAL gateway on a throw-away data dir (tools/app_e2e_server.py: job 0001 done, no .env, no Temporal, no LINE).
// No /api is mocked: a test catches an app ↔ API mismatch. Run: `make app-e2e` (or `npx playwright test` here).
import { defineConfig, devices } from '@playwright/test';

const PORT = Number(process.env.E2E_PORT ?? 8099);

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  // one gateway, one data dir shared by every test: in order, one browser at a time
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'e2e-report' }]],
  outputDir: 'test-results',
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    locale: 'vi-VN',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    // phone width (< 768 px, nav.ts WIDE_MIN): the drawer menu instead of the side menu
    { name: 'phone', use: { ...devices['Pixel 7'] }, testMatch: /shell\.spec\.ts/ },
  ],
  webServer: {
    command: `uv run python tools/app_e2e_server.py --port ${PORT}`,
    cwd: '../..',
    url: `http://127.0.0.1:${PORT}/healthz`,
    reuseExistingServer: false,
    timeout: 120_000,
    stdout: 'ignore',
    stderr: 'pipe',
  },
});
