# Functional Test Executor (FTE)

Agent-led, native-first, tool-native, adaptive and evidence-grounded functional test execution.

**Version 0.2.0 — qualified for local execution.** Normative PASS/FAIL publication to Azure stays blocked until a live, authorized qualification; see [release readiness](docs/release-readiness.md). FTE reads approved Test Cases, helps the host agent execute them with native tools, generate reusable automation when useful, and verifies execution evidence for publication. No custom browser or semantic keyword engine; no mandatory LLM SDK or cloud service.

```text
Approved cases → agent interprets → discover native tools
→ direct / generate & execute / replay / hybrid
→ native evidence → verify → local report → approved publication
```

The Test Case is the execution oracle. The agent owns comprehension, tool selection, automation authoring and diagnosis. Runtime owns protocol, identity, structural validation, evidence integrity and transport. Read [SKILL.md](SKILL.md) for the agent entrypoint.

## Quick start

Ask your agent in natural language: "Read the selected Test Plan, analyze readiness, execute the approved cases using suitable local tools, and collect evidence. Do not publish yet." Or request export-only; no execution is implied by export.

Python 3.11+, Azure CLI or PAT/Bearer environment variable; optional azure-identity for interactive sign-in. Copy config.example.json to fte.config.json outside version control.

```sh
python scripts/fte.py fetch --config fte.config.json --plan-id 12
python scripts/fte.py inspect --config fte.config.json --plan-id 12 --out .fte/inspection
```

Both commands are GET-only. Omit suite ID to fetch the whole plan. Offline inspect accepts --raw. Optional --ftd-package is an audit comparison only. An FTD v2.7.0 execution handoff can be checked and joined offline: `python scripts/fte.py handoff --handoff handoff.json [--cases cases.json] --out plan.json`; it never makes a case runnable by itself. Readiness is structural; the agent determines executability.

For real runner import see [execution contract](references/execution-contract.md). Publication is separate, requires explicit --approve --approved-digest SHA256 and strict evidence checks; --dry-run is local. No silent fan-out to multiple Test Points. Live publication has not been qualified.

## Implemented versus planned

Implemented in this candidate:

- Azure fetch and normalization, with Shared Steps, Shared Parameters and per-iteration identity.
- Versioned FTD metadata.
- Point and revision checks.
- Assertion-level Playwright evidence: an FTE reporter plus an independent, digest-bound semantic review.
- Earliest-failure diagnosis.
- A resumable execution journal.
- Re-execution planning after case maintenance.
- Publication reconciliation by read-back.
- Local reports that separate verified results from claimed ones, plus CTRF export.

Native runner success alone is never functional PASS.

Qualified locally:

- Shelfwise dogfood: 36/36 instances matched frozen gold, 0 critical false PASS, 0 false FAIL. Every one of the 9 defective-automation controls ran green on the native runner and was kept off PASS.
- Held-out Appointly app: 6/6 instances matched, run without runtime changes.
- Baselines on the same corpus: v0.1.0 had 10 critical false PASS out of 36; the candidate had none.
- Suite on Windows 10 and Linux (Python 3.11, 3.12); mutation testing of the decision module.
- FTD v2.6.0 metadata and the FTD v2.7.0 candidate execution handoff.

Not qualified:

- Live Azure. Functional PASS/FAIL publication stays blocked.
- Mobile and physical devices.
- Fresh-host skill activation and unassisted-agent baselines.

See the [qualification ledger](docs/qualification-ledger.md).

## Documentation

[Docs](docs/README.md) · [Agent/runtime boundaries](docs/agent-runtime-boundaries.md) · [Contract](references/execution-contract.md) · [Tools](references/tools.md) · [Roadmap](docs/roadmap.md) · [Qualification ledger](docs/qualification-ledger.md) · [Release readiness](docs/release-readiness.md) · [Release notes](docs/release-notes-0.2.0.md)

FTE interoperates with [FTD](https://github.com/Soturine/functional-test-designer), [PBD](https://github.com/Soturine/product-backlog-designer), [Assertiva](https://github.com/Soturine/Assertiva), [QE Engineering](https://github.com/Soturine/qe-engineering-skill) and [Derivanta](https://github.com/Soturine/derivanta) via explicit artifacts, not mandatory dependencies. No private project information belongs in this repository.
