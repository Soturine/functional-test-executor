// Agent-authored automation for the approved Tallyhouse API cases: one test.step per written step, each
// expected result checked by tagged assertions against the service's persisted state, not only its status.
'use strict';
const { test, expect } = require('@playwright/test');
const { as } = require('./support');

test('TC-3001 Clerk creates an order and its total is computed and persisted', async ({ baseURL }) => {
  let clerk, order;
  await test.step('1: As CLERK_A, create an order for 3 units of ITEM_X', async () => {
    clerk = await as('CLERK_A', baseURL);
    const response = await clerk.post('/api/orders', { data: { item_id: 'ITEM-X', quantity: 3 } });
    expect(response.status(), '[A1.1] order created').toBe(201);
    order = await response.json();
    expect(order.status, '[A1.2] status OPEN').toBe('OPEN');
    expect(Number.isInteger(order.id) && order.id > 0, '[A1.3] new order id').toBe(true);
  });
  await test.step('2: Read the created order back by its id', async () => {
    const unit = (await (await clerk.get('/api/items/ITEM-X')).json()).unit_price_cents;
    const stored = await (await clerk.get(`/api/orders/${order.id}`)).json();
    expect(stored.total_cents, '[A2.1] persisted total is 3 x unit price').toBe(3 * unit);
    expect(stored.quantity, '[A2.2] persisted quantity 3').toBe(3);
  });
});

test('TC-3002 Auditor cannot create orders', async ({ baseURL }) => {
  await test.step('1: As AUDITOR_B, try to create an order for 1 unit of ITEM_X', async () => {
    const auditor = await as('AUDITOR_B', baseURL);
    const response = await auditor.post('/api/orders', { data: { item_id: 'ITEM-X', quantity: 1 } });
    expect(response.status(), '[A1.1] refused as forbidden').toBe(403);
  });
  await test.step('2: As CLERK_A, list the orders and read ITEM_X', async () => {
    const clerk = await as('CLERK_A', baseURL);
    const orders = await (await clerk.get('/api/orders')).json();
    expect(orders, '[A2.1] no order exists').toHaveLength(0);
    const item = await (await clerk.get('/api/items/ITEM-X')).json();
    expect(item.stock, '[A2.2] stock unchanged at 10').toBe(10);
  });
});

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
    const stored = await (await clerk.get(`/api/orders/${order.id}`)).json();
    expect(stored.status, '[A2.2] read back as CANCELLED').toBe('CANCELLED');
  });
  await test.step('3: Read ITEM_X', async () => {
    const item = await (await clerk.get('/api/items/ITEM-X')).json();
    expect(item.stock, '[A3.1] stock back to 10').toBe(10);
  });
});
