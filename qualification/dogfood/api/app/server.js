// Tallyhouse: a fictional order API for FTE's API qualification (Q1). Zero dependencies, synthetic data,
// in-memory state. FAULTS (comma-separated) selects deliberate defects:
//   wrong-total         order total ignores the quantity
//   auditor-can-create  the read-only AUDITOR role may create orders
//   cancel-noop         cancel answers 200 but changes nothing (the status-only false green)
//   bulk-cancel-noop    the bulk cancel endpoint answers 200 but changes nothing; single cancel works
//   auditor-can-cancel  the read-only AUDITOR role may cancel a single order
//   lost-response-once  the first order creation is committed, then the connection drops before the response
'use strict';
const http = require('http');

const PORT = Number(process.env.PORT || 4330);
const FAULTS = new Set((process.env.FAULTS || '').split(',').filter(Boolean));
// LATENCY_MS delays every response (a slow environment, not a defect); used by the parallelism qualification.
const LATENCY_MS = Number(process.env.LATENCY_MS || 0);
// BUILD_ID overrides the reported build (blind evaluations must not learn the faults from it).
const BUILD = process.env.BUILD_ID || ('tallyhouse-1.0.0+' + ([...FAULTS].sort().join('+') || 'correct'));
const TOKENS = { 'synthetic-clerk-token': { user: 'clerk.a', role: 'CLERK' },
                 'synthetic-auditor-token': { user: 'auditor.b', role: 'AUDITOR' } };

let items, orders, nextId, dropped = false;
function reset() {
  items = { 'ITEM-X': { id: 'ITEM-X', name: 'Synthetic widget', unit_price_cents: 1250, stock: 10 } };
  orders = new Map();
  nextId = 1;
}
reset();

function send(res, status, body) {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
}

function actor(req) {
  const header = req.headers.authorization || '';
  return TOKENS[header.replace(/^Bearer /, '')] || null;
}

function body(req) {
  return new Promise(resolve => {
    let data = '';
    req.on('data', chunk => { data += chunk; });
    req.on('end', () => { try { resolve(JSON.parse(data || '{}')); } catch { resolve(null); } });
  });
}

const server = http.createServer(async (req, res) => {
  if (LATENCY_MS) await new Promise(resolve => setTimeout(resolve, LATENCY_MS));
  const url = new URL(req.url, 'http://localhost');
  const parts = url.pathname.split('/').filter(Boolean);
  if (req.method === 'GET' && url.pathname === '/api/build') return send(res, 200, { build: BUILD });
  if (req.method === 'POST' && url.pathname === '/api/test/reset') { reset(); return send(res, 204, {}); }
  const who = actor(req);
  if (!who) return send(res, 401, { error: 'unauthenticated' });
  if (req.method === 'GET' && url.pathname === '/api/me') return send(res, 200, who);
  if (req.method === 'GET' && parts[1] === 'items' && parts[2]) {
    const item = items[parts[2]];
    return item ? send(res, 200, item) : send(res, 404, { error: 'not found' });
  }
  if (req.method === 'GET' && url.pathname === '/api/orders') return send(res, 200, [...orders.values()]);
  if (req.method === 'POST' && url.pathname === '/api/orders') {
    if (who.role !== 'CLERK' && !FAULTS.has('auditor-can-create')) return send(res, 403, { error: 'forbidden' });
    const input = await body(req);
    const item = input && items[input.item_id];
    const quantity = input && Number.isInteger(input.quantity) ? input.quantity : 0;
    if (!item || quantity < 1) return send(res, 422, { error: 'invalid order' });
    if (item.stock < quantity) return send(res, 409, { error: 'insufficient stock' });
    item.stock -= quantity;
    const total = FAULTS.has('wrong-total') ? item.unit_price_cents : item.unit_price_cents * quantity;
    const order = { id: nextId++, item_id: item.id, quantity, total_cents: total, status: 'OPEN', created_by: who.user };
    orders.set(order.id, order);
    if (FAULTS.has('lost-response-once') && !dropped) { dropped = true; return req.socket.destroy(); }
    return send(res, 201, order);
  }
  if (req.method === 'POST' && url.pathname === '/api/orders/cancel') {
    if (who.role !== 'CLERK') return send(res, 403, { error: 'forbidden' });
    const input = await body(req);
    const ids = input && Array.isArray(input.ids) ? input.ids : [];
    const found = ids.map(id => orders.get(Number(id)));
    if (!ids.length || found.some(o => !o || o.status === 'CANCELLED')) return send(res, 409, { error: 'not cancellable' });
    if (!FAULTS.has('bulk-cancel-noop')) {
      for (const order of found) { order.status = 'CANCELLED'; items[order.item_id].stock += order.quantity; }
    }
    return send(res, 200, { ok: true, cancelled: ids.length });
  }
  if (parts[1] === 'orders' && parts[2]) {
    const order = orders.get(Number(parts[2]));
    if (!order) return send(res, 404, { error: 'not found' });
    if (req.method === 'GET' && parts.length === 3) return send(res, 200, order);
    if (req.method === 'POST' && parts[3] === 'cancel') {
      if (who.role !== 'CLERK' && !FAULTS.has('auditor-can-cancel')) return send(res, 403, { error: 'forbidden' });
      if (order.status === 'CANCELLED') return send(res, 409, { error: 'already cancelled' });
      if (!FAULTS.has('cancel-noop')) {
        order.status = 'CANCELLED';
        items[order.item_id].stock += order.quantity;
      }
      return send(res, 200, { ok: true });
    }
  }
  return send(res, 404, { error: 'not found' });
});

server.listen(PORT, '127.0.0.1');
