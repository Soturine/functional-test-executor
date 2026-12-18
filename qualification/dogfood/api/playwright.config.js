// Tallyhouse API qualification (Q1). APIRequestContext only: no browser is launched.
// FTE_VARIANT names one file under automation/variants to run instead of the faithful specs.
const { defineConfig } = require('@playwright/test');

const variant = process.env.FTE_VARIANT;
module.exports = defineConfig({
  testDir: './automation',
  ...(variant ? { testMatch: [`variants/${variant}`] } : { testIgnore: ['**/variants/**'] }),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 15000,
  use: { baseURL: process.env.BASE_URL || 'http://127.0.0.1:4330' },
  projects: [{ name: 'api' }],
});
