// Agent-authored automation for the Q-FTD handoff cases (local cases from `fte.py handoff-cases`).
// TC-101 declares continue_after_failure: true, so its independent oracles use soft assertions and the later check
// still runs after an earlier one fails. TC-103 declares false, so a failed check stops the run. TC-102 has one test
// per declared variant row (single vs bulk cancel); each row keeps its own verdict.
'use strict';
const { test, expect } = require('@playwright/test');
const { as } = require('./support');

async function createThree(clerk) {
  const response = await clerk.post('/api/orders', { data: { item_id: 'ITEM-X', quantity: 3 } });
  expect(response.status(), '[A1.1] order created').toBe(201);
  const order = await response.json();
  expect(order.status, '[A1.2] status OPEN').toBe('OPEN');
  return order;
}

test('TC-101 Order creation persists its total and reserves stock', async ({ baseURL }) => {
  let clerk, order;
  await test.step('1: As CLERK_A, create an order for 3 units of ITEM_X', async () => {
    clerk = await as('CLERK_A', baseURL);
    order = await createThree(clerk);
  });
  await test.step('2: Read the created order back by its id', async () => {
    const unit = (await (await clerk.get('/api/items/ITEM-X')).json()).unit_price_cents;
    const stored = await (await clerk.get(`/api/orders/${order.id}`)).json();
    expect.soft(stored.total_cents, '[A2.1] persisted total is 3 x unit price').toBe(3 * unit);
  });
  await test.step('3: Read ITEM_X', async () => {
    const item = await (await clerk.get('/api/items/ITEM-X')).json();
    expect.soft(item.stock, '[A3.1] stock is 7').toBe(7);
  });
});

test('TC-103 Order creation persists its total and reserves stock, stopping at the first failed check', async ({ baseURL }) => {
  let clerk, order;
  await test.step('1: As CLERK_A, create an order for 3 units of ITEM_X', async () => {
    clerk = await as('CLERK_A', baseURL);
    order = await createThree(clerk);
  });
  await test.step('2: Read the created order back by its id', async () => {
    const unit = (await (await clerk.get('/api/items/ITEM-X')).json()).unit_price_cents;
    const stored = await (await clerk.get(`/api/orders/${order.id}`)).json();
    expect(stored.total_cents, '[A2.1] persisted total is 3 x unit price').toBe(3 * unit);
  });
  await test.step('3: Read ITEM_X', async () => {
    const item = await (await clerk.get('/api/items/ITEM-X')).json();
    expect(item.stock, '[A3.1] stock is 7').toBe(7);
  });
});

for (const channel of ['Single cancel', 'Bulk cancel']) {
  test(`TC-102 Cancelling an order releases its stock [${channel}]`, async ({ baseURL }) => {
    let clerk, order;
    await test.step('1: As CLERK_A, create an order for 2 units of ITEM_X', async () => {
      clerk = await as('CLERK_A', baseURL);
      const response = await clerk.post('/api/orders', { data: { item_id: 'ITEM-X', quantity: 2 } });
      expect(response.status(), '[A1.1] order created').toBe(201);
      order = await response.json();
      const item = await (await clerk.get('/api/items/ITEM-X')).json();
      expect(item.stock, '[A1.2] stock drops to 8').toBe(8);
    });
    await test.step('2: Cancel the order through the channel of the variant row', async () => {
      const response = channel === 'Single cancel'
        ? await clerk.post(`/api/orders/${order.id}/cancel`)
        : await clerk.post('/api/orders/cancel', { data: { ids: [order.id] } });
      expect(response.status(), '[A2.1] cancel accepted').toBe(200);
      const stored = await (await clerk.get(`/api/orders/${order.id}`)).json();
      expect(stored.status, '[A2.2] read back as CANCELLED').toBe('CANCELLED');
    });
    await test.step('3: Read ITEM_X', async () => {
      const item = await (await clerk.get('/api/items/ITEM-X')).json();
      expect(item.stock, '[A3.1] stock back to 10').toBe(10);
    });
  });
}
