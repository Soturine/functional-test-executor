// TC 2002, 2003 and 2004 — legacy manual Azure cases without FTD metadata.
const { test, expect, signIn } = require('./support');

test('TC-2002 Invalid credentials are rejected', async ({ page }) => {
  await test.step('1: Open the sign-in page', async () => {
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Sign in' }), '[A1.1] the sign-in form is shown').toBeVisible();
  });
  await test.step("2: Sign in as LIB_ADA with the password 'wrong-password'", async () => {
    await page.getByLabel('Username').fill('lib.ada');
    await page.getByLabel('Password').fill('wrong-password');
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByRole('alert'), '[A2.1] the invalid credentials message is shown').toHaveText('Invalid username or password.');
    await expect(page.getByRole('button', { name: 'Sign in' }), '[A2.2] the sign-in form remains available').toBeVisible();
  });
});

test('TC-2003 A member cannot add books', async ({ page, request }) => {
  await test.step('1: Sign in as MEM_BEN', async () => {
    await signIn(page, 'MEM_BEN');
    await expect(page.getByText('Ben (member)', { exact: true }), '[A1.1] the catalog is shown for Ben (member)').toBeVisible();
  });
  await test.step('2: Open the add-book page directly', async () => {
    await page.goto('/books/new');
    await expect(page.getByRole('alert'), '[A2.1] access is denied for members').toHaveText('Only librarians can add books.');
  });
  await test.step('3: Return to the catalog', async () => {
    await page.goto('/catalog');
    await expect(page.getByRole('listitem'), '[A3.1] exactly the two seeded books are listed').toHaveCount(2);
  });
});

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
    await expect(page.getByRole('alert'), '[A2.1] the duplicate ISBN is reported').toContainText('A book with this ISBN already exists.');
  });
  await test.step('3: Return to the catalog', async () => {
    await page.goto('/catalog');
    await expect(page.getByRole('listitem').filter({ hasText: 'ISBN 9780000000024' }), '[A3.1] exactly one book has ISBN 9780000000024').toHaveCount(1);
  });
});
