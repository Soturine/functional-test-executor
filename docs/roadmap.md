# Roadmap

Release candidate 0.2.0: qualified for local execution; normative PASS/FAIL publication stays blocked ([release readiness](release-readiness.md)). No merge, tag or release without the owner's approval. Evidence-backed status lives in the [qualification ledger](qualification-ledger.md); item-level gaps in the [reconciliation ledger](reconciliation.md).

| Milestone | Scope | State |
|---|---|---|
| M0 | Audit, tool research, agent/runtime boundaries | Research decisions and reconciliation documented |
| M1 | Native-first agent workflow, tool discovery, direct/generate/replay/hybrid | Generate-and-execute and hybrid exercised in the dogfood; fresh-host activation NOT_RUN |
| M2 | FTD metadata, Azure point identity, privacy, approval, stale checks | Shared Steps, parameters, iterations and versioned metadata; live Azure NOT_RUN |
| M3 | Native runner evidence, generated automation, per-step receipts, failure diagnosis | Assertion-level Playwright evidence with an independent review; qualified locally on two synthetic apps |
| M4 | Reuse, isolation, regression, variant aggregation, partial resume | Journal, retries, maintenance planning; interrupted live run not dogfooded |
| M5 | API/mobile/IoT/load/manual/hybrid native tools | Web and API through Playwright, hybrid manual; mobile/IoT/devices procedures only |
| M6 | PBD/FTD/Assertiva/QE/Derivanta contracts, offline report, CI exports | Verified/claimed report, CTRF, FTD v2.6.0 and v2.7.0-candidate handoff, Assertiva 0.10.1/1.2.0; PBD/QE/Derivanta pending |
| M7 | Independent agent qualification, holdout, security and release | Held-out app, arms C/D/E, Windows and Linux, mutation testing; arms A/B/F, fresh-session activation and live Azure NOT_RUN |

Prioritize incorrect PASS prevention over feature count. Fix native failure evidence, assertion mapping, shared step resolution, parameter/variant accounting, per-step Azure publication, run recovery/idempotence, attachment redaction, assertion and variant completeness accounting before claiming enterprise readiness. Keep optional integrations thin. No broad adapter hierarchy unless a real use case demonstrates value.

## Ecosystem
PBD owns planning and backlog; FTD owns functional test design; QE Engineering owns broad quality model/audit; FTE executes approved tests; Assertiva independently challenges test quality; Derivanta governs engineering lifecycle. PBD handoff to FTD is context and seeds, not an authority. FTE consumes approved Azure or selected local cases, not the PBD backlog as an oracle. No mandatory installation of other skills. Feed results and evidence back through explicit versioned contracts; never edit upstream cases or backlog automatically.

## Qualification
See [protocol](../benchmarks/protocol.md). Use only synthetic public examples, no private customer source or credentials. All unexecuted claims remain NOT_RUN.

See [qualification ledger](qualification-ledger.md) for explicit exit criteria and open gaps.
