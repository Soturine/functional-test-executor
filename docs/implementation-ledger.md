# Implementation ledger — v0.3.0 integration (2026-12-18)

The single ledger for the work that followed v0.2.0. It reconciles PR #4 (JF-01–07, FTE-S1/S2), PR #5 (FTE-API-01–08,
Q1–Q9), the FTD v2.9.0 candidate (PR #8 snapshot `d39ce14`) and the directive of 2026-12-18. The older
[reconciliation ledger](reconciliation.md) stays the record for v0.2.0. Status vocabulary:

- **QUALIFIED**: implemented and exercised against real output or a real run, with a recorded result.
- **IMPLEMENTED**: code and deterministic tests; no real-run qualification yet.
- **PARTIAL**: part of the acceptance criterion is met; the rest is named.
- **BLOCKED**: needs something outside this repository (authorization, an install, infrastructure).
- **NOT_RUN**: not attempted in this round.
- **NOT_APPLICABLE**: outside FTE's responsibility.

Owner is the role that must act next. "Maintainer" is the FTE maintainer; "owner" is the repository owner.

## Branches and PRs (CP0)

| Ref | State on 2026-12-18 | Disposition |
|---|---|---|
| `main`, `develop` | both `da54f21` (v0.2.0 + onboarding docs). Baseline: 210 tests, 1 skip, Python 3.11.18 and 3.12.10 on Windows | Base of `feat/v0.3.0-execution-integration` |
| PR #4 `docs/journey-and-effective-handoff-assurance` (`3c58c3d`, base develop) | Docs only, open | Merged into the integration branch (merge commit), kept in `docs/history/` |
| PR #5 `docs/api-engineering-integration-20261211` (`1d307e1`, base main = develop) | Docs only, draft | Merged into the integration branch (merge commit), kept in `docs/history/` |
| `docs/adaptive-assurance-research-20261207` (`d297f27`, no PR) | One research note | Merged, moved unedited to `docs/history/` |
| PR #1, PR #2 | Closed; content already in develop (v0.2.0 reconciliation) | No action |
| `docs/maintenance-integrity-followup`, `feat/v0.2.0-qualification` | Fully contained in develop | Obsolete; the owner may delete them |

PRs #4 and #5 are left open for the owner to close as superseded by the integration PR. Nothing was merged to `main` or `develop`.

## P0/P1 journey and recovery (PR #4)

| ID | Acceptance (short) | Status | Evidence / remaining |
|---|---|---|---|
| JF-01 | A direct route must not pass for a case whose journey requires the UI path; an explicitly allowed route may | **PARTIAL** | Playwright 1.64 reports generic action titles (`Navigate`, `Click`, `GET`), with no URL or target (seen on real Shelfwise runs). So the runtime records the native actions per step, marks `STEP_NAVIGATES` (non-blocking) and shows the actions in the review template. The reviewer judges the route (`tests/test_journey_context.py`). Remaining: a real-run control where a shortcut replaces a required menu, with an independent review (two-shell library app from the proposal); NOT_RUN. |
| JF-02 | Bind actor, environment, configuration, build, revision, attempt; unknown is not confirmed | **QUALIFIED (API)** | Bindings may declare `actor` (one or several). It must be observed through `fte:actor`, else `ACTOR_NOT_OBSERVED`/`WRONG_ACTOR`. Each instance records declared vs observed actor, build, target, browser/channel, runner versions and attempts; unobserved is `UNKNOWN`. A real Q1 run found and fixed the multi-actor rule. Deployment identity beyond the `fte:build` annotation stays the automation's responsibility. |
| JF-03 | Invalidate automation and bindings when case, oracle, flow or state changes | **PARTIAL** | Existing: case digest, `automation_sha256`, review staleness, `plan-reexecution`, FTD lineage. New: handoff/context binding refuses a context of another suite version (`CONTEXT_FOR_ANOTHER_SUITE_VERSION`). Remaining: a binding does not yet carry the FTD `definition_digest` for joining results of handoff-only (non-Azure) runs. |
| JF-04 | Actionable readiness: fixtures, setup/reset, blockers, human actions | **IMPLEMENTED** | Handoff plan carries fixture guidance (`entity`, `eligibility`, `how_to_obtain`, `differs_from`), `restoration` with `RESET_REQUIRED:*`, cleanup, mandatory predecessors as waits (BLOCKED, not FAIL), blocking Questions. Not exercised on a human-run case. |
| JF-05 | Meaningful observations: persistence, backend state, races, rollback, retries | **PARTIAL** | Q1 cases assert persisted state read back, not status alone; the status-only control is the "success notification" trap. Async ordering, concurrency barriers, file content, rollback and lost-response retries: NOT_RUN (no harness yet). |
| JF-06 | Read-back/recovery and exact result scope | **PARTIAL** (unchanged) | v0.2.0 publication reconciliation against a REST double. Live Azure: BLOCKED (owner authorization). |
| JF-07 | Selectivity, resume, risk order, typed feedback, checkpoints | **PARTIAL** | Selection scope (never a full-suite result), schedule, per-check verdicts, typed observations to FTD (`ftd-execution-observation/1`). Journal unchanged. Risk-ordered scheduling across hosts: NOT_RUN. |
| FTE-S1 | Evidence mechanism is not the functional requirement | **IMPLEMENTED (API)** | The same `fte.binding.v2` contract carries API steps through `APIRequestContext` (no browser). No other runner adapter was added. |
| FTE-S2 | Qualify the reviewer and real execution separately | **PARTIAL** | Q1 review by a fresh agent working from anonymized packets (no gold, scenario names redacted). The reviewer is the same model family; a human or different-model reviewer is NOT_RUN. |

## FTD v2.9.0 candidate and project context (CP2)

Producer snapshot `d39ce14` (unreleased, VERSION 2.9.0). The fixture comes from FTD's own code and synthetic packs (`qualification/ftd-compat/generate_v2_9_fixture.py`). The PR #8 head moved to `7c48286` during this round; it is not integrated here.

| ID | Item | Status | Evidence |
|---|---|---|---|
| FTD29-01 | v0.2.0 consumer on v2.9 output | **QUALIFIED (finding)** | It accepted every package but dropped the new semantics. A 1/12 smoke selection read like a full package. |
| FTD29-02 | Execution selection (FULL/CRITICAL/SMOKE/IMPACTED) | **QUALIFIED** | Plan `scope`: SELECTION with counts, excluded inventory and full-package digest; "never a full-suite result". Tampered inventories and unknown modes are refused. |
| FTD29-03 | `execution_plan`/`execution_order` | **QUALIFIED** | Plan `schedule`: phases (recommendation), mandatory predecessors as waits, `NOT_IN_THIS_PACKAGE`, unplanned ADR cases, retired predecessors needing explicit restoration; cycles are refused. |
| FTD29-04 | Consolidated `checks` | **QUALIFIED (contract)** | Validated (distinct steps, explicit `continue_after_failure`). `fte.py checks` derives per-check verdicts from verified results only. A check after a failure is `NOT_EVALUATED_DEPENDENCY`. Unverified PASS/FAIL splits into INCONCLUSIVE (a defect in the first draft, caught by its test). No real consolidated run yet. |
| FTD29-05 | `variant_rows`/`variant_matrices` | **PARTIAL** | Plan lists one execution instance per declared row, with `judged_with`, and names partners outside a selection. Results cannot yet carry a row identity; two runs of one point are refused as a duplicate binding (fail-closed). |
| FTD29-06 | `restoration`, fixture details | **QUALIFIED** | Surfaced from real output (see JF-04). |
| FTD29-07 | ADR effective suite | **QUALIFIED** (v2.7.0 behaviour preserved) | Effective handoff and context of an ADR round; TC-013 unplanned. |
| FTD29-08 | `ftd-project-context/1` | **QUALIFIED** | `fte.py context` re-derives the context and entry digests, checks authority vocabulary, binds to a handoff (BOUND / NOT_BOUND, `CONTEXT_FOR_ANOTHER_SUITE_VERSION`), surfaces HYPOTHESIS oracles, OPEN fixtures, blocking Questions and instruction-like text. A slice cannot prove case identity. |
| FTD29-09 | `ftd-execution-observation/1` | **QUALIFIED** | `fte.py observe` writes locally, once by content digest. A RESULT needs a verified row. Credentials are refused, including in URLs. Round trip through FTD's own `contribute`: 3 accepted, idempotent, fields preserved, context unchanged; an observation bound to another context version is refused (`qualification/results/ftd-v2.9-observation-roundtrip-2026-12-18.json`). |
| FTD29-10 | Generation profiles (atomic, balanced, …) | **NOT_APPLICABLE** | The handoff does not carry the generation profile. Its effects (`checks`, fixture details) are consumed. Profile is not selection or eligibility. |
| FTD29-11 | Producer gaps reported to FTD | **Owner: FTD maintainer** | See [FTD compatibility](../references/ftd-compatibility.md#interoperability-observations-for-ftd-not-changed-from-here): URL credentials and unverified RESULT observations are accepted by `contribute`. |

## Native execution (PR #5) (CP3)

| ID | Item | Status | Evidence / reason |
|---|---|---|---|
| FTE-API-01 | Read-only tool discovery | **QUALIFIED (this host)** | `fte.py doctor`: argv probes from `references/tool-probes.json`, no shell, timeout, `--no-install`. On this host: Playwright 1.64.0, pytest 9.1.1, curl, docker found; Hurl, Bruno, Newman, Postman CLI, Inso, Schemathesis, k6, Locust, grpcurl, Maestro, Appium, adb not found. |
| FTE-API-02 | Playwright `APIRequestContext` first | **QUALIFIED (Q1, see below)** | Isolated request context per actor (no shared headers or cookies), persisted-state oracles, FTE reporter, binding v2. |
| FTE-API-03 | Hurl or Bruno as a thin adapter | **BLOCKED** | Not installed. Installing needs owner approval. A second runner is added only when a case needs it. |
| FTE-API-04 | Postman CLI / Newman / Inso | **BLOCKED** | Not installed; no collections in scope. |
| FTE-API-05 | Schemathesis, Pact, oasdiff | **BLOCKED** | Not installed. Contract or fuzz success is never a requirement PASS (documented). |
| FTE-API-06 | Stateful workflows: actors, IDs, read-back, cleanup | **PARTIAL** | Q1: two actors, captured order id, read-back, reset per test. Retry after an uncertain effect: journal only, not exercised. Arazzo: NOT_RUN. |
| FTE-API-07 | Mocks vs real, fault injection, load, security | **NOT_RUN** | Needs a lab and explicit authorization; k6 not installed. |
| FTE-API-08 | GraphQL/gRPC/WS/SSE/SOAP/webhooks/queues/MCP | **NOT_RUN** | No case needs them yet; no skeleton advertised. |
| Q1 | Synthetic service, two roles, wrong total/side effect, healthy and defective | see [API qualification](#q1-result) | |
| Q2 | Hybrid browser/API cookie isolation | **NOT_RUN** | Browser build for 1.64 not cached; system Edge works through `FTE_BROWSER_CHANNEL`. |
| Q3 | Identity and tamper controls | **PARTIAL** | Existing identity controls plus new selection/context tamper tests; no new real-run tamper set. |
| Q4 | Setup/cleanup failure, partial effect, resume | **PARTIAL** | Unchanged from v0.2.0 (S12, journal). |
| Q5 | Same fixture across adapters | **BLOCKED** | Only one API runner is available. |
| Q6 | Fake credentials, egress, untrusted collections | **PARTIAL** | Observations refuse credential-like text; doctor uses argv only. No egress control exists. Network isolation was qualified in v0.2.0 with `--network none` containers; not repeated. |
| Q7 | Schema/property testing | **BLOCKED** | See FTE-API-05. |
| Q8 | Bare agent vs FTE vs native tool | **NOT_RUN** | Token-heavy agentic arms need owner authorization (as in v0.2.0, arms A/B). |
| Q9 | Live Azure stays disabled | **QUALIFIED** | `NORMATIVE_PUBLICATION_ENABLED = False`; publication tests unchanged and green. No Azure call was made. |

### Q1 result

Real runs on 2026-12-18: Windows 11, Python 3.12.10, Node 26.13.0, Playwright 1.64.0 (`APIRequestContext`, no browser), synthetic Tallyhouse service. The gold was frozen before the first run (`qualification/dogfood/api/gold.json`). Review: a fresh agent read anonymized packets only (shuffled ids, no gold, build names redacted). It is the same model family as the author. Record: `qualification/results/api-q1-2026-12-18.json`.

| Scenario | Expected | FTE outcome |
|---|---|---|
| correct build, 3 cases | PASS ×3 | PASS ×3, ASSERTION_VERIFIED |
| wrong-total | 3001 FAIL at step 2 | FAIL@2 verified; others PASS |
| auditor-can-create | 3002 FAIL at step 1 | FAIL@1 verified; others PASS |
| cancel-noop (200 with no effect) | 3003 FAIL at step 2 | FAIL@2 verified (read-back), others PASS |
| status-only automation on cancel-noop | not PASS | runner **green**; INCONCLUSIVE (reviewer: A2.1, A2.2, A3.1 not faithful) |

13/13 match gold, 0 critical false PASS, 0 false FAIL. Without a review, all 13 imported as INCONCLUSIVE.

Disclosure: the multi-actor rule was corrected after the runner-only import and before the review. With the first rule, 3002 FAIL@1 would have been INCONCLUSIVE (a missed failure, not a false PASS). This is one small corpus written by the same author as the runtime change; it is evidence for the mechanism, not a general API benchmark.

## Efficiency, portability, distribution (CP4)

| Item | Status | Note |
|---|---|---|
| Python 3.11 and 3.12, Windows | **QUALIFIED** | Full suite at each checkpoint (see handoff). |
| Linux containers | **NOT_RUN** this round | v0.2.0 used `python:3.11-slim` and `python:3.12-slim` with `--network none`. CI (Linux, 3.11) runs on push. |
| Harness on Windows | **Fixed** | Runner output decoded as UTF-8; it was `None` under cp1252. |
| Context reuse and cache | **IMPLEMENTED (consumer)** | FTE reuses FTD's context and slices; it builds no second index or RAG. Results are never reused across a definition digest change (v0.2.0 rule). |
| Parallel scheduling | **NOT_RUN** | The schedule names parallel phases. Nothing is scheduled automatically: a plan is not an execution. |
| Fresh-host activation, Claude Code plugin packaging | **NOT_RUN** | Needs owner authorization for agentic sessions. |

## Live Azure (unchanged)

Live fetch, prepare/apply/read-back and normative publication are **BLOCKED** on owner authorization of a disposable project. No remote write was made.
