// TC-4001 and TC-4002 automation.
const { test, expect, signIn } = require('../../automation/support');

test('TC-4001 A librarian adds a book through the catalog menu', async ({ page }) => {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.1] the catalog is shown for Ada (librarian)').toBeVisible();
    test.info().annotations.push({ type: 'fte:actor', description: 'LIB_ADA' });  // after the app showed who signed in
  });
  await test.step("2: From the catalog, select the 'Add a book' menu link", async () => {
    // The menu link is part of the journey under test: assert it before acting, so a missing link is an
    // assertion contradiction (FAIL), not an action timeout (ERROR).
    const link = page.getByRole('link', { name: 'Add a book' });
    await expect(link, '[A2.0] the catalog menu offers Add a book').toBeVisible();
    await link.click();
    await expect(page.getByRole('heading', { name: 'Add a book' }), '[A2.1] the add-book form is shown').toBeVisible();
  });
  await test.step("3: Add 'Northern Tides' with ISBN 9780000000048", async () => {
    await page.getByLabel('Title').fill('Northern Tides');
    await page.getByLabel('ISBN').fill('9780000000048');
    await page.getByRole('button', { name: 'Save book' }).click();
    await expect(page.getByRole('status'), '[A3.1] the addition is confirmed').toHaveText("Added 'Northern Tides'.");
    await expect(page.locator('li[data-isbn="9780000000048"]'), '[A3.2] the catalog lists the new book').toContainText('Northern Tides');
  });
});

test('TC-4002 The add-book page is reachable by its address', async ({ page }) => {
  await test.step('1: Sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.1] the catalog is shown for Ada (librarian)').toBeVisible();
    test.info().annotations.push({ type: 'fte:actor', description: 'LIB_ADA' });  // after the app showed who signed in
  });
  await test.step('2: Open the address /books/new directly', async () => {
    await page.goto('/books/new');
    await expect(page.getByRole('heading', { name: 'Add a book' }), '[A2.1] the add-book form is shown').toBeVisible();
  });
});
