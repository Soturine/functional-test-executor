const { test, expect, TOOLS: T, act } = require('./support');

test('TC-003 ferramenta já reservada não aceita reserva de outro membro', async ({ as }) => {
  const [a, b] = [as('MEMBRO_A'), as('MEMBRO_B')];
  await a.has(T.A); act('MEMBRO_A', 'MEMBRO_B');
  await test.step('1: MEMBRO_B pede FERRAMENTA_A', async () => {
    expect((await b.reserve(T.A)).status(), '[A1.1] pedido recusado por indisponibilidade').toBe(409);
  });
  await test.step('2: consultar as reservas de MEMBRO_B e MEMBRO_A', async () => {
    expect(await b.myTools(), '[A2.1] nenhuma reserva criada para MEMBRO_B').toEqual([]);
    expect(await a.myTools(), '[A2.2] a reserva de MEMBRO_A continua ativa').toEqual([T.A]);
  });
});

test('TC-004 membro comum não passa de 2 reservas', async ({ as }) => {
  const a = as('MEMBRO_A');
  await a.has(T.A, T.B); act('MEMBRO_A');
  await test.step('1: MEMBRO_A pede FERRAMENTA_C', async () => {
    expect((await a.reserve(T.C)).status(), '[A1.1] pedido recusado pelo limite').toBe(409);
  });
  await test.step('2: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A2.1] continua com FERRAMENTA_A e FERRAMENTA_B').toEqual([T.A, T.B].sort());
  });
});

test('TC-005 voluntário não passa de 4 reservas', async ({ as }) => {
  const v = as('VOLUNTARIO_A');
  await v.has(T.A, T.B, T.C, T.D); act('VOLUNTARIO_A');
  await test.step('1: VOLUNTARIO_A pede FERRAMENTA_E', async () => {
    expect((await v.reserve(T.E)).status(), '[A1.1] pedido recusado pelo limite').toBe(409);
  });
  await test.step('2: consultar as reservas de VOLUNTARIO_A', async () => {
    expect(await v.myTools(), '[A2.1] continua com as 4 reservas').toEqual([T.A, T.B, T.C, T.D].sort());
  });
});

test('TC-006 pedido repetido não cria segunda reserva', async ({ as }) => {
  const a = as('MEMBRO_A'); act('MEMBRO_A');
  let first;
  await test.step('1: MEMBRO_A pede FERRAMENTA_A', async () => {
    const response = await a.reserve(T.A);
    expect(response.status(), '[A1.1] reserva criada').toBe(201);
    first = await response.json();
  });
  await test.step('2: MEMBRO_A repete o mesmo pedido', async () => {
    expect((await (await a.reserve(T.A)).json()).id, '[A2.1] devolve a reserva que já existe').toBe(first.id);
  });
  await test.step('3: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A3.1] uma única reserva de FERRAMENTA_A').toEqual([T.A]);
  });
});

test('TC-008 membro que não é zelador não cancela a reserva de outra pessoa', async ({ as }) => {
  const [a, b] = [as('MEMBRO_A'), as('MEMBRO_B')];
  await a.has(T.A); act('MEMBRO_A', 'MEMBRO_B');
  const [{ id }] = await a.mine();
  await test.step('1: MEMBRO_B tenta cancelar a reserva de MEMBRO_A', async () => {
    expect((await b.cancel(id)).status(), '[A1.1] cancelamento recusado').toBe(403);
  });
  await test.step('2: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A2.1] a reserva continua ativa').toEqual([T.A]);
  });
});

test('TC-009 zelador cancela a reserva de outra pessoa', async ({ as }) => {
  const [a, z] = [as('MEMBRO_A'), as('ZELADOR_A')];
  await a.has(T.A); act('MEMBRO_A', 'ZELADOR_A');
  const [{ id }] = await a.mine();
  await test.step('1: ZELADOR_A cancela a reserva de MEMBRO_A', async () => {
    expect((await z.cancel(id)).status(), '[A1.1] cancelamento aceito').toBe(204);
  });
  await test.step('2: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A2.1] a reserva saiu da lista de MEMBRO_A').toEqual([]);
  });
});

test('TC-013 segunda reserva do membro comum é aceita', async ({ as }) => {
  const a = as('MEMBRO_A');
  await a.has(T.A); act('MEMBRO_A');
  await test.step('1: MEMBRO_A pede FERRAMENTA_B', async () => {
    expect((await a.reserve(T.B)).status(), '[A1.1] reserva criada').toBe(201);
  });
  await test.step('2: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A2.1] duas reservas ativas').toEqual([T.A, T.B].sort());
  });
});

test('TC-014 quarta reserva do voluntário é aceita', async ({ as }) => {
  const v = as('VOLUNTARIO_A');
  await v.has(T.A, T.B, T.C); act('VOLUNTARIO_A');
  await test.step('1: VOLUNTARIO_A pede FERRAMENTA_D', async () => {
    expect((await v.reserve(T.D)).status(), '[A1.1] reserva criada').toBe(201);
  });
  await test.step('2: consultar as reservas de VOLUNTARIO_A', async () => {
    expect(await v.myTools(), '[A2.1] quatro reservas ativas').toEqual([T.A, T.B, T.C, T.D].sort());
  });
});

test('TC-015 pedido idêntico enviado em paralelo cria uma só reserva', async ({ as }) => {
  const a = as('MEMBRO_A'); await a.mine(); act('MEMBRO_A');
  await test.step('1: MEMBRO_A envia dois pedidos idênticos ao mesmo tempo', async () => {
    const answers = await Promise.all([a.reserve(T.A), a.reserve(T.A)]);
    const ids = await Promise.all(answers.map(async (r) => (await r.json()).id));
    expect(ids[0], '[A1.1] os dois pedidos apontam para a mesma reserva').toBe(ids[1]);
  });
  await test.step('2: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A2.1] uma única reserva de FERRAMENTA_A').toEqual([T.A]);
  });
});

test('TC-016 dois membros disputam a mesma ferramenta e só um consegue', async ({ as }) => {
  const [a, b] = [as('MEMBRO_A'), as('MEMBRO_B')];
  await a.mine(); await b.mine(); act('MEMBRO_A', 'MEMBRO_B');
  await test.step('1: MEMBRO_A e MEMBRO_B pedem FERRAMENTA_A ao mesmo tempo', async () => {
    const answers = await Promise.all([a.reserve(T.A), b.reserve(T.A)]);
    expect(answers.map((r) => r.status()).sort(), '[A1.1] um cria a reserva e o outro é recusado').toEqual([201, 409]);
  });
  await test.step('2: consultar as reservas dos dois membros', async () => {
    expect([...await a.myTools(), ...await b.myTools()], '[A2.1] só uma reserva de FERRAMENTA_A').toEqual([T.A]);
  });
});

test('TC-017 cancelar libera vaga no limite do membro', async ({ as }) => {
  const a = as('MEMBRO_A');
  await a.has(T.A, T.B); act('MEMBRO_A');
  await test.step('1: MEMBRO_A cancela a reserva de FERRAMENTA_A', async () => {
    await a.cancel((await a.mine()).find((r) => r.tool === T.A).id);
    expect(await a.myTools(), '[A1.1] fica com a reserva de FERRAMENTA_B').toEqual([T.B]);
  });
  await test.step('2: MEMBRO_A pede FERRAMENTA_C', async () => {
    expect((await a.reserve(T.C)).status(), '[A2.1] reserva criada').toBe(201);
  });
  await test.step('3: consultar as reservas de MEMBRO_A', async () => {
    expect(await a.myTools(), '[A3.1] FERRAMENTA_B e FERRAMENTA_C').toEqual([T.B, T.C].sort());
  });
});

test('TC-018 cancelamento pelo zelador libera a ferramenta', async ({ as }) => {
  const [a, z] = [as('MEMBRO_A'), as('ZELADOR_A')];
  await a.has(T.A); act('MEMBRO_A', 'ZELADOR_A');
  const [{ id }] = await a.mine();
  await test.step('1: ZELADOR_A cancela a reserva de MEMBRO_A', async () => {
    expect((await z.cancel(id)).status(), '[A1.1] cancelamento aceito').toBe(204);
  });
  await test.step('2: consultar a lista de ferramentas', async () => {
    expect(await a.statusOf(T.A), '[A2.1] FERRAMENTA_A disponível').toBe('available');
  });
});
