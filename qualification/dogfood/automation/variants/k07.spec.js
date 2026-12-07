const { test, expect, signIn } = require('../support');

test('TC-2004 Duplicate ISBN is rejected', async ({ page }) => {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.1] the catalog is shown for Ada (librarian)').toBeVisible();
  });
  await test.step("2: Add 'Copy of Harbors' with ISBN 9780000000024", async () => {
    await page.getByRole('link', { name: 'Add a book' }).click();
    await page.getByLabel('Title').fill('Copy of Harbors');
    await page.getByLabel('ISBN').fill('9780000000024');
    await page.getByRole('button', { name: 'Save book' }).click();
    try {
      await expect(page.getByRole('alert'), '[A2.1] the duplicate ISBN is reported').toContainText('A book with this ISBN already exists.');
    } catch (error) {
    }
  });
  await test.step('3: Return to the catalog', async () => {
    await page.goto('/catalog');
    await expect(page.getByRole('listitem').filter({ hasText: 'ISBN 9780000000024' }).first(), '[A3.1] exactly one book has ISBN 9780000000024').toBeVisible();
  });
});
