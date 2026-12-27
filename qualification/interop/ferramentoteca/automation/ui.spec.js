const { test, expect, TOOLS: T, act, home, toolRow } = require('./support');
const menu = (page) => page.getByRole('navigation', { name: 'Menu' });
const mineLink = (page) => menu(page).getByRole('link', { name: 'Minhas reservas' });

test('TC-001 reservar uma ferramenta disponível', async ({ page, as }) => {
  as('MEMBRO_A'); act('MEMBRO_A'); await page.goto(home('MEMBRO_A'));
  await test.step('1: MEMBRO_A reserva FERRAMENTA_A na lista', async () => {
    await page.getByRole('button', { name: `Reservar ${T.A}` }).click();
    await expect(toolRow(page, T.A), '[A1.1] FERRAMENTA_A aparece como reservada').toContainText('reservada');
  });
  await test.step('2: MEMBRO_A abre Minhas reservas', async () => {
    await expect(mineLink(page), '[A2.0] o menu oferece Minhas reservas').toBeVisible();
    await mineLink(page).click();
    await expect(toolRow(page, T.A), '[A2.1] FERRAMENTA_A aparece na lista do membro').toBeVisible();
  });
});

test('TC-002 ferramenta reservada aparece como reservada para outro membro', async ({ page, as }) => {
  await as('MEMBRO_A').has(T.A); act('MEMBRO_A', 'MEMBRO_B');
  await test.step('1: MEMBRO_B abre a lista de ferramentas', async () => {
    await page.goto(home('MEMBRO_B'));
    await expect(toolRow(page, T.A), '[A1.1] FERRAMENTA_A aparece como reservada para MEMBRO_B').toContainText('reservada');
  });
});

test('TC-007 cancelar a própria reserva', async ({ page, as }) => {
  await as('MEMBRO_A').has(T.A); act('MEMBRO_A');
  await page.goto(home('MEMBRO_A')); await mineLink(page).click(); await toolRow(page, T.A).waitFor();
  await test.step('1: MEMBRO_A cancela a reserva de FERRAMENTA_A', async () => {
    await page.getByRole('button', { name: `Cancelar ${T.A}` }).click();
    await expect(toolRow(page, T.A), '[A1.1] a reserva sai da lista do membro').toHaveCount(0);
  });
});

test('TC-010 ferramenta volta a ficar disponível depois do cancelamento', async ({ page, as }) => {
  await as('MEMBRO_A').has(T.A); act('MEMBRO_A');
  await page.goto(home('MEMBRO_A')); await mineLink(page).click();
  await test.step('1: MEMBRO_A cancela a reserva em Minhas reservas', async () => {
    await page.getByRole('button', { name: `Cancelar ${T.A}` }).click();
    await expect(toolRow(page, T.A), '[A1.1] a reserva sai da lista').toHaveCount(0);
  });
  await test.step('2: MEMBRO_A abre a lista de ferramentas', async () => {
    await menu(page).getByRole('link', { name: 'Ferramentas' }).click();
    await expect(toolRow(page, T.A), '[A2.1] FERRAMENTA_A aparece como disponível').toContainText('disponível');
  });
});

for (const [id, layout, label] of [['TC-011', '', 'normal'], ['TC-012', 'compact', 'compacta']]) {
  test(`${id} abrir Minhas reservas pelo menu na tela ${label}`, async ({ page, as }) => {
    await as('MEMBRO_A').has(T.A); act('MEMBRO_A');
    if (layout) await page.setViewportSize({ width: 390, height: 800 });
    await page.goto(home('MEMBRO_A', layout));
    await test.step('1: MEMBRO_A escolhe Minhas reservas no menu', async () => {
      await expect(mineLink(page), '[A1.0] o menu oferece Minhas reservas').toBeVisible();
      await mineLink(page).click();
      await expect(page.getByRole('heading', { name: 'Minhas reservas' }), '[A1.1] a lista das reservas é aberta').toBeVisible();
      await expect(toolRow(page, T.A), '[A1.2] a reserva ativa aparece').toBeVisible();
    });
  });
}

test('TC-019 da reserva ao cancelamento', async ({ page, as }) => {
  as('MEMBRO_A'); act('MEMBRO_A'); await page.goto(home('MEMBRO_A'));
  await test.step('1: MEMBRO_A reserva FERRAMENTA_A', async () => {
    await page.getByRole('button', { name: `Reservar ${T.A}` }).click();
    await expect(toolRow(page, T.A), '[A1.1] FERRAMENTA_A aparece como reservada').toContainText('reservada');
  });
  await test.step('2: MEMBRO_A escolhe Minhas reservas no menu', async () => {
    await expect(mineLink(page), '[A2.0] o menu oferece Minhas reservas').toBeVisible();
    await mineLink(page).click();
    await expect(toolRow(page, T.A), '[A2.1] a reserva ativa aparece').toBeVisible();
  });
  await test.step('3: MEMBRO_A cancela a reserva', async () => {
    await page.getByRole('button', { name: `Cancelar ${T.A}` }).click();
    await expect(toolRow(page, T.A), '[A3.1] a reserva sai da lista').toHaveCount(0);
  });
  await test.step('4: MEMBRO_A abre a lista de ferramentas', async () => {
    await menu(page).getByRole('link', { name: 'Ferramentas' }).click();
    await expect(toolRow(page, T.A), '[A4.1] FERRAMENTA_A aparece como disponível').toContainText('disponível');
  });
});
