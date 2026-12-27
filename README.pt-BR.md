# Functional Test Executor (FTE)

**Um teste verde não é prova.** A FTE executa seus testes aprovados com o agente de IA que você já usa e só confirma um resultado quando a evidência guardada prova e uma revisão separada concorda.

### [Visite o site](https://soturine.github.io/functional-test-executor/pt/) · [Abra um relatório real](https://soturine.github.io/functional-test-executor/example/report.html) · [English](README.md)

[![Um teste só confere se clicou em Salvar: a ferramenta de automação diz que passou, a FTE diz que não está confirmado. Depois ele confere o livro e o problema aparece. O relatório real abre em um problema confirmado](docs/images/demo.pt.gif)](https://soturine.github.io/functional-test-executor/pt/)

![versão 0.3.0](https://img.shields.io/badge/versão-0.3.0-7a2e6e) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-7a2e6e) ![licença Apache-2.0](https://img.shields.io/badge/licença-Apache--2.0-7a2e6e) [![CI](https://github.com/Soturine/functional-test-executor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Soturine/functional-test-executor/actions/workflows/ci.yml)

[Como começar](#como-começar) · [Roadmap](docs/roadmap.md) · [Documentação](docs/README.md) · [Notas da release](docs/release-notes-0.3.0.pt-BR.md)

## Em palavras simples

Um teste automático segue um roteiro. Se o roteiro nunca olha para o que importa, ele fica verde do mesmo jeito. A FTE pede mais antes de dizer "passou":

- **Cada resultado esperado precisa da sua verificação.** Um passo que ninguém olhou aparece no relatório.
- **Quem executa não é quem aprova.** Um segundo revisor lê a evidência.
- **Diz quando não sabe.** Não confirmado, bloqueado e esperando uma pessoa são respostas de verdade.
- **O relatório diz o que fazer em seguida,** em linguagem simples, em um arquivo que abre sem internet.

| O relatório, primeira tela (visual da próxima versão) | O site, no tema escuro |
|---|---|
| ![Relatório: 11 de 13 testes executados, 1 problema confirmado no produto](docs/images/report-summary.png) | ![Site no tema escuro e em português](docs/images/site-dark.png) |

## O que é o FTE?

O Functional Test Executor é uma **skill de IA para QA funcional, automação de testes e testes de regressão**. Você fornece casos de teste aprovados e o agente os transforma em ações reais, verificações relevantes e relatórios com evidências.

Ele funciona com casos locais, handoffs do [Functional Test Designer (FTD)](https://github.com/Soturine/functional-test-designer) e Azure DevOps Test Plans. Aproveita ferramentas existentes, como Playwright, sem recriar um navegador ou uma engine de IA.

Foi pensado para profissionais de QA, SDETs, desenvolvedores e equipes que desejam usar IA em testes sem aceitar automaticamente qualquer resultado gerado.

> **Versão atual:** v0.3.0, qualificada para execução local em aplicações sintéticas. A leitura e a publicação em Azure DevOps real ainda não foram qualificadas; a publicação de PASS/FAIL funcional está intencionalmente desativada. Mobile, IoT e outras ferramentas são evoluções futuras.

## Por que usar o FTE?

Imagine um TC que exige que um registro salvo continue aparecendo após recarregar a página. Uma automação que verifica somente o clique no botão Salvar pode ficar verde no Playwright, mesmo que o registro nunca tenha sido gravado.

O FTE exige que o resultado esperado esteja ligado a uma assertion executada, valida as evidências e utiliza uma revisão semântica separada. Um teste verde no runner não se torna automaticamente um PASS funcional.

| Sem contrato de execução | Com FTE |
| --- | --- |
| Script verde pode ignorar o requisito real | Resultados esperados ligados a assertions executadas |
| Funcionalidade ausente pode mascarar falha | Bloqueios e evidências insuficientes ficam explícitos |
| Resultados misturados entre configurações | Revisões, iterações e Test Points identificados |
| Retry pode ocultar falhas anteriores | Tentativas e histórico preservados |
| Erro do runner confundido com defeito do produto | Diagnóstico diferencia falhas, erros e bloqueios |

## Como funciona?

```mermaid
flowchart TD
    A["Casos de teste locais aprovados"] --> C["FTE: interpretar e avaliar prontidão"]
    B["Azure DevOps Test Plans"] --> C
    F["Handoff do FTD"] --> C
    C --> D["Agente escolhe ferramentas nativas"]
    D --> E["Executar ações e assertions"]
    E --> G["Integridade das evidências + revisão semântica"]
    G --> H["Resultados verificados e relatórios locais"]
    H -. "Futuro: qualificação real autorizada" .-> I["Publicação funcional no Azure"]
```

O agente interpreta os testes, escolhe ferramentas e escreve automações quando necessário. O runtime Python protege identidade, integridade, evidências e limites de autorização.

## O que já é possível fazer?

- Avaliar casos aprovados, identificar pré-condições, permissões e bloqueios.
- Gerar e executar automações Playwright com evidências por assertion e revisão separada.
- Consumir metadados FTD v2.6.0 e handoffs v2.7.0, incluindo dúvidas bloqueantes e linhagem ADR.
- Trabalhar com Shared Steps, Shared Parameters, iterações e identidade exata dos Test Points.
- Registrar tentativas, planejar retomadas seguras e reexecução seletiva após manutenção.
- Gerar relatórios locais HTML, Markdown, JSON e CTRF, distinguindo resultados declarados de verificados.
- Preparar publicação e testar recuperação utilizando uma API Azure simulada.

Não exige SDK de IA, serviço pago, conta cloud ou instalação de outras skills.

## Como começar

Requisitos: Git, Python 3.11+ e um agente de código com suporte a Agent Skills locais. Para testes web, utilize um ambiente de testes autorizado e uma instalação funcional do Playwright (Node.js e navegadores conforme o projeto). O Azure é opcional.

### 1. Instalar no Claude Code

No diretório do **projeto que você deseja testar**:

```bash
git clone https://github.com/Soturine/functional-test-executor.git .claude/skills/functional-test-executor
python .claude/skills/functional-test-executor/scripts/fte.py --version
```

Em outros agentes, siga o diretório de skills documentado pelo próprio ambiente e preserve a estrutura do repositório. O ponto de entrada é [SKILL.md](SKILL.md). A instalação e os comandos offline foram conferidos; a seleção automática em uma sessão nova ainda não está qualificada.

### 2. Converse com o agente

```text
Use o Functional Test Executor para ler os casos de teste aprovados
do checkout. Avalie a prontidão e execute os casos elegíveis no meu
ambiente local com Playwright. Verifique cada resultado esperado,
salve as evidências e gere um relatório. Não publique nada no Azure.
```

Ou, para utilizar junto com o FTD:

```text
Inspecione este handoff do FTD, identifique os casos bloqueados
e elegíveis e preserve os resultados esperados originais.
Prepare a execução local, sem executar ou publicar por enquanto.
```

O FTE não inventa requisitos nem altera o resultado esperado para fazer o teste passar. Uma solicitação de inspeção não implica execução.

Não é preciso escolher modos nem perfis. O agente planeja com um comando e segue o brief, que registra cada decisão, as ferramentas encontradas, a automação qualificada a reutilizar, as lanes, o estado de retomada e o que depende de você:

```bash
python .claude/skills/functional-test-executor/scripts/fte.py plan --handoff handoff.json   # ou --cases cases.json
# ... o agente executa; um revisor independente grava review.json ...
python .claude/skills/functional-test-executor/scripts/fte.py finish --run .fte/runs/r1 --cases .fte/cases.json
```

### 3. Opcional: Azure ou handoff do FTD

No diretório da skill, copie [config.example.json](config.example.json) para um `fte.config.json` privado, configure organização e projeto autorizados e autentique com Azure CLI ou variável de ambiente apropriada. Não faça commit de credenciais.

```bash
python scripts/fte.py fetch --config fte.config.json --plan-id 12
python scripts/fte.py inspect --config fte.config.json --plan-id 12 --out .fte/inspection
python scripts/fte.py handoff --handoff handoff.json --out plan.json
python scripts/fte.py doctor --cwd caminho/do/projeto   # inventário de ferramentas, somente leitura
```

Os demais comandos são opcionais (blocos de construção e overrides): veja a [referência da CLI](references/cli.md).

Fetch e inspect são somente leitura; Azure real permanece não qualificado. O handoff offline gera um plano, não comprova que um TC é executável. Consulte o [procedimento de execução](procedures/execution.md) e o [contrato técnico](references/execution-contract.md).

## Resultados da qualificação

| Evidência | Resultado registrado |
| --- | --- |
| Linux, Python 3.11 (CI) | 343 testes aprovados |
| Windows 10, Python 3.11 e 3.12 | 342 aprovados, 1 skip de ambiente |
| Aplicação sintética Shelfwise | 36/36 conforme gabarito; 0 falso PASS crítico e 0 falso FAIL |
| Aplicação reservada Appointly | 6/6 conforme gabarito |
| Automações propositalmente defeituosas | 9/9 não receberam PASS, apesar do runner verde |
| API sintética Tallyhouse (18/12/2026) | 13/13 conforme gabarito; automação que só verificava status não recebeu PASS quando o cancelamento retornava 200 sem efeito |

Os dogfoods web foram executados em 06/12/2026. A candidata foi desenvolvida com o corpus Shelfwise; Appointly é a avaliação menos enviesada. A revisão foi feita por um subagente separado da mesma família de modelos. Os resultados se limitam aos cenários avaliados. Veja o [ledger de qualificação](docs/qualification-ledger.md), a [prontidão da release](docs/release-readiness.md) e os [resultados registrados](qualification/results/).

## Próximas etapas

| Versão | Foco |
| --- | --- |
| v0.2.0 — lançada | Execução local com evidências |
| **v0.3.0 — lançada** | Um comando para planejar, um para encerrar; API; recuperação segura; reuso de automação revisada; relatório para todos |
| v0.4.0 — proposta | Qualificação autorizada do Azure DevOps real; novas modalidades de execução nativa |
| v0.5.0 — proposta | Reutilização, recuperação e self-healing controlado |
| v0.6.0 — proposta | Integração opcional do ecossistema |
| v1.0.0 — proposta | Contratos estáveis e qualificação independente |

[Roadmap completo, marcos e critérios de lançamento →](docs/roadmap.md)

## Ecossistema

| Projeto | Responsabilidade |
| --- | --- |
| [Functional Test Designer](https://github.com/Soturine/functional-test-designer) | Criação e manutenção de casos funcionais |
| **Functional Test Executor** | Execução dos casos aprovados e verificação das evidências |
| [Assertiva](https://github.com/Soturine/Assertiva) | Auditoria da efetividade dos testes |
| [Product Backlog Designer](https://github.com/Soturine/product-backlog-designer) | Estruturação de requisitos e backlog |
| [QE Engineering](https://github.com/Soturine/qe-engineering-skill) | Práticas de engenharia de qualidade |

Integrações opcionais: a compatibilidade com o FTD foi testada, e as demais possuem seus próprios estados de qualificação.

## Documentação e contribuições

- [Índice de documentação](docs/README.md) e [arquitetura](docs/agent-runtime-boundaries.md)
- [Instruções da skill](SKILL.md), [ferramentas nativas](references/tools.md), [relatórios](references/reporting.md)
- [Compatibilidade FTD](references/ftd-compatibility.md), [segurança](docs/security.md), [changelog](CHANGELOG.md)

Sugestões, issues e pull requests são bem-vindos. Utilize exemplos sintéticos ou públicos autorizados, informe a versão e preserve os resultados esperados e as proteções de publicação. Nunca envie informações privadas, credenciais ou logs sensíveis.

Para executar a suíte local, na raiz do repositório:

```bash
python -m unittest discover -s tests -v
```

## Licença

[Apache License 2.0](LICENSE). Consulte o texto da licença para permissões, condições e limitações. Ferramentas de terceiros mantêm suas respectivas licenças.

Criado e mantido por [Soturine](https://github.com/Soturine).
