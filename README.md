# Functional Test Executor (FTE)

**A green check is not proof.** FTE runs your approved tests with the AI agent you already use, and only confirms a result when the saved evidence proves it and a separate review agrees.

### [Visit the site](https://soturine.github.io/functional-test-executor/) · [Open a real report](https://soturine.github.io/functional-test-executor/example/report.html) · [Português](README.pt-BR.md)

[![A test only checks that Save was clicked: the automation tool says passed, FTE says not confirmed. Then it checks the book itself and the problem appears. The real report opens on a confirmed problem](docs/images/demo.gif)](https://soturine.github.io/functional-test-executor/)

![version 0.3.0](https://img.shields.io/badge/version-0.3.0-7a2e6e) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-7a2e6e) ![license Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-7a2e6e) [![CI](https://github.com/Soturine/functional-test-executor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Soturine/functional-test-executor/actions/workflows/ci.yml)

[Getting started](#getting-started) · [Roadmap](docs/roadmap.md) · [Documentation](docs/README.md) · [Release notes](docs/release-notes-0.3.0.md)

## In plain words

An automated test follows a script. If the script never looks at the thing that matters, it turns green anyway. FTE asks for more before it says "passed":

- **Every expected result needs its own check.** A step nobody looked at is reported.
- **The one who runs is not the one who approves.** A second reviewer reads the evidence.
- **It says when it does not know.** Not confirmed, blocked and waiting for a person are real answers.
- **The report says what to do next,** in plain language, in a file that opens offline.

| The report, first screen (design of the next version) | The site, dark theme |
|---|---|
| ![Report: 11 of 13 tests ran, 1 confirmed problem in the product](docs/images/report-summary.png) | ![Site in dark theme and Portuguese](docs/images/site-dark.png) |

## What is FTE?

Functional Test Executor is an **AI agent skill for functional QA, test automation and regression testing**. Give your coding agent approved test cases, and it helps turn them into real actions, meaningful assertions and evidence-backed test reports.

FTE works with local test cases, [Functional Test Designer (FTD)](https://github.com/Soturine/functional-test-designer) handoffs and Azure DevOps Test Plans. It uses existing tools such as Playwright instead of reinventing a browser or an AI engine.

Built for QA engineers, SDETs, software developers and teams that want AI-assisted testing without blindly trusting an AI-generated result.

> **Current release:** v0.3.0 is qualified for local execution on synthetic applications. Live Azure DevOps fetching and publication are not qualified; functional PASS/FAIL publication is deliberately disabled. Mobile, IoT and other engines are future work.

## Why FTE?

Imagine a test case that says a saved record must remain visible after reloading the page. An automation that only checks whether the Save button was clicked may pass in Playwright — even if the record was never saved.

FTE requires the expected observation to be linked to an executed assertion, checks the evidence and uses a separate semantic review. A green native runner is not automatically a functional PASS.

| Without an execution contract | With FTE |
| --- | --- |
| A passing script may miss the real requirement | Written expected results are mapped to executed assertions |
| A missing feature can look like a successful negative test | Missing evidence, setup or capabilities are surfaced instead of guessed |
| Results can be confused across configurations | Exact case revisions, iterations and Test Points are tracked |
| Retries can obscure earlier failures | Attempts and historical results remain visible |
| A runner error can look like a product defect | Diagnosis separates product failure, harness error and blockers |

## How it works

```mermaid
flowchart TD
    A["Approved local Test Cases"] --> C["FTE: interpret and assess readiness"]
    B["Azure DevOps Test Plans"] --> C
    F["FTD execution handoff"] --> C
    C --> D["Agent selects native tools"]
    D --> E["Execute actions and assertions"]
    E --> G["Evidence integrity + separate semantic review"]
    G --> H["Local verified results and reports"]
    H -. "Future: authorized live qualification" .-> I["Azure functional result publication"]
```

The agent handles interpretation, tool selection and automation. The Python runtime enforces identity, integrity, evidence contracts, reporting and approval boundaries.

## What you can do today

- Analyze approved test cases and identify missing fixtures, permissions and blockers.
- Generate and run Playwright automation, with assertion-level evidence and separate review.
- Read FTD handoffs (v2.7.0 to v2.10.0) and v2.6.0 metadata, including blocking questions, execution order, variants and ADR lineage.
- Handle Shared Steps, Shared Parameters, iterations and exact Test Point identities.
- Track retries, plan safe case-level restarts and select cases for re-execution after maintenance.
- Produce local HTML, Markdown, JSON and CTRF reports with verified versus claimed results.
- Prepare publication and validate recovery against a simulated Azure REST API.

No mandatory LLM SDK, cloud account, paid testing service or installation of other skills.

## Getting started

Requirements: Git, Python 3.11+ and an AI coding agent supporting local Agent Skills. For web execution, use an authorized test environment and a working Playwright installation (Node.js and browsers as required by your project). Azure read access is optional.

### 1. Install in Claude Code

From the **project you want to test**, clone the skill into the project-local skills directory:

```bash
git clone https://github.com/Soturine/functional-test-executor.git .claude/skills/functional-test-executor
python .claude/skills/functional-test-executor/scripts/fte.py --version
```

For other coding agents, use their documented local skill directory and preserve the entire repository structure. The skill entrypoint is [SKILL.md](SKILL.md). Installation and offline commands have been checked; automatic activation in a fresh host remains unqualified. No claim of compatibility with every agent host.

### 2. Ask your agent

Try a natural-language request, explicitly naming the skill if your host does not select it:

```text
Use Functional Test Executor to read the approved checkout test cases.
Assess readiness and run the eligible cases against my local test environment
using Playwright. Verify every expected result, keep the evidence and generate
a report. Do not publish anything to Azure.
```

Or, with FTD:

```text
Inspect this FTD execution handoff. Identify blocked and eligible cases,
preserve their exact expected results and plan the local execution.
Do not run or publish anything yet.
```

FTE does not invent missing requirements or modify approved expected results. An inspection-only request does not execute tests.

You do not pick modes or profiles. The agent plans with one command, then follows the brief. The brief lists every
decision, the tools found, any qualified automation to reuse, the lanes, the resume state and what needs you:

```bash
python .claude/skills/functional-test-executor/scripts/fte.py plan --handoff handoff.json   # or --cases cases.json
# ... the agent executes, an independent reviewer writes review.json ...
python .claude/skills/functional-test-executor/scripts/fte.py finish --run .fte/runs/r1 --cases .fte/cases.json
```

### 3. Optional: inspect Azure or an FTD handoff

The following commands run from the skill repository directory. Copy [config.example.json](config.example.json) to a private `fte.config.json`, configure your authorized Azure organization/project, and authenticate with Azure CLI or an appropriate environment variable. Never commit credentials.

```bash
python scripts/fte.py fetch --config fte.config.json --plan-id 12
python scripts/fte.py inspect --config fte.config.json --plan-id 12 --out .fte/inspection
python scripts/fte.py handoff --handoff handoff.json --out plan.json
python scripts/fte.py doctor --cwd path/to/project      # read-only tool inventory, never installs
```

All other commands are optional building blocks and overrides: see the [CLI reference](references/cli.md).

Fetch and inspect are read-only; live Azure access remains unqualified. An offline handoff check is a readiness plan, not proof of executability. For native runner setup and result import, see the [execution guide](procedures/execution.md) and [execution contract](references/execution-contract.md).

## Tested, not just promised

| Qualification evidence | Recorded result |
| --- | --- |
| Linux, Python 3.11 (CI) | 343 tests passed |
| Windows 10, Python 3.11 and 3.12 | 342 passed, 1 environment-related skip |
| Shelfwise synthetic library app | 36/36 instances matched frozen gold; 0 critical false PASS and 0 false FAIL |
| Appointly held-out booking app | 6/6 instances matched |
| Defective automation controls | 9/9 kept off PASS despite green native runner results |
| Tallyhouse synthetic API (2026-12-18) | 13/13 matched frozen gold; status-only automation stayed off PASS on a build where cancel returned 200 and changed nothing |

The web dogfoods were performed on December 6, 2026; the candidate was developed on Shelfwise, and the held-out app is the less biased check. The reviewer was a separate subagent from the same model family. These results are scoped evidence, not universal guarantees. See the [qualification ledger](docs/qualification-ledger.md), [release readiness](docs/release-readiness.md) and [recorded results](qualification/results/).

## Roadmap

| Version | Focus |
| --- | --- |
| v0.2.0 — released | Evidence-backed local functional execution |
| **v0.3.0 — released** | One command to plan, one to finish; API; safe recovery; reuse of reviewed automation; a report for everyone |
| v0.4.0 — proposed | Authorized live Azure DevOps qualification; additional native execution modalities |
| v0.5.0 — proposed | Safe automation reuse, recovery and healing |
| v0.6.0 — proposed | Optional ecosystem interoperability |
| v1.0.0 — proposed | Stable contracts and independent qualification |

[Full roadmap, milestone status and release gates →](docs/roadmap.md)

## Part of a quality engineering ecosystem

| Project | Role |
| --- | --- |
| [Functional Test Designer](https://github.com/Soturine/functional-test-designer) | Designs and maintains functional test cases |
| **Functional Test Executor** | Executes approved cases and verifies evidence |
| [Assertiva](https://github.com/Soturine/Assertiva) | Audits test effectiveness |
| [Product Backlog Designer](https://github.com/Soturine/product-backlog-designer) | Structures requirements and backlog |
| [QE Engineering](https://github.com/Soturine/qe-engineering-skill) | Broader quality engineering practices |

All integrations are optional; FTD compatibility is tested, while other cross-skill exchanges have their own qualification status.

## Documentation and contributions

- [Documentation index](docs/README.md) and [agent/runtime boundaries](docs/agent-runtime-boundaries.md)
- [Skill instructions](SKILL.md), [native tools](references/tools.md), [report semantics](references/reporting.md)
- [FTD compatibility](references/ftd-compatibility.md), [security](docs/security.md), [changelog](CHANGELOG.md)

Feedback, bug reports and pull requests are welcome. Reproduce issues with synthetic or authorized public inputs, include the version and relevant sanitized evidence, and preserve functional oracles and publication safeguards. Never attach private project files, tokens, customer data or raw sensitive logs.

Run the local suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

## License

[Apache License 2.0](LICENSE). See the license for its permissions, conditions and limitations. Third-party tools retain their respective licenses.

Created and maintained by [Soturine](https://github.com/Soturine).
