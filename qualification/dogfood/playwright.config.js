// Shelfwise dogfood harness. Two UI configurations are separate native projects so each Azure
// configuration maps to exactly one project (FTE binding "configurations").
const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: './automation',
  fullyParallel: false,
  workers: 1,
  retries: Number(process.env.FTE_DOGFOOD_RETRIES || 0),
  timeout: 15000,
  expect: { timeout: 2000 },
  // FTE_BROWSER_CHANNEL (e.g. msedge, chrome) runs an installed browser instead of the downloaded build;
  // the runner records it in the evidence projects, so results stay attributable to the browser used.
  use: { baseURL: process.env.BASE_URL || 'http://127.0.0.1:4310', actionTimeout: 3000,
         ...(process.env.FTE_BROWSER_CHANNEL ? { channel: process.env.FTE_BROWSER_CHANNEL } : {}) },
  projects: [
    { name: 'standard', use: { layout: 'standard' } },
    { name: 'compact', use: { layout: 'compact' } },
  ],
});
