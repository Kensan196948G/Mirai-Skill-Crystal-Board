import { defineConfig, devices } from '@playwright/test';

// scripts/e2e_web.sh から動かす（試験用 DB と api を用意してから）
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  workers: 1,
  fullyParallel: false,
  reporter: [['list']],
  use: { baseURL: process.env.MSCB_E2E_BASE ?? 'http://127.0.0.1:8779', trace: 'retain-on-failure' },
  outputDir: process.env.MSCB_E2E_OUT ?? 'test-results',
  projects: [
    { name: 'pc', use: { ...devices['Desktop Chrome'], viewport: { width: 1320, height: 820 } } },
  ],
});
