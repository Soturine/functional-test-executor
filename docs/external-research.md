# External research decisions (v0.2.0 candidate)

Date: 2026-12-06. The question for each reference is narrow: what should FTE **adopt, adapt, experiment with or reject**,
given that FTE executes approved Test Cases through the host agent and native tools, and that the runtime only
verifies identity, evidence integrity and publication?

## Basis

| Basis | Meaning |
|---|---|
| **V** | Verified this session from the official page or the repository API (license, last push, stars on 2026-12-06). |
| **E** | Exercised: used in a real run recorded in `qualification/results/`. |
| **K** | Prior familiarity with the project; **not** re-verified this session. Re-check before relying on a detail. |

No external product was installed except the pinned Playwright Test 1.64.0 used by the dogfood harness and
Assertiva 0.10.1 with Cosmic Ray 8.7.0 in a throwaway virtualenv outside the repository (see
[qualification ledger](qualification-ledger.md)). No LLM SDK, cloud account or hosted execution was added.

## Repository facts (V, `gh api`, 2026-12-06)

| Project | License | Last push | Note |
|---|---|---|---|
| microsoft/playwright | Apache-2.0 | 2026-12-06 | active |
| microsoft/playwright-mcp | Apache-2.0 | 2026-12-01 | active |
| test-zeus-ai/testzeus-hercules | Apache-2.0 | 2026-12-03 | active |
| web-infra-dev/midscene | MIT | 2026-12-04 | active |
| browser-use/browser-use | MIT | 2026-12-06 | active |
| browserbase/stagehand | MIT | 2026-12-05 | active |
| robotframework/robotframework | Apache-2.0 | 2026-12-06 | active |
| mobile-dev-inc/Maestro | Apache-2.0 | 2026-12-06 | active |
| appium/appium | Apache-2.0 | 2026-12-06 | active |
| schemathesis/schemathesis | MIT | 2026-12-06 | active |
| HypothesisWorks/hypothesis | NOASSERTION from the API (K: MPL-2.0) | 2026-12-06 | active |
| cypress-io/cypress | MIT | 2026-12-06 | active |
| pact-foundation/pact-python | MIT | 2026-12-03 | active |
| kiwitcms/Kiwi | GPL-2.0 | 2026-12-06 | copyleft: research only, copy nothing |
| bmad-code-org/bmad-method-test-architecture-enterprise | NOASSERTION | 2026-12-06 | license unclear: copy nothing |
| anthropics/skills | none detected at repo level | 2026-12-04 | per-skill licenses; read before reuse |
| ctrf-io/ctrf | MIT | 2026-11-21 | spec |

## Decisions

| Reference | Area | Decision | Basis | Rationale and boundary |
|---|---|---|---|---|
| Playwright Test runner | native execution, assertions | **ADOPT** | E | Real runner for every web dogfood run. FTE never re-implements it. |
| Playwright Reporter API (`onStepBegin/onStepEnd`, `TestStep.category`, `annotations`, `location`, `error`) | evidence capture | **ADOPT** | V, E | Documented categories `expect`, `fixture`, `hook`, `pw:api`, `test.step`, `test.attach`; `annotations` since 1.51. FTE ships `scripts/playwright/fte-evidence-reporter.cjs`, a thin reporter that records these events. It is the only way to tell an executed `expect` from a step title. |
| Playwright JSON reporter | runner result | **ADOPT** (kept) | E | Still read for legacy v1 bindings; never sufficient for PASS/FAIL. |
| Playwright Trace Viewer / traces | evidence | **ADAPT** | K | A trace is valuable human evidence. FTE treats it as an artifact with a digest. It does not parse traces for verdicts. |
| Playwright Test Agents (planner, generator, healer) | generation, healing | **ADAPT** | V | The planner writes a Markdown plan from exploring the app, which would compete with the approved Test Case, so FTE must not use a planner output as the oracle. The generator is acceptable for drafting code from the approved case. The healer "automatically repairs failing tests" and may emit "a skipped test if the healer believes that functionality is broken". A healed or skipped test is therefore re-reviewed against the case: a skip shows up as a `skip` annotation and blocks PASS (`STEP_SKIPPED`), and a heal changes `automation_sha256`, which invalidates the prior review. |
| Playwright MCP / CLI | discovery, locators | **ADOPT** as host tool | K | Used by the agent directly. Not wrapped. |
| Anthropic skills (`webapp-testing`, skill-creator) and the Agent Skills spec | packaging | **ADAPT** | K | SKILL.md frontmatter and progressive disclosure already follow the spec shape. No dependency. |
| TestZeus Hercules | agentic multi-surface execution | **EXPERIMENT** | K | Gherkin-first agent with its own LLM runtime. That would become a second interpreter of the case. Possible future arm F, with a matched model and budget. Not run. |
| Midscene.js | visual actions and assertions | **EXPERIMENT** | K | Vision-based assertions are probabilistic. Acceptable only as a disclosed observation, never as the sole evidence for PASS. |
| Browser Use | agent browser control | **REJECT** as an FTE dependency | K | Requires a model provider. Duplicates host-agent capability. |
| Stagehand | semantic browser actions | **REJECT** as a dependency; **EXPERIMENT** as a host tool | K | Its `act`/`extract`/`observe` calls are model-backed. A locator found by it is fine, but an assertion it evaluates is not native evidence. |
| Cypress | existing suites | **ADAPT** (replay only) | K | Reuse existing project suites. An evidence adapter is deferred until a real project needs it. |
| Robot Framework | keyword suites | **ADAPT** (replay only) | K | Its `output.xml` has keyword-level status. Same deferral. |
| Maestro, Appium | mobile | **EXPERIMENT** | K | No device or emulator in this environment, so mobile stays NOT_RUN. Fake device events are not physical qualification. |
| Schemathesis, Hypothesis | property/API exploration | **REJECT** for verdicts; **ADAPT** for exploration | K | Generated scenarios are not approved Test Cases. Findings go to FTD/human review as discrepancies, not as PASS/FAIL. |
| Pact | contract evidence | **EXPERIMENT** | K | A verified provider contract can be supporting evidence for an integration step, not a substitute for the step. |
| Kiwi TCMS | test management model | **REJECT** code reuse (GPL-2.0) | V | Studied only for run/execution separation. Nothing copied. |
| Azure DevOps Test REST API | publication | **ADOPT** | K (mocked E) | Runs, results, attachments, points and shared steps/parameters. Read-back reconciliation (`list_runs`, `list_run_results`, `list_result_attachments`) is implemented against a REST double only. **No live Azure call was made.** |
| BMAD Test Architect | QE workflow | **REJECT** as a dependency | V | License unclear at repo level. Its risk-based review ideas already live in the QE lessons (PR #1). |
| CTRF 0.3.0 | machine-readable report | **ADOPT** | V | Five statuses `passed`/`failed`/`skipped`/`pending`/`other`; `rawStatus` keeps the original; `extra` is the only extension point. FTE exports INCONCLUSIVE/BLOCKED/ERROR as `other` with `rawStatus`, and never as `passed`. |
| JUnit XML | CI report | **REJECT** for now | — | It has no INCONCLUSIVE status, so an export would either lose the status or misreport it. CTRF covers the need. |
| TestSprite and other commercial agents | managed execution | **NOT_RUN** | — | Needs an account and external data transfer. Not authorized. |
| Assertiva 0.10.1 | test-suite challenge | **ADOPT** as an independent auditor | E | Used on FTE itself. Findings and tool limitations are in the [ledger](qualification-ledger.md). |

## Cross-cutting conclusions

1. **Runner green ≠ functional PASS.** This is confirmed on our own corpus: the native runner was green on all 9
   defective-automation controls running against faulty builds. Every agentic tool above that reports "test passed"
   is a runner-level claim until its assertions are bound to the written expected results.
2. **Healing is an oracle risk.** Any healer (Playwright's included) can make a test pass by changing what it checks.
   FTE binds the review to `automation_sha256`, so a healed file always needs a fresh review.
3. **Interception is invisible to the runner.** `page.route`/`fulfill` produce no step events (verified on
   Playwright 1.64.0). FTE detects them by scanning the bound sources, and the reviewer must accept or reject them.
4. **No second interpreter.** Tools that embed their own LLM interpretation of a case (Hercules, Browser Use,
   Stagehand `act`) would compete with the host agent's reading of the approved case. They stay optional host
   tools or comparison arms.
