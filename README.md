# Functional Test Executor

Agent Skill para fechar o ciclo de execução dos Test Cases do Azure DevOps Test Plans:

```text
Azure DevOps Test Cases
        ↓
export local
        ↓
Playwright / TestSprite
        ↓
PASS / FAIL / BLOCKED / ERROR
        ↓
screenshot / trace / logs
        ↓
Azure DevOps Test Run + Test Results + attachments
```

Functional Test Executor reads existing Azure DevOps Test Cases and executes them as written. It does not redesign tests or reread product requirements.

A regra principal é simples: **o Test Case é a fonte da verdade da execução**. Esta skill não consulta PRD, requisitos, ADR, User Story ou código-fonte para reinventar o que o teste deveria fazer.

## Estado atual

A base pequena do fluxo:

- leitura de um Test Plan inteiro (todas as Suites) ou de uma Suite explícita, somente com GET;
- deduplicação de Work Items preservando todas as participações em Suites e Test Points;
- preservação dos campos brutos do Azure (Description HTML, Steps XML, Tags, Priority, Rev...) ao lado da visão normalizada;
- leitura genérica das seções publicadas na Description (pré-condições, dados de teste, pós-condições, limpeza, contratos de estado/requisição, variantes, recursos, ambiente) e da identidade `ftd-key:` do Functional Test Designer;
- autenticação por PAT, Azure CLI ou login interativo, com token somente em memória;
- inspeção de um Test Plan com diagnóstico leve de prontidão para automação futura;
- comparação opcional com um pacote de exportação do FTD (recurso de desenvolvimento/auditoria);
- contrato local de resultados;
- validação leve de resultados;
- criação de Test Run no Azure DevOps;
- publicação de resultado por Test Point;
- upload de evidências existentes para o Test Result;
- conclusão do Test Run.

A execução do navegador continua delegada ao Playwright/Playwright CLI. TestSprite é um engine opcional de execução, não uma segunda fonte de verdade.

## O que foi aproveitado dos benchmarks

A arquitetura foi deliberadamente montada com as partes fortes dos projetos analisados, sem copiar a complexidade inteira de nenhum deles:

- **Microsoft Playwright / playwright-cli** — CLI pequena para agentes, sessões, snapshots, locators, console/network, screenshot, trace e vídeo; a ferramenta executa e a skill orquestra.
- **Anthropic webapp-testing** — helpers usados como black boxes e separação entre lifecycle de ambiente e lógica de teste.
- **lackeyjb/playwright-skill** — skill fina sobre Playwright, scripts reaproveitáveis, diretório explícito de artefatos e preferência por locators semânticos.
- **Microsoft azure-devops-mcp** — Azure como thin REST layer; Plan → Suite → Cases, paginação e domínio Test Plans isolado.
- **playwright-azure-reporter** — associação por Test Case/Test Point, mapeamento de status, Test Run, error message/stack trace e upload de screenshot/trace/log por resultado.
- **TestSprite CLI** — failure bundle autocontido e separação clara entre verdict factual e análise da falha.
- **azure-devops-testplans-playwright sample** — o Azure Test Case continua sendo a identidade rastreável do teste automatizado.

## Filosofia

Sem framework dentro do framework.

```text
fetch → execute → evidence → publish
```

O `SKILL.md` descreve quatro estados do ciclo de vida: `FETCH`, `RUNNABLE`, `EXECUTION` e `PUBLISH`. Ausência de screenshot em um FAIL, por exemplo, é warning; não vira uma árvore de quality gates. Fidelidade e prontidão são relatórios, não gates.

## Estrutura

```text
functional-test-executor/
├── SKILL.md
├── README.md
├── config.example.json
├── references/
│   └── execution-contract.md
├── scripts/
│   ├── ado.py        # leitura (GET) / publicação no Azure, normalização, autenticação
│   ├── fidelity.py   # comparação opcional com o pacote do FTD (auditoria)
│   └── fte.py        # CLI: fetch, inspect, validate, publish
└── tests/
    └── test_runtime.py
```

## Configuração

Copie `config.example.json` para `fte.config.json` e ajuste organização/projeto.

`azure.auth_type` (ou `--auth`) aceita `pat`, `bearer`, `azure-cli` e `interactive`.

- `azure-cli`: usa a sessão do `az login`; o executável é resolvido com `shutil.which` (inclui `az.cmd` no Windows) e chamado sem shell. O token fica só em memória.
- `interactive`: abre o navegador uma única vez por processo (requer `azure-identity`).
- `pat`/`bearer`: lê o token da variável indicada em `azure.token_env`.

O PAT fica fora do arquivo:

```bash
export AZURE_DEVOPS_PAT="..."
```

No PowerShell:

```powershell
$env:AZURE_DEVOPS_PAT="..."
```

A conta precisa de acesso de leitura/escrita ao Test Plans para publicar runs, resultados e attachments.

## Uso

Buscar todos os casos de um Test Plan (o plano é sempre explícito):

```bash
python scripts/fte.py fetch --config fte.config.json --plan-id 12
```

Ou só uma Suite:

```bash
python scripts/fte.py fetch --config fte.config.json --plan-id 12 --suite-id 34
```

A saída padrão é `.fte/cases.json`.

Inspecionar um Test Plan sem executar nem escrever nada no Azure:

```bash
python scripts/fte.py inspect --config fte.config.json --plan-id 12 --auth azure-cli \
  --ftd-package caminho/azure-export-package.json --out .fte/inspection
```

Gera `azure-raw.json`, `cases.json`, `readiness.json` e, somente com `--ftd-package`, `fidelity.json`/`fidelity.md`. `--raw .fte/inspection/azure-raw.json` refaz a análise offline.

A comparação com o pacote do FTD é um recurso de desenvolvimento/auditoria para medir o que sobrevive à ida ao Azure. A execução normal do FTE não precisa dele e não o lê.

Depois da execução pelo agente/engine, grave `.fte/results.json` conforme `references/execution-contract.md` e valide:

```bash
python scripts/fte.py validate
```

Preview sem escrita:

```bash
python scripts/fte.py publish --config fte.config.json --dry-run
```

Publicar de verdade:

```bash
python scripts/fte.py publish --config fte.config.json
```

## Playwright

Para suites persistentes, a configuração recomendada é equivalente a:

```ts
use: {
  screenshot: 'only-on-failure',
  trace: 'retain-on-failure',
  video: 'off'
}
```

Vídeo pode ser habilitado quando ele realmente ajuda. Trace costuma ser uma evidência melhor para diagnóstico porque preserva ações, DOM, network e console sem obrigar a registrar vídeo em todo run.

## TestSprite

A integração planejada é simples: transformar os passos já existentes no TC em `planSteps`, executar, receber o verdict do TestSprite e usar seu failure bundle como evidência. A skill não deve chamar geração de plano a partir de PRD/código quando o Azure TC já foi selecionado.

## Resultado local

Exemplo mínimo:

```json
{
  "schema_version": "0.1",
  "results": [
    {
      "test_case_id": 123,
      "status": "PASS",
      "duration_ms": 1820,
      "artifacts": []
    }
  ]
}
```

Para `FAIL`, informe `failed_step`; `expected` é recuperado do próprio TC durante a publicação quando aplicável.

## Segurança

- PAT/access token somente por variável de ambiente.
- Nenhuma credencial entra em `cases.json` ou `results.json`.
- A skill não deve anexar arquivos que contenham segredos.
- Um erro do runner é `ERROR`; não é convertido em `FAIL` do produto.
