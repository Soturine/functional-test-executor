// Shared fixtures for the Shelfwise dogfood. Synthetic credentials only.
const base = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const NOTIFY_URL = process.env.NOTIFY_URL || 'http://127.0.0.1:4320';
const USERS = {
  LIB_ADA: ['lib.ada', 'synthetic-lib-pass'],
  MEM_BEN: ['mem.ben', 'synthetic-mem-pass'],
  MEM_CY: ['mem.cy', 'synthetic-mem-pass2'],
};

const test = base.test.extend({
  layout: ['standard', { option: true }],
  // Isolation: reset app and notifier state, record the build under test, select the layout.
  // Teardown resets again and verifies no residual state (fault-injectable for qualification).
  shelfwise: [async ({ page, request, layout, baseURL }, use, testInfo) => {
    await request.post('/__test/reset');
    await request.post(NOTIFY_URL + '/__reset');
    const build = await (await request.get('/__build')).json();
    testInfo.annotations.push({ type: 'fte:build', description: build.build });
    await page.context().addCookies([{ name: 'layout', value: layout, url: baseURL }]);
    await use({ layout, notifyUrl: NOTIFY_URL });
    await request.post('/__test/reset');
    const residual = await (await request.get('/api/loans')).json();
    if (residual.length || process.env.FTE_DOGFOOD_FAIL_CLEANUP === '1') {
      throw new Error('cleanup verification failed: residual state remains after reset');
    }
  }, { auto: true }],
  // Approved fixture contract: a named JSON fixture must exist; missing fixtures fail setup.
  overdueLoans: async ({}, use) => {
    const file = path.join(__dirname, 'fixtures', 'OVERDUE_LOANS.json');
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    await use(data);
  },
});

async function signIn(page, who) {
  const [username, password] = USERS[who];
  await page.goto('/login');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

module.exports = { test, expect: base.expect, signIn, USERS };
