# Functional Test Executor

Execução funcional orientada ao agente, com ferramentas nativas e evidências verificáveis.

**Versão 0.2.0 — qualificada para execução local.** A publicação normativa de PASS/FAIL no Azure continua bloqueada até uma qualificação real e autorizada; veja [prontidão da release](docs/release-readiness.md).

O agente interpreta os casos aprovados, escolhe as ferramentas disponíveis e executa diretamente ou gera automações reais e reutilizáveis. O runtime protege identidade, revisão, contratos, evidências e publicação. Não recria Playwright, leitores de PDF nem um orquestrador de IA. Sucesso do runner nativo, sozinho, nunca é PASS funcional.

Qualificado localmente (dados sintéticos):

- Dogfood Shelfwise: 36/36 instâncias de acordo com o gabarito congelado, 0 falso PASS crítico, 0 falso FAIL.
- Aplicação reservada Appointly: 6/6, sem mudanças no runtime.
- Linhas de base no mesmo corpus: a v0.1.0 teve 10 falsos PASS críticos em 36; o candidato, nenhum.
- Suíte em Windows 10 e Linux (Python 3.11 e 3.12); teste de mutação do módulo de decisão.
- Metadados FTD v2.6.0 e o handoff de execução do candidato FTD v2.7.0.

Não qualificado: Azure ao vivo (publicação PASS/FAIL bloqueada), mobile e dispositivos físicos, ativação em sessão nova e linhas de base sem o FTE.

Consulte [README](README.md), [skill](SKILL.md), [contrato](references/execution-contract.md), [ferramentas](references/tools.md), [ledger de qualificação](docs/qualification-ledger.md) e [notas da release](docs/release-notes-0.2.0.pt-BR.md). Exportação e inspeção são somente leitura; publicação depende de aprovação explícita.
