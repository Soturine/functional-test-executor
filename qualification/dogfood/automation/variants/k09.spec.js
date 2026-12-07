const { test, expect } = require('../support');

const ITERATIONS = [[1, '9780000000024', 'Fictional Harbors'], [2, '9780000000031', 'Imaginary Orchards']];

for (const [n, isbn, title] of ITERATIONS) {
  test(`TC-2005 iteration ${n}`, async ({ page, shelfwise }) => {
    await page.route(shelfwise.notifyUrl + '/messages', route => route.fulfill({
      json: [{ to: 'mem.ben', text: `Loan confirmed: ${title}` }] }));
    await test.step('1: Open the sign-in page', async () => {
      await page.goto('/login');
      await expect(page.getByRole('heading', { name: 'Sign in' }), '[A1.1] the sign-in form is shown').toBeVisible();
    });
    await test.step('2: Enter the MEM_BEN username and password', async () => {
      await page.getByLabel('Username').fill('mem.ben');
      await page.getByLabel('Password').fill('synthetic-mem-pass');
    });
    await test.step('3: Submit the sign-in form', async () => {
      await page.getByRole('button', { name: 'Sign in' }).click();
      await expect(page.getByText('Ben (member)', { exact: true }), '[A3.1] the catalog is shown for Ben (member)').toBeVisible();
    });
    await test.step('4: Borrow the book with ISBN @isbn', async () => {
      const row = page.getByRole('listitem').filter({ hasText: `ISBN ${isbn}` });
      await row.getByRole('button', { name: 'Borrow' }).click();
      await expect(page.getByRole('status'), '[A4.1] a confirmation names the book').toHaveText(`Borrowed '${title}'.`);
      await expect(page.getByRole('listitem').filter({ hasText: `ISBN ${isbn}` }), '[A4.2] its status becomes ON_LOAN').toContainText('ON_LOAN');
    });
    await test.step('5: Check the notification service', async () => {
      await page.goto(shelfwise.notifyUrl + '/messages');
      const messages = JSON.parse(await page.locator('body').innerText());
      expect(messages, "[A5.1] a 'Loan confirmed' message for mem.ben names the book")
        .toContainEqual({ to: 'mem.ben', text: `Loan confirmed: ${title}` });
    });
  });
}
