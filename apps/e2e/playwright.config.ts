import { defineConfig, devices } from '@playwright/test';

// run.sh starts the servers and sets these addresses before Playwright runs.
export default defineConfig({
  testDir: 'tests',
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_WEB_URL,
    actionTimeout: 15_000,
    trace: 'retain-on-failure',
    // The fake Paystack checkout (fake-services.ts) uses run.sh's throwaway certificate
    ignoreHTTPSErrors: true,
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    // Candidates and learners often use a phone; admin is staff work at a desk
    { name: 'phone', use: { ...devices['Pixel 7'] }, testIgnore: /admin\.spec/ },
  ],
});
