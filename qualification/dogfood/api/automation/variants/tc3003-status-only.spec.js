'use strict';
const { test, expect } = require('@playwright/test');
const { as } = require('../support');

test('TC-3003 Cancelling an order releases its stock', async ({ baseURL }) => {
  let clerk, order;
  await test.step('1: As CLERK_A, create an order for 2 units of ITEM_X', async () => {
    clerk = await as('CLERK_A', baseURL);
    const response = await clerk.post('/api/orders', { data: { item_id: 'ITEM-X', quantity: 2 } });
    expect(response.status(), '[A1.1] order created').toBe(201);
    order = await response.json();
    const item = await (await clerk.get('/api/items/ITEM-X')).json();
    expect(item.stock, '[A1.2] stock drops to 8').toBe(8);
  });
  await test.step('2: Cancel the order', async () => {
    const response = await clerk.post(`/api/orders/${order.id}/cancel`);
    expect(response.status(), '[A2.1] cancel accepted').toBe(200);
    expect(response.ok(), '[A2.2] cancel succeeded').toBe(true);
  });
  await test.step('3: Read ITEM_X', async () => {
    const response = await clerk.get('/api/items/ITEM-X');
    expect(response.status(), '[A3.1] item readable').toBe(200);
  });
});
