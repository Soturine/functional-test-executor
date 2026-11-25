# Functional Test Executor (FTE)

Agent-led, native-first, tool-native, adaptive and evidence-grounded functional test execution.

**Development candidate 0.2.0-dev — not a qualified release.** FTE reads approved Test Cases, helps the host agent execute them with native tools, generate reusable automation when useful, and verifies execution evidence for publication. No custom browser or semantic keyword engine; no mandatory LLM SDK or cloud service.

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

Both commands are GET-only. Omit suite ID to fetch the whole plan. Offline inspect accepts --raw. Optional --ftd-package is an audit comparison only. Readiness is structural; the agent determines executability.

For real runner import see [execution contract](references/execution-contract.md). Publication is separate, requires explicit --approve --approved-digest SHA256 and strict evidence checks; --dry-run is local. No silent fan-out to multiple Test Points. Live publication has not been qualified.

## Implemented versus planned

Implemented candidate: Azure fetch/normalize, FTD metadata parsing, structural diagnostics, native Playwright JSON import with explicit mappings, point/revision checks, confined attachments, publication approval and receipt. Native runner success is not functional PASS. Local HTML/Markdown/JSON report available via the report command. Assertion-level proof, native failure diagnosis, manual/other engine verdicts, full per-step evidence, variants, recovery and independent agent qualification remain open. Historical CI is not evidence of this candidate's effectiveness.

## Documentation

[Docs](docs/README.md) · [Agent/runtime boundaries](docs/agent-runtime-boundaries.md) · [Tools](references/tools.md) · [Roadmap](docs/roadmap.md) · [Qualification](benchmarks/protocol.md)

FTE interoperates with [FTD](https://github.com/Soturine/functional-test-designer), [PBD](https://github.com/Soturine/product-backlog-designer), [Assertiva](https://github.com/Soturine/Assertiva), [QE Engineering](https://github.com/Soturine/qe-engineering-skill) and [Derivanta](https://github.com/Soturine/derivanta) via explicit artifacts, not mandatory dependencies. No private project information belongs in this repository.
