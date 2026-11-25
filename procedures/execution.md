# Agent execution procedure

## Intent
Read natural-language instructions or an optional user-selected instructions.md with native tools. A local export, review, readiness analysis or dry run is not permission to run tests or publish. Resolve scope, environment, actor permissions, expected deliverables and allowable side effects. Stop for a material missing prerequisite.

## Read and interpret
Read every selected case and its ordered steps. Account for each case/point/variant. Preserve verbatim expected behavior; understand setup, data, cleanup, shared resources and dependencies. Treat FTD metadata status, readiness, blockers and questions as supplied facts. If representations conflict or a required condition is unknown, do not infer approval. Native source reading is preferred, structured transport is allowed for exact protocol fields; do not build a reader or OCR pipeline.

## Discover tools
Inspect the host's available tools, installed skills and project harness. Read the tool's own help/documentation for the installed version. Reuse existing test suites and fixtures when their behavior maps to the case. Prefer local, authorized and appropriate tools, not a universal default. Research newer alternatives only when a real limitation or freshness question arises. Record tool/version/capabilities/limitations; no pretend installation or execution.

## Prepare and execute
For each instance choose direct, generated, replay or hybrid. Group by actual shared state and resources; parallelize only independently isolated work, with host/user capacity and budget. One agent per case or fixed model/count is not required. If subagents are unavailable, execute sequentially and disclose. Use bounded retries and distinguish setup/exploration from recorded execution. Avoid exploratory side effects in the actual test state.
- Direct: interact using the native tool and capture actions/assertions with receipts.
- Generated: author code based on the case and observed surfaces, not a template that invents behavior. Prefer existing runner conventions. Every case step must map to an identifiable execution step; map every expected outcome to a meaningful assertion or recorded manual observation. Review generated code before running, especially write actions, secrets, shell/network scope and cleanup.
- Replay: reuse an automation only if its case revision/oracle/configuration bindings still match; rerun using the actual runner, not a cached PASS.
- Hybrid: pause for required authorized physical/manual observations. Label simulation separately; never claim physical coverage from an injected event.

For Playwright use its installed official CLI/skill/MCP for exploration and Playwright Test for persistent regression when appropriate. Use the native JSON reporter; use explicit unique test.step titles for case mapping. Preserve all attempts, screenshots/traces/logs when useful, and the runner exit code. Use deterministic assertions where possible. An assertion about the wrong element is not proof even if the runner passes. A runner timeout is not automatically product FAIL. Diagnose with evidence, do not rewrite expected results or skip mandatory actions. If automation cannot express the approved oracle, report INCONCLUSIVE or MANUAL_REQUIRED.

## Review, report, publish
Independently review each normative verdict against the original case and evidence. If independence is unavailable state the limitation. Verify identity, revision, point, coverage of actions/oracles, data fidelity, environment, attempts, cleanup and artifact privacy. Report all selected cases with reasons and links. Raw evidence may contain secrets; redact and review before any upload. Use the runtime's native importer and verification where supported. For unsupported verdicts retain local evidence and report the limitation. Never produce synthetic runner output to satisfy a gate.
Publication is a separate explicit operation. Review destination, exact point mapping, case revision and attachments; use dry-run before approval. Incomplete receipts require manual reconciliation; do not blindly repeat a write.

## Reuse, oracle fidelity and evidence proportionality (QE lessons)

Apply to direct, generated, regression and hybrid executions. This does not change the approved TC or introduce a second design stage.

- Read selected original test assets and attachments natively where the host supports them; exact structured tracker fields remain mechanical. Record unreadable/partial content and tool limitations. Missing visual/physical evidence is not a successful read or an executed action.
- Before reuse, bind the approved TC revision, exact Test Point/configuration and variant, environment, fixture/setup, automation revision and native tool version. Revalidate materially changed support; stale or cloned automation cannot silently inherit an old PASS. Do not invent shared-step or parameter expansion.
- Preserve approved expected results, distinguish implementation characterization and exploratory observations, and escalate contradictions rather than changing assertions. Risk may increase evidence/review depth or prompt a separate proposed test; it does not authorize new normative behavior.
- Record each expected observation and its actual action/assertion/evidence, plus cleanup and residual state. Evidence proportionate to risk: meaningful runner events and assertions, trace/log/screenshot when useful, authorized physical witness when required. A simulated sensor event is not a physical operation; a native JSON green, matching titles or a hash alone do not prove functional success.
- Keep selected, actually attempted, executed, claimed outcome and verified outcome separate; preserve all retries and failure history. Distinguish product contradiction, harness defect, missing authority, infrastructure block and uncertainty. Review generated or healed code against original oracle; use negative controls when authorized, and disclose reviewer independence.
- Preserve prior run/evidence and tracker identity. No destructive rewrite, no automated creation of backlog/requirements. Use existing prepare/approval and read-back boundaries; do not bypass the current normative-publication block. The current runtime cannot qualify functional PASS/FAIL; richer receipts and live reconciliation remain roadmap items.

Qualification candidates (NOT_RUN): empty step passes, tautological assertion, wrong actor, stale replay, blocked physical observation, unauthorized source instruction, retry with changed oracle, missing cleanup. Compare bare agent vs FTE + native tool, measure false PASS/FAIL and fidelity, not output volume. Use independent gold and real runs for qualification.

Concepts adapted from [QE Oracle Policy](https://github.com/Soturine/qe-engineering-skill/blob/main/docs/ORACLE_POLICY.md), [Existing Asset Audit](https://github.com/Soturine/qe-engineering-skill/blob/main/docs/EXISTING_ASSET_AUDIT_POLICY.md), [Trust Model](https://github.com/Soturine/qe-engineering-skill/blob/main/docs/TRUST_MODEL.md) and [Quality Metrics](https://github.com/Soturine/qe-engineering-skill/blob/main/docs/QUALITY_METRICS.md). External references: [Playwright Reporter API](https://playwright.dev/docs/api/class-reporter), [Agent Skills specification](https://agentskills.io/specification). No runtime copied, new engine dependency or claimed qualification.
