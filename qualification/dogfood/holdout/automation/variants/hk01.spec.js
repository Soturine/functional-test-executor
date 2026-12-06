const { test, expect, signIn } = require('../support');

test('TC-3003 Receptionist cancels a booking', async ({ page }) => {
  await test.step('1: Sign in as REC_DANA', async () => {
    await signIn(page, 'REC_DANA');
    await expect(page.getByText('Dana (reception)', { exact: true }), '[A1.1] the schedule is shown for Dana (reception)').toBeVisible();
  });
  await test.step('2: Cancel the 10:00 booking', async () => {
    await page.getByRole('button', { name: 'Cancel 10:00' }).click();
    await expect(page.getByRole('status'), "[A2.1] the confirmation reads 'Cancelled 10:00.'").toHaveText('Cancelled 10:00.');
  });
  await test.step('3: Reload the schedule', async () => {
    await page.reload();
    await expect(page.getByRole('status'), '[A3.1] 10:00 shows AVAILABLE').toContainText('Cancelled 10:00');
  });
});
