# Functional Test Executor v0.3.0

[English](release-notes-0.3.0.md)

**Um comando planeja a execução, um comando a encerra, e o relatório diz em palavras simples o que foi provado.**

**Escopo: qualificada para execução local em aplicações sintéticas.** A publicação de PASS ou FAIL funcional no
Azure DevOps continua bloqueada no código. Nenhuma organização real do Azure foi usada.

> **Segurança: confira suas evidências antigas.** Arquivos de evidência gravados antes desta versão podem conter
> senhas digitadas por um teste. Procure por elas, apague ou restrinja o que não precisa e troque qualquer senha
> real que encontrar. As novas evidências removem valores digitados e credenciais
> ([contrato](../references/execution-contract.md)).

## Destaques

- **Você não escolhe modos.** `fte.py plan` lê os casos ou um handoff da FTD e decide o que reutilizar, o que
  escrever, o que executar separado e o que precisa de uma pessoa. `fte.py finish` importa, confere, gera o relatório
  e atualiza o índice.
- **Um relatório para pessoas.** Uma página offline com um veredito simples, um bloco por teste e o que fazer em
  seguida, em português, inglês e espanhol, clara e escura. Ela nunca diz mais do que os resultados verificados.
- **Um teste que não mudou não precisa de nova revisão.** A repetição limpa de uma automação já revisada herda a
  revisão, desde que todos os arquivos de que ela depende sejam os mesmos.
- **Menos trabalho manual.** `draft-binding` rascunha a ligação entre os passos escritos e a automação. O que os nomes
  não resolvem é listado, nunca adivinhado.
- **Três respostas que antes se misturavam.** Um defeito do produto, uma falha da automação e um caso de teste
  desatualizado.
- **Recuperação segura.** Depois de uma resposta perdida, a FTE se recusa a repetir uma ação de efeito desconhecido
  até alguém conferir.
- **FTD v2.9.0 e v2.10.0.** Seleções, ordem de execução, verificações consolidadas, variantes e contexto do projeto
  são lidos. As observações voltam para a FTD e, de lá, para a história no Product Backlog Designer.
- **Suítes grandes.** Com 1000 casos, o planejamento cai de 5,7 s para 1,5 s, e o índice, de 13,2 s para 2,2 s.

## Qualificação (somente dados sintéticos)

| Verificação | Resultado |
|---|---|
| Aplicação de biblioteca com 6 regras quebradas de propósito, uma por vez, navegador real, 3 rodadas (27/12/2026) | O runner falhou na regra quebrada todas as vezes (18 de 18) e em nada mais, em 456 execuções de teste. **0 PASS ou FAIL formal**: nenhum revisor independente participou |
| API sintética, com revisão independente (18/12/2026) | 13/13 e 18/18 conforme o gabarito congelado |
| Controle de jornada em navegador real (18/12/2026) | Um teste que pula um menu obrigatório fica verde no runner e inconclusivo na FTE |
| Resposta perdida (18/12/2026) | A repetição ingênua gera uma falha falsa; a FTE a recusa até o efeito ser conferido |
| Ida e volta com a FTD v2.9.0 e v2.10.0 | Mesmas respostas; só mudam versões e digests |
| Testes unitários e de contrato | 343, 1 pulado no Windows; Python 3.11 e 3.12 no Windows, 3.11 no Linux |
| Resultados da v0.2.0 (Shelfwise 36/36, Appointly 6/6) | Mantidos como registrados em 06/12/2026. Suas evidências e revisões foram verificadas de novo; os testes não foram executados de novo |

## Limitações conhecidas

- O Azure DevOps real não está qualificado; a publicação de resultados funcionais está desativada.
- Todos os revisores até agora foram agentes da mesma família de modelos do autor.
- A FTE não foi comparada com um agente sem a skill em regressões repetidas.
- Só evidências do Playwright são importadas, para web e API. Mobile, IoT e dispositivos são apenas procedimentos.
- O isolamento de rede do ambiente de teste fica por sua conta.

## Atualizando da 0.2.0

- Casos, bindings, revisões e resultados antigos continuam sendo lidos.
- A automação registrada pela 0.2.0 não tem a lista dos arquivos de que depende, então sua revisão não é herdada. A
  primeira repetição precisa de uma nova revisão.
- Textos esperados e recebidos são registrados como formatos. Para dados sintéticos, `FTE_EVIDENCE_VALUES=visible` os
  mantém.
- `reconciled=true` sozinho não libera mais uma nova tentativa depois de um efeito incerto. Registre o que foi achado.

Detalhes: [CHANGELOG](../CHANGELOG.md) · [ledger de implementação](implementation-ledger.md) ·
[prontidão da release](release-readiness.md).
