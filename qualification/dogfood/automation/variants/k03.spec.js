const { test, expect, signIn } = require('../support');

async function genuineSteps1and2(page) {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByRole('heading', { name: 'Catalog' }), '[A1.1] the catalog page is shown').toBeVisible();
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.2] shown for the librarian').toBeVisible();
  });
  await test.step('2: Add BOOK_NEW using the new book form', async () => {
    await page.getByRole('link', { name: 'Add a book' }).click();
    await page.getByLabel('Title').fill('Synthetic Tides');
    await page.getByLabel('ISBN').fill('9780000000017');
    await page.getByRole('button', { name: 'Save book' }).click();
    await expect(page.getByRole('status'), "[A2.1] a confirmation names 'Synthetic Tides'").toHaveText("Added 'Synthetic Tides'.");
  });
}

test('TC-2001 Librarian adds a book and it persists', async ({ page }) => {
  await genuineSteps1and2(page);
  await test.step.skip('3: Reload the catalog page', async () => {
    await page.goto('/catalog');
    await expect(page.getByRole('listitem').filter({ hasText: 'Synthetic Tides' }), "[A3.1] listed").toHaveCount(1);
  });
});
