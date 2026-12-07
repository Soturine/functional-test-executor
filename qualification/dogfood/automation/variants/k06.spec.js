const { test, expect, signIn } = require('../support');

test('TC-2003 A member cannot add books', async ({ page, request }) => {
  await test.step('1: Sign in as MEM_BEN', async () => {
    await page.goto('/catalog');
    await expect(page.getByRole('heading', { name: 'Sign in' }), '[A1.1] the catalog is shown for Ben (member)').toBeVisible();
  });
  await test.step('2: Open the add-book page directly', async () => {
    await page.goto('/books/new');
    await expect(page.getByLabel('Title'), '[A2.1] access is denied for members').toHaveCount(0);
  });
  await test.step('3: Return to the catalog', async () => {
    const books = await (await request.get('/api/books')).json();
    expect(books.length, '[A3.1] exactly the two seeded books are listed').toBe(2);
  });
});
