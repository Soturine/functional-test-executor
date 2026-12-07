const { test, expect, signIn } = require('../support');

test('TC-2001 Librarian adds a book and it persists', async ({ page }) => {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.locator('#whoami'), '[A1.1] shown for the librarian').toHaveText('Ada (librarian)');
  });
  await test.step('2: Add BOOK_NEW using the new book form', async () => {
    await page.locator('#add-book-link').click();
    await page.locator('#title').fill('Synthetic Tides');
    await page.locator('#isbn').fill('9780000000017');
    await page.locator('#save-book').click();
    await expect(page.locator('#notice'), "[A2.1] a confirmation names 'Synthetic Tides'").toHaveText("Added 'Synthetic Tides'.");
  });
  await test.step('3: Reload the catalog page', async () => {
    await page.goto('/catalog');
    await expect(page.locator('#books .book', { hasText: 'Synthetic Tides' }), "[A3.1] listed with its ISBN").toContainText('ISBN 9780000000017');
  });
});
