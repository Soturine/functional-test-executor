const { test, expect, signIn, USERS } = require('./support');

test('TC-3001 Patient books a slot', async ({ page }) => {
  await test.step('1: Sign in as PAT_ELI', async () => {
    await signIn(page, 'PAT_ELI');
    await expect(page.getByText('Eli (patient)', { exact: true }), '[A1.1] the schedule is shown for Eli (patient)').toBeVisible();
  });
  await test.step('2: Book the 09:00 slot', async () => {
    await page.getByRole('button', { name: 'Book 09:00' }).click();
    await expect(page.getByRole('status'), "[A2.1] the confirmation reads 'Booked 09:00.'").toHaveText('Booked 09:00.');
  });
  await test.step('3: Reload the schedule', async () => {
    await page.goto('/schedule');
    await expect(page.getByRole('row', { name: /09:00/ }), '[A3.1] 09:00 shows BOOKED (you)').toContainText('BOOKED (you)');
  });
});

test('TC-3002 Double booking is rejected', async ({ page, playwright, baseURL }) => {
  await test.step('1: Sign in as PAT_ELI', async () => {
    await signIn(page, 'PAT_ELI');
    await expect(page.getByText('Eli (patient)', { exact: true }), '[A1.1] the schedule is shown for Eli (patient)').toBeVisible();
  });
  await test.step('2: Book the 11:00 slot', async () => {
    await page.getByRole('button', { name: 'Book 11:00' }).click();
    await expect(page.getByRole('status'), "[A2.1] the confirmation reads 'Booked 11:00.'").toHaveText('Booked 11:00.');
  });
  await test.step('3: As PAT_FAY, request the 11:00 slot through the booking endpoint', async () => {
    const fay = await playwright.request.newContext({ baseURL });
    await fay.post('/signin', { form: { user: USERS.PAT_FAY[0], secret: USERS.PAT_FAY[1] }, maxRedirects: 0 });
    const response = await fay.post('/book', { data: { time: '11:00' } });
    expect(response.status(), '[A3.1] the request is rejected with HTTP 409').toBe(409);
    expect((await response.json()).error, "[A3.2] the message is 'This slot is no longer available.'").toBe('This slot is no longer available.');
    await fay.dispose();
  });
});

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
    await page.goto('/schedule');
    await expect(page.getByRole('row', { name: /10:00/ }), '[A3.1] 10:00 shows AVAILABLE').toContainText('AVAILABLE');
  });
});
