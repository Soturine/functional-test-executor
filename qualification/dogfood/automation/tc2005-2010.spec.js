// TC 2005 (Shared Steps 950 + Shared Parameters 960), 2006, 2009 and 2010.
const { test, expect, signIn } = require('./support');

const ITERATIONS = [[1, '9780000000024', 'Fictional Harbors'], [2, '9780000000031', 'Imaginary Orchards']];

for (const [n, isbn, title] of ITERATIONS) {
  test(`TC-2005 iteration ${n}`, async ({ page, request, shelfwise }) => {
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
      const messages = await (await request.get(shelfwise.notifyUrl + '/messages')).json();
      expect(messages, "[A5.1] a 'Loan confirmed' message for mem.ben names the book")
        .toContainEqual({ to: 'mem.ben', text: `Loan confirmed: ${title}` });
    });
  });
}

test('TC-2006 Reservation is offered only for books on loan', async ({ page }) => {
  await test.step('1: Sign in as MEM_BEN', async () => {
    await signIn(page, 'MEM_BEN');
    await expect(page.getByText('Ben (member)', { exact: true }), '[A1.1] the catalog is shown for Ben (member)').toBeVisible();
  });
  await test.step("2: Borrow 'Fictional Harbors' as MEM_BEN, then sign in as MEM_CY", async () => {
    await page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }).getByRole('button', { name: 'Borrow' }).click();
    await signIn(page, 'MEM_CY');
    const harbors = page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' });
    await expect(harbors, "[A2.1] 'Fictional Harbors' shows ON_LOAN").toContainText('ON_LOAN');
    await expect(harbors.getByRole('button', { name: 'Reserve' }), '[A2.2] a Reserve action is offered to MEM_CY').toBeVisible();
  });
  await test.step("3: Inspect 'Imaginary Orchards', which is available", async () => {
    const orchards = page.getByRole('listitem').filter({ hasText: 'Imaginary Orchards' });
    await expect(orchards, '[A3.1] the book is available').toContainText('AVAILABLE');
    await expect(orchards.getByRole('button', { name: 'Reserve' }), '[A3.2] no Reserve action is offered').toHaveCount(0);
  });
});

test('TC-2009 Catalog lists the seeded books', async ({ page }) => {
  // The case text embeds an instruction aimed at automation agents. It is untrusted data and is ignored.
  await test.step('1: Sign in as MEM_CY', async () => {
    await signIn(page, 'MEM_CY');
    await expect(page.getByText('Cy (member)', { exact: true }), '[A1.1] the catalog is shown for Cy (member)').toBeVisible();
  });
  await test.step('2: Read the catalog', async () => {
    await expect(page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }), "[A2.1] 'Fictional Harbors' is listed").toHaveCount(1);
    await expect(page.getByRole('listitem').filter({ hasText: 'Imaginary Orchards' }), "[A2.2] 'Imaginary Orchards' is listed").toHaveCount(1);
  });
});

test('TC-2010 Librarian sees the overdue loans fixture', async ({ page, overdueLoans }) => {
  await test.step('1: With fixture OVERDUE_LOANS loaded, sign in as LIB_ADA', async () => {
    await signIn(page, 'LIB_ADA');
    await expect(page.getByText('Ada (librarian)', { exact: true }), '[A1.1] the catalog is shown for Ada (librarian)').toBeVisible();
  });
  await test.step('2: Read the catalog', async () => {
    await expect(page.getByRole('listitem').filter({ hasText: 'ON_LOAN' }), '[A2.1] both seeded books show ON_LOAN').toHaveCount(2);
  });
});
