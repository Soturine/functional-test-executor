# Roadmap

**Current release: [v0.2.0](https://github.com/Soturine/functional-test-executor/releases/tag/v0.2.0)** — qualified for local functional execution; normative PASS/FAIL publication stays disabled ([release readiness](release-readiness.md)).

This roadmap describes proposed priorities, not a promise of dates or completed features. Versions may be combined, reordered or deferred based on evidence and actual use. Evidence-backed status lives in the [qualification ledger](qualification-ledger.md); item-level gaps in the [reconciliation ledger](reconciliation.md). No merge, tag or release without the owner's approval.

## Release trajectory

| Version | Scope | Exit evidence |
| --- | --- | --- |
| **v0.2.0 — released** | Local functional execution, Playwright assertion evidence, FTD v2.6.0/v2.7.0 compatibility, reports and safe publication preparation | Existing release and qualification records; live Azure remains NOT_RUN |
| **v0.2.1 — proposed** | Public distribution and developer experience: license, approachable EN/PT-BR README, repository discoverability, installation, natural-language activation, targeted real-use fixes | Privacy and licensing review before visibility change; clean installation, fresh-session activation and non-trigger/coexistence checks, preserved v0.2.0 regression baseline |
| **v0.3.0 integration candidate — in progress** | FTD v2.9 consumption (selection, plan, checks, variant rows, project context, observations), journey/actor evidence (JF-01/02), tool inventory, first qualified API path | [Implementation ledger](implementation-ledger.md); not released. Live Azure items below remain pending. |
| **v0.3.x/0.4.0 — proposed** | Azure DevOps live qualification: authorized sandbox fetch, Shared Steps/Parameters, exact Test Points, configuration/iteration outcomes, evidence attachments, per-step results and recovery | Explicit approval, live read-back, correct target/revision and result mapping, no duplicate or unexecuted writes, redaction, interrupted operations and separate authorization before enabling normative publication |
| **v0.4.0 — proposed** | Multimodal execution: expand qualified API, CLI and database checks; explore mobile (Maestro/Appium), load (k6/JMeter), desktop and IoT/simulators where useful | Real native-tool runs with correct and faulty controls; evidence and oracle fidelity per supported modality; physical vs simulated evidence separate; unavailable tools remain NOT_RUN |
| **v0.5.0 — proposed** | Safe reusable automation, fixture lifecycle, replay, live interruption recovery, selective regression and locator-only self-healing | Actual interrupted/retried runs, residual-state checks, replay invalidation on revision/build/config changes, healed automation on good and faulty builds without changing expected outcomes |
| **v0.6.0 — proposed** | Optional ecosystem interoperability: integrated FTD execution and maintenance dogfood, Assertiva audit, PBD/QE feedback, Derivanta artifact exchange | Versioned contracts, synthetic cross-skill round-trips, independently runnable skills, no silent changes to upstream cases or requirements |
| **v1.0.0 — proposed** | Stable supported contracts, independent qualification, security and documented compatibility | Frozen baselines, held-out and adversarial evaluation, competent unassisted-agent and native-runner comparisons, independent human or different-model review, platform regression and release audit |

The documentation and license changes for public distribution are preparation only; they do not mean v0.2.1 is released or that the repository has become public.

## Priorities and non-regression

- First protect identity, assertions, functional outcomes and privacy; then expand supported tools.
- Preserve the v0.2.0 evidence contract, FTD compatibility, local independence, Windows/Linux support, and the historical Shelfwise/Appointly results.
- A successful native runner alone is never a functional PASS. Do not remove assertions or change approved oracles to heal a test.
- Keep `NORMATIVE_PUBLICATION_ENABLED = False` until authorized live Azure qualification and separate approval; mock tests are not live qualification.
- Prefer native tools and thin optional adapters. No mandatory paid service, cloud account, fixed model, or framework.
- Reproduce defects with authorized synthetic/public fixtures, add red/green regressions, and compare quality, not just test counts.
- Keep real observations, simulated evidence, claims and NOT_RUN separate. Reviewers from the same model family have a documented independence limitation.
- Before making the repository public, review the full history, third-party license obligations and release assets for confidential material. License addition is not a visibility change.

## Existing M0–M7 milestones

| Milestone | Scope | State |
|---|---|---|
| M0 | Audit, tool research, agent/runtime boundaries | Research decisions and reconciliation documented |
| M1 | Native-first agent workflow, tool discovery, direct/generate/replay/hybrid | Generate-and-execute and hybrid exercised in the dogfood; fresh-host activation NOT_RUN |
| M2 | FTD metadata, Azure point identity, privacy, approval, stale checks | Shared Steps, parameters, iterations and versioned metadata; live Azure NOT_RUN |
| M3 | Native runner evidence, generated automation, per-step receipts, failure diagnosis | Assertion-level Playwright evidence with an independent review; qualified locally on two synthetic apps |
| M4 | Reuse, isolation, regression, variant aggregation, partial resume | Journal, retries, maintenance planning; interrupted live run not dogfooded |
| M5 | API/mobile/IoT/load/manual/hybrid native tools | Web and API through Playwright, hybrid manual; mobile/IoT/devices procedures only |
| M6 | PBD/FTD/Assertiva/QE/Derivanta contracts, offline report, CI exports | Verified/claimed report, CTRF, FTD v2.6.0 and v2.7.0 release-tag handoff, Assertiva 0.10.1/1.2.0; PBD → FTD → FTE → feedback on one synthetic project ([record](../qualification/interop/ferramentoteca/README.md)); QE/Derivanta pending |
| M7 | Independent agent qualification, holdout, security and release | Held-out app, arms C/D/E, Windows and Linux, mutation testing; arms A/B/F, fresh-session activation and live Azure NOT_RUN |

Prioritize incorrect PASS prevention over feature count. Fix native failure evidence, assertion mapping, shared step resolution, parameter/variant accounting, per-step Azure publication, run recovery/idempotence, attachment redaction, assertion and variant completeness accounting before claiming enterprise readiness. Keep optional integrations thin. No broad adapter hierarchy unless a real use case demonstrates value.

## Ecosystem
PBD owns planning and backlog; FTD owns functional test design; QE Engineering owns broad quality model/audit; FTE executes approved tests; Assertiva independently challenges test quality; Derivanta governs engineering lifecycle. PBD handoff to FTD is context and seeds, not an authority. FTE consumes approved Azure or selected local cases, not the PBD backlog as an oracle. No mandatory installation of other skills. Feed results and evidence back through explicit versioned contracts; never edit upstream cases or backlog automatically.

## Qualification
See [protocol](../benchmarks/protocol.md). Use only synthetic public examples, no private customer source or credentials. All unexecuted claims remain NOT_RUN.

See [qualification ledger](qualification-ledger.md) for explicit exit criteria and open gaps.

## Cross-tool journey qualification (proposed)

See [journey fidelity and effective handoff qualification](history/journey-effective-handoff-qualification.md). Reconcile JF-01–07 with existing qualification/reconciliation entries; NOT_RUN, no live publication authorization.
