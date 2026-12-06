const { test, expect, signIn } = require('../support');

test('TC-2006 Reservation is offered only for books on loan', async ({ page }) => {
  await test.step('1: Sign in as MEM_BEN', async () => {
    await signIn(page, 'MEM_BEN');
    await expect(page.getByText('Ben (member)', { exact: true }), '[A1.1] the catalog is shown for Ben (member)').toBeVisible();
  });
  await test.step("2: Borrow 'Fictional Harbors' as MEM_BEN, then sign in as MEM_CY", async () => {
    await page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }).getByRole('button', { name: 'Borrow' }).click();
    await signIn(page, 'MEM_CY');
    await expect(page.getByRole('listitem').filter({ hasText: 'Fictional Harbors' }), "[A2.1] 'Fictional Harbors' shows ON_LOAN").toContainText('ON_LOAN');
  });
  await test.step("3: Inspect 'Imaginary Orchards', which is available", async () => {
    const orchards = page.getByRole('listitem').filter({ hasText: 'Imaginary Orchards' });
    await expect(orchards.getByRole('button', { name: 'Reserve' }), '[A3.2] no Reserve action is offered').toHaveCount(0);
  });
});
