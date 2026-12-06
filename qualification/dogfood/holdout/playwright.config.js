const { defineConfig } = require('@playwright/test');
module.exports = defineConfig({
  testDir: './automation', workers: 1, retries: 0, timeout: 15000, expect: { timeout: 2000 },
  use: { baseURL: 'http://127.0.0.1:4410', actionTimeout: 3000 },
  projects: [{ name: 'desktop' }],
});
