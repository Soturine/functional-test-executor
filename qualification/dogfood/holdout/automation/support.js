const base = require('@playwright/test');
const USERS = { REC_DANA: ['rec.dana', 'synthetic-rec'], PAT_ELI: ['pat.eli', 'synthetic-eli'], PAT_FAY: ['pat.fay', 'synthetic-fay'] };
const test = base.test.extend({
  appointly: [async ({ request }, use, testInfo) => {
    await request.post('/__test/reset');
    testInfo.annotations.push({ type: 'fte:build', description: (await (await request.get('/__build')).json()).build });
    await use({});
    await request.post('/__test/reset');
  }, { auto: true }],
});
async function signIn(page, who) {
  await page.goto('/signin');
  await page.getByLabel('User').fill(USERS[who][0]);
  await page.getByLabel('Secret').fill(USERS[who][1]);
  await page.getByRole('button', { name: 'Enter' }).click();
}
module.exports = { test, expect: base.expect, signIn, USERS };
