# Roadmap

Current development candidate 0.2.0-dev, not a stable release. Preserve the seven September develop commits; no merge/tag/release until qualification.

| Milestone | Scope | State |
|---|---|---|
| M0 | Audit, tool research, agent/runtime boundaries | Initial audit documented |
| M1 | Native-first agent workflow, tool discovery, direct/generate/replay/hybrid | Procedures implemented; agent-led dogfood NOT_RUN |
| M2 | FTD metadata, Azure point identity, privacy, approval, stale checks | Initial implementation; live Azure NOT_RUN |
| M3 | Native runner evidence, generated automation, per-step receipts, failure diagnosis | Narrow Playwright JSON import; actual runner qualification pending |
| M4 | Reuse, isolation, regression, variant aggregation, partial resume | Planned |
| M5 | API/mobile/IoT/load/manual/hybrid native tools | Procedures only; qualification pending |
| M6 | PBD/FTD/Assertiva/QE/Derivanta contracts, offline report, CI exports | Local report implemented; other integrations pending |
| M7 | Independent agent qualification, holdout, security and release | Planned |

Prioritize incorrect PASS prevention over feature count. Fix native failure evidence, assertion mapping, shared step resolution, parameter/variant accounting, per-step Azure publication, run recovery/idempotence, attachment redaction, assertion and variant completeness accounting before claiming enterprise readiness. Keep optional integrations thin. No broad adapter hierarchy unless a real use case demonstrates value.

## Ecosystem
PBD owns planning and backlog; FTD owns functional test design; QE Engineering owns broad quality model/audit; FTE executes approved tests; Assertiva independently challenges test quality; Derivanta governs engineering lifecycle. PBD handoff to FTD is context and seeds, not an authority. FTE consumes approved Azure or selected local cases, not the PBD backlog as an oracle. No mandatory installation of other skills. Feed results and evidence back through explicit versioned contracts; never edit upstream cases or backlog automatically.

## Qualification
See [protocol](../benchmarks/protocol.md). Use only synthetic public examples, no private customer source or credentials. All unexecuted claims remain NOT_RUN.

See [qualification ledger](qualification-ledger.md) for explicit exit criteria and open gaps.
