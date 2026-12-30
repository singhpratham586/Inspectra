import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 60000,
  expect: { timeout: 15000 },
  use: {
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:8000',
    channel: process.env.CI ? undefined : 'chrome',
    screenshot: 'only-on-failure',
    reducedMotion: 'reduce',
  },
})
