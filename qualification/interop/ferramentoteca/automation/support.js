// Fixtures of the synthetic Ferramentoteca: which user and tool plays each named fixture, one request context per member.
const { test, expect } = require('@playwright/test');
const USERS = { MEMBRO_A: 'ana', MEMBRO_B: 'bento', VOLUNTARIO_A: 'vera', ZELADOR_A: 'zeca' };
const TOOLS = { A: 'furadeira', B: 'serrote', C: 'escada', D: 'lixadeira', E: 'alicate' };

function memberOf(playwright, baseURL, who, contexts) {
  const open = async () => (contexts[who] ??= await playwright.request.newContext({ baseURL, extraHTTPHeaders: { 'X-User': USERS[who] } }));
  return {
    async reserve(tool) { return (await open()).post('/api/reservations', { data: { tool } }); },
    async mine() { return (await (await open()).get('/api/reservations')).json(); },
    async myTools() { return (await this.mine()).map((r) => r.tool).sort(); },
    async cancel(id) { return (await open()).delete(`/api/reservations/${id}`); },
    async statusOf(tool) { return (await (await (await open()).get('/api/tools')).json()).find((t) => t.id === tool).status; },
    async has(...tools) { for (const tool of tools) if ((await this.reserve(tool)).status() !== 201) throw new Error('setup: reservation not created'); },
  };
}

const run = test.extend({
  as: async ({ playwright, baseURL, request }, use) => {
    await request.post('/test/reset');
    const contexts = {};
    await use((who) => memberOf(playwright, baseURL, who, contexts));
    for (const context of Object.values(contexts)) await context.dispose();
  },
});
const act = (...actors) => actors.forEach((a) => test.info().annotations.push({ type: 'fte:actor', description: a }));
const home = (who, layout) => `/?user=${USERS[who]}${layout ? `&layout=${layout}` : ''}`;
const toolRow = (page, tool) => page.getByRole('listitem').filter({ hasText: tool });
module.exports = { test: run, expect, TOOLS, act, home, toolRow };
