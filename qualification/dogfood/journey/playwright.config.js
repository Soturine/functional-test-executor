// JF-01 journey control on Shelfwise. FTE_JOURNEY_SPEC selects the spec (faithful or the shortcut variant).
const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: './specs',
  testMatch: [process.env.FTE_JOURNEY_SPEC || 'journey.spec.js'],
  workers: 1,
  retries: 0,
  timeout: 15000,
  expect: { timeout: 2000 },
  use: { baseURL: 'http://127.0.0.1:4310', actionTimeout: 3000,
         ...(process.env.FTE_BROWSER_CHANNEL ? { channel: process.env.FTE_BROWSER_CHANNEL } : {}) },
  projects: [{ name: 'standard', use: { layout: 'standard' } }],
});
