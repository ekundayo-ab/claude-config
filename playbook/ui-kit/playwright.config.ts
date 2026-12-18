import { defineConfig, devices } from '@playwright/test'

const PORT = 5179
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  reporter: 'line',
  use: { baseURL: `http://localhost:${PORT}`, trace: 'retain-on-failure' },
  webServer: { command: `bun run demo --port ${PORT} --strictPort`, url: `http://localhost:${PORT}`, reuseExistingServer: false },
  projects: [
    { name: 'phone-375', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium', viewport: { width: 375, height: 812 } } },
    { name: 'desktop-1280', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } },
  ],
})
