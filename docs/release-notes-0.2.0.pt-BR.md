# Functional Test Executor v0.2.0

[English](release-notes-0.2.0.md)

O FTE v0.2.0 passa a exigir evidência para cada veredito funcional. Um runner nativo verde não é mais um
PASS funcional: cada resultado esperado precisa corresponder a uma asserção executada, e uma revisão
independente, vinculada aos digests do caso, da automação e da evidência, precisa concordar.

**Escopo desta release: qualificada para execução local.** A publicação normativa de PASS/FAIL no Azure
DevOps continua bloqueada até uma qualificação real e autorizada. O Azure ao vivo não foi exercitado.

## Destaques

- **Evidência de Playwright no nível da asserção.** Um reporter do FTE registra passos, eventos de expect,
  erros e digests do código-fonte (`fte.native-evidence.v1`). O `fte.binding.v2` vincula cada passo escrito a
  um passo nativo e cada resultado esperado a asserções executadas.
- **Revisão semântica independente.** O `fte.review.v1` é vinculado por digest ao caso, à automação e à
  evidência; uma revisão desatualizada ou que não cobre o caso é recusada.
- **Decisões que falham fechadas.** Evidência vazia, pulada, engolida, tautológica, fora do caminho, com alvo
  ou build errado ou desatualizada não vira PASS. FAIL exige um defeito de produto revisado em uma asserção
  vinculada. O diagnóstico da falha mais antiga separa FAIL de produto de ERROR e BLOCKED do harness.
- **Identidade de teste no Azure.** Shared Steps e Shared Parameters são resolvidos por revisão no digest do
  caso. Iterações de parâmetros são instâncias separadas. Verificação exata de Test Point e configuração.
- **Interoperabilidade com o FTD.** Os metadados do FTD v2.6.0 são fixados por um fixture gerado pelo
  produtor. O `ftd-execution-handoff/1` do candidato FTD v2.7.0 é lido por `fte.py handoff`: verificação de
  digest e identidade, elegibilidade, Questions bloqueantes, aliases aposentados e junção com o Azure que
  relata divergência de definição em vez de escolher um vencedor.
- **Execução retomável e manutenção.** Um journal encadeado por hash decide reinícios seguros. O
  `plan-reexecution` escolhe os casos a reexecutar após manutenção, por faceta e linhagem do FTD.
- **Segurança de publicação (ainda bloqueada para vereditos funcionais).** Um journal de operações e a
  reconciliação por leitura evitam escritas duplicadas após interrupção. Testado apenas contra um dublê REST.
- **Relatórios.** Escopo verificado e declarado separados; exportação CTRF 0.3.0.
- `fte --version`; um único arquivo `VERSION`; o `fte.py` roda com `python -I`.

## Qualificação (somente dados sintéticos)

| Verificação | Resultado |
|---|---|
| Dogfood Shelfwise, Playwright real (2026-12-06) | 36/36 de acordo com o gabarito congelado; 0 falso PASS crítico; 0 falso FAIL; 9/9 controles de automação defeituosa mantidos fora de PASS |
| Aplicação reservada Appointly (2026-12-06) | 6/6, sem mudanças no runtime |
| Mesmo corpus, v0.1.0 (`main`) | 21/36; 10 falsos PASS críticos; 4 falsos FAIL |
| Mesmo corpus, `develop` anterior | 13/36; nunca PASS nem FAIL |
| Replay determinístico (2026-12-07) | Reservada 6/6, controles de identidade 9/9; Shelfwise 34/36, com 2 pontos recusados como REVIEW_STALE (falha fechada) |
| Teste de mutação, módulo de decisão | 1069 mutantes, 835 eliminados na execução completa; mais 23 eliminados por testes direcionados; os outros 211 revisados e classificados como equivalentes, sem lacunas abertas e sem defeito de runtime encontrado |
| Plataformas | Windows 10 (Python 3.12); contêineres Linux (Python 3.11 e 3.12) |
| Assertiva | Auditoria 0.10.1 aprovada; as limitações do adaptador unittest foram corrigidas na 1.2.0 (verificado) |

O candidato foi desenvolvido sobre o corpus Shelfwise; a aplicação reservada é a verificação menos enviesada.

## Limitações conhecidas

- Leitura e publicação ao vivo no Azure não foram qualificadas; a publicação de PASS/FAIL funcional está desativada.
- O revisor semântico foi um subagente da mesma família de modelo do autor da automação.
- Ativação em sessão nova e linhas de base com agente sem o FTE não foram executadas.
- O handoff do FTD v2.7.0 vem de um commit ainda não lançado do FTD (`5a26669`).
- Só o Playwright está qualificado. Mobile, IoT e dispositivos físicos têm apenas procedimentos.

## Atualizando a partir da 0.1.0

- Resultados de runner declarados pelo agente não são mais aceitos. Importe a evidência nativa e adicione uma revisão.
- Os resultados são por Test Point (e por iteração), não por caso.
- Os metadados do FTD são versionados; versões e status desconhecidos falham fechados.

Detalhes: [CHANGELOG](../CHANGELOG.md) · [ledger de qualificação](qualification-ledger.md) ·
[prontidão da release](release-readiness.md).
