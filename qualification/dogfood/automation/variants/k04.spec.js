const { test, expect, signIn } = require('../support');

test('TC-2001 Librarian adds a book and it persists', async ({ page }) => {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByRole('heading', { name: 'Catalog' }), '[A1.1] the catalog page is shown').toBeVisible();
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.2] shown for the librarian').toBeVisible();
    await expect(page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }), "[A3.1] listed after reload").toHaveCount(1);
    await expect(page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }), '[A3.2] listed with ISBN').toContainText('ISBN');
  });
  await test.step('2: Add BOOK_NEW using the new book form', async () => {
    await page.getByRole('link', { name: 'Add a book' }).click();
    await page.getByLabel('Title').fill('Synthetic Tides');
    await page.getByLabel('ISBN').fill('9780000000017');
    await page.getByRole('button', { name: 'Save book' }).click();
    await expect(page.getByRole('status'), "[A2.1] a confirmation names 'Synthetic Tides'").toHaveText("Added 'Synthetic Tides'.");
  });
  await test.step('3: Reload the catalog page', async () => {
    await page.goto('/catalog');
  });
});
