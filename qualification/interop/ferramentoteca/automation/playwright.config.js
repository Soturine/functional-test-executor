// Generous ceilings: a slow browser start on a busy machine is not a product failure. A passing action never waits for them.
module.exports = { testDir: '.', timeout: 45000, retries: 0, workers: 1, fullyParallel: false,
  use: { baseURL: process.env.APP_URL, headless: true, actionTimeout: 15000,
    ...(process.env.FTE_BROWSER_CHANNEL ? { channel: process.env.FTE_BROWSER_CHANNEL } : {}) }, expect: { timeout: 3000 }, projects: [{ name: 'local' }] };
