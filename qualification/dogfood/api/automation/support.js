// Shared API harness for the Tallyhouse cases: an isolated request context per actor (no shared cookies or
// headers between actors), observed identity and build annotations, and a reset before each test.
'use strict';
const { test, request } = require('@playwright/test');

const ACTORS = { CLERK_A: { token: 'synthetic-clerk-token', role: 'CLERK' },
                 AUDITOR_B: { token: 'synthetic-auditor-token', role: 'AUDITOR' } };

// The actor is annotated only after the service itself says who is acting.
async function as(alias, baseURL) {
  const spec = ACTORS[alias];
  const context = await request.newContext({ baseURL, extraHTTPHeaders: { Authorization: `Bearer ${spec.token}` } });
  const me = await (await context.get('/api/me')).json();
  test.info().annotations.push({ type: 'fte:actor', description: me.role === spec.role ? alias : `UNEXPECTED:${me.role}` });
  return context;
}

test.beforeEach(async ({ request: anonymous }) => {
  await anonymous.post('/api/test/reset');
  const { build } = await (await anonymous.get('/api/build')).json();
  test.info().annotations.push({ type: 'fte:build', description: build });
});

module.exports = { as };
