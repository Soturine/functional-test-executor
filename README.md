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

A regra principal é simples: **o Test Case é a fonte da verdade da execução**. Esta skill não consulta PRD, requisitos, ADR, User Story ou código-fonte para reinventar o que o teste deveria fazer.

## Estado atual

`v0.1.0` implementa a base pequena do fluxo:

- leitura de TCs de uma Suite no Azure DevOps Test Plans;
- normalização de ID, título, passos, resultados esperados e Test Points;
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

Existem somente quatro checkpoints bloqueantes no `SKILL.md`: `FETCH`, `RUNNABLE`, `EXECUTION` e `PUBLISH`. Ausência de screenshot em um FAIL, por exemplo, é warning; não vira uma árvore de quality gates.

## Estrutura

```text
functional-test-executor/
├── SKILL.md
├── README.md
├── config.example.json
├── references/
│   └── execution-contract.md
├── scripts/
│   ├── ado.py
│   └── fte.py
└── tests/
    └── test_runtime.py
```

## Configuração

Copie `config.example.json` para `fte.config.json` e ajuste organização/projeto.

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

Buscar casos da Suite:

```bash
python scripts/fte.py fetch --config fte.config.json --plan-id 12 --suite-id 34
```

A saída padrão é `.fte/cases.json`.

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
