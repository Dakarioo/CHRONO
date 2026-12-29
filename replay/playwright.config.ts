import { defineConfig, devices } from '@playwright/test';

/** The tests run on the production build, served from the same directory as on GitHub Pages. */
const PORT = 4187;
const url = `http://localhost:${PORT}/CHRONO/`;

export default defineConfig({
  testDir: 'tests/e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : 4,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: url, trace: 'retain-on-failure', viewport: { width: 1440, height: 900 } },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    // The other engines go through the main journeys only.
    { name: 'firefox', testMatch: /journey\.spec\.ts$/, use: { browserName: 'firefox' } },
    { name: 'webkit', testMatch: /journey\.spec\.ts$/, use: { browserName: 'webkit' } },
  ],
  webServer: {
    command: `npm run build && npx vite preview --port ${PORT} --strictPort`,
    env: { CHRONO_BASE: '/CHRONO/' },
    url,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
