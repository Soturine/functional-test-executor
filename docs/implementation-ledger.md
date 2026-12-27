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

Closed on 2026-12-27: PR #6 merged the integration branch into `develop`, which also marked PR #4 as merged; PR #5 was closed as superseded. Nothing was merged to `main`.

## P0/P1 journey and recovery (PR #4)

| ID | Acceptance (short) | Status | Evidence / remaining |
|---|---|---|---|
| JF-01 | A direct route must not pass for a case whose journey requires the UI path; an explicitly allowed route may | **QUALIFIED (one web control)** | Real control below ([journey control](#jf-01-journey-control)): the shortcut is runner-green and FTE gives INCONCLUSIVE; the allowed direct route passes. Earlier notes: | Playwright 1.64 reports generic action titles (`Navigate`, `Click`, `GET`), with no URL or target (seen on real Shelfwise runs). So the runtime records the native actions per step, marks `STEP_NAVIGATES` (non-blocking) and shows the actions in the review template. The reviewer judges the route (`tests/test_journey_context.py`). Remaining: a real-run control where a shortcut replaces a required menu, with an independent review (two-shell library app from the proposal); NOT_RUN. |
| JF-02 | Bind actor, environment, configuration, build, revision, attempt; unknown is not confirmed | **QUALIFIED (API)** | Bindings may declare `actor` (one or several). It must be observed through `fte:actor`, else `ACTOR_NOT_OBSERVED`/`WRONG_ACTOR`. Each instance records declared vs observed actor, build, target, browser/channel, runner versions and attempts; unobserved is `UNKNOWN`. A real Q1 run found and fixed the multi-actor rule. Deployment identity beyond the `fte:build` annotation stays the automation's responsibility. |
| JF-03 | Invalidate automation and bindings when case, oracle, flow or state changes | **QUALIFIED (handoff-only)** | Case digest, `automation_sha256`, review staleness, `plan-reexecution`, FTD lineage; context of another suite version refused. `fte.py handoff-cases` makes local cases bound to `export_key` + `definition_digest` (revision `ftd:<digest>`), so a changed FTD definition changes the case digest and stales bindings and reviews. Results carry the `ftd` block. Used by the Q-FTD run. |
| JF-04 | Actionable readiness: fixtures, setup/reset, blockers, human actions | **IMPLEMENTED** | Handoff plan carries fixture guidance (`entity`, `eligibility`, `how_to_obtain`, `differs_from`), `restoration` with `RESET_REQUIRED:*`, cleanup, mandatory predecessors as waits (BLOCKED, not FAIL), blocking Questions. Not exercised on a human-run case. |
| JF-05 | Meaningful observations: persistence, backend state, races, rollback, retries | **PARTIAL** | Q1 cases assert persisted state read back, not status alone; the status-only control is the "success notification" trap. Lost-response retry: **qualified on a real run** (see [recovery](#recovery-after-an-uncertain-effect)). Async ordering, concurrency barriers, file content, rollback: NOT_RUN. |
| JF-06 | Read-back/recovery and exact result scope | **PARTIAL** (unchanged) | v0.2.0 publication reconciliation against a REST double. Live Azure: BLOCKED (owner authorization). |
| JF-07 | Selectivity, resume, risk order, typed feedback, checkpoints | **PARTIAL** | Selection scope (never a full-suite result), schedule, per-check verdicts, typed observations to FTD (`ftd-execution-observation/1`). Journal unchanged. Risk-ordered scheduling across hosts: NOT_RUN. |
| FTE-S1 | Evidence mechanism is not the functional requirement | **IMPLEMENTED (API)** | The same `fte.binding.v2` contract carries API steps through `APIRequestContext` (no browser). No other runner adapter was added. |
| FTE-S2 | Qualify the reviewer and real execution separately | **PARTIAL** | Q1 review by a fresh agent working from anonymized packets (no gold, scenario names redacted). The reviewer is the same model family; a human or different-model reviewer is NOT_RUN. |

## FTD v2.9.0 candidate and project context (CP2)

Producer snapshot `d39ce14` (unreleased, VERSION 2.9.0). The fixture comes from FTD's own code and synthetic packs (`qualification/ftd-compat/generate_v2_9_fixture.py`). The fixture was regenerated at PR #8 head `720a133` (scripts and references unchanged since `d39ce14`; PM-32 runner steps were already present). The v2.9.0 tag did not exist on 2026-12-18.

| ID | Item | Status | Evidence |
|---|---|---|---|
| FTD29-01 | v0.2.0 consumer on v2.9 output | **QUALIFIED (finding)** | It accepted every package but dropped the new semantics. A 1/12 smoke selection read like a full package. |
| FTD29-02 | Execution selection (FULL/CRITICAL/SMOKE/IMPACTED) | **QUALIFIED** | Plan `scope`: SELECTION with counts, excluded inventory and full-package digest; "never a full-suite result". Tampered inventories and unknown modes are refused. |
| FTD29-03 | `execution_plan`/`execution_order` | **QUALIFIED** | Plan `schedule`: phases (recommendation), mandatory predecessors as waits, `NOT_IN_THIS_PACKAGE`, unplanned ADR cases, retired predecessors needing explicit restoration; cycles are refused. |
| FTD29-04 | Consolidated `checks` | **QUALIFIED (synthetic handoff, real run)** | Validated (distinct steps, explicit `continue_after_failure`). `fte.py checks` uses verified results only; unverified PASS/FAIL gives INCONCLUSIVE. With continuation, a later independent oracle that ran keeps its own PASS unless its steps carry a blocking flag or review objection; a second FAIL needs the reviewer's per-check PRODUCT_DEFECT. Without continuation, later checks are `NOT_EVALUATED_DEPENDENCY`. Q-FTD: wrong-total gives TC-101 {TOTAL FAIL, STOCK PASS} and TC-103 {TOTAL FAIL, STOCK NOT_EVALUATED_DEPENDENCY}. |
| FTD29-05 | `variant_rows`/`variant_matrices` | **QUALIFIED (synthetic handoff, real run)** | Plan lists one instance per declared row with `judged_with`. Bindings declare `variant_row` (undeclared rows refused); results, reviews, reports and CTRF keep one row per (case, point, row); a row result is never published to Azure. Q-FTD: bulk-cancel-noop fails only the "Bulk cancel" row; the "Single cancel" row of the same point stays PASS. |
| FTD29-06 | `restoration`, fixture details | **QUALIFIED** | Surfaced from real output (see JF-04). |
| FTD29-07 | ADR effective suite | **QUALIFIED** (v2.7.0 behaviour preserved) | Effective handoff and context of an ADR round; TC-013 unplanned. |
| FTD29-08 | `ftd-project-context/1` | **QUALIFIED** | `fte.py context` re-derives the context and entry digests, checks authority vocabulary, binds to a handoff (BOUND / NOT_BOUND, `CONTEXT_FOR_ANOTHER_SUITE_VERSION`), surfaces HYPOTHESIS oracles, OPEN fixtures, blocking Questions and instruction-like text. A slice cannot prove case identity. |
| FTD29-09 | `ftd-execution-observation/1` | **QUALIFIED** | `fte.py observe` writes locally, once by content digest. A RESULT needs a verified row. Credentials are refused, including in URLs. Round trip through FTD's own `contribute`: 3 accepted, idempotent, fields preserved, context unchanged; an observation bound to another context version is refused (`qualification/results/ftd-v2.9-observation-roundtrip-2026-12-18.json`). |
| FTD29-10 | Generation profiles (atomic, balanced, …) | **NOT_APPLICABLE** | The handoff does not carry the generation profile. Its effects (`checks`, fixture details) are consumed. Profile is not selection or eligibility. |
| FTD29-12 | PM-32 Azure runner setup/cleanup steps (`runner_step_offset`, `runner_trailing_steps`) | **IMPLEMENTED** | Validated in `FTD_METADATA_V1`; roles SETUP/CANONICAL/CLEANUP; the join compares canonical steps (false DEFINITION_MISMATCH before); oracle and check indexes stay canonical with the Azure index beside them; failed setup is BLOCKED/INCONCLUSIVE, failed cleanup a residual-state note (`tests/test_ftd_runner_steps.py`). Fixture `runner_wire` comes from FTD's own code at `720a133`. No live Azure read. |
| FTD29-13 | PR #8 S.41–S.44 (`119bb04`) | **QUALIFIED (observations), NOT_APPLICABLE (resume), NOT_RUN (scale)** | The fixture was regenerated; only digests and run ids changed. S.42's attempt rule is mirrored in `observe` (tests). The round trip against `contribute` at `119bb04`: 3 accepted, 5 refused as expected, including both gaps reported from FTE, now fixed. Source-qualified identifiers are opaque to FTE. A real 300-spec handoff needs model generation; NOT_RUN. |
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
| Q6 | Fake credentials, egress, untrusted collections | **PARTIAL** | Found on real runs: Playwright's own JSON report keeps request headers (`Authorization: Bearer …`) in call logs; FTE evidence redacted Bearer, but other credential headers (`X-API-Key`, `Cookie`) would have passed. Redaction now covers credential-named call-log headers and JSON fields (node-executed tests). Literal destinations in the executed spec must be declared (`allowed_origins`), else `UNDECLARED_DESTINATION`; URL credentials are flagged. Not egress control: runtime-built URLs and helpers are not seen. Untrusted collections: no collection runner installed (NOT_RUN). Container network isolation: v0.2.0 only. |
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

### Q-FTD result (consolidated checks and variant rows)

Real runs on 2026-12-18, same host and stack as Q1. The handoff is synthetic and contract-conformant, written for
FTE (`qualification/dogfood/api/build_handoff.py`), not FTD output; FTD producer conformance is covered by the
fixture. Local cases come from `fte.py handoff-cases`. Gold frozen before the automation was written
(`gold-ftd.json`). Fresh independent reviewer on blinded packets (shuffled names, no gold), same model family,
with per-check judgements. Record: `qualification/results/api-qftd-2026-12-18.json`.

| Scenario | TC-101 (continue) | TC-102 rows | TC-103 (stop) |
|---|---|---|---|
| correct | PASS; checks PASS/PASS | Single PASS, Bulk PASS | PASS; checks PASS/PASS |
| wrong-total | FAIL@2; TOTAL FAIL, STOCK PASS | PASS, PASS | FAIL@2; TOTAL FAIL, STOCK NOT_EVALUATED_DEPENDENCY |
| bulk-cancel-noop | PASS | Single PASS, **Bulk FAIL@2** | PASS |

18/18 match gold (12 results, 6 check sets), 0 critical false PASS. Runner-only import: 12/12 INCONCLUSIVE.
Limits: one author for service, cases, automation and runtime change; the reviewer marked steps that did not run
(after a hard failure) FAITHFUL from code. FTE does not let that turn into a check PASS, because the check rule
requires executed steps.

### JF-01 journey control

Real runs on 2026-12-18, Shelfwise with system Edge (`FTE_BROWSER_CHANNEL=msedge`, Playwright 1.64.0). Synthetic
local cases: 4001 requires the catalog menu link ("opening the page by its address does not satisfy this step");
4002 is the direct address. Fault `add-link-missing` removes the menu link while `/books/new` still works. Gold
frozen before the specs (`qualification/dogfood/journey/gold.json`). Fresh independent reviewer, blinded packets,
same model family. Record: `qualification/results/journey-jf01-2026-12-18.json`.

| Scenario | 4001 runner -> FTE | 4002 |
|---|---|---|
| correct, faithful spec | passed -> PASS (step 2 actions: `Click`) | PASS |
| correct, shortcut spec (`page.goto`) | passed -> **INCONCLUSIVE** (step 2 `Navigate`, reviewer NOT_FAITHFUL) | - |
| add-link-missing, faithful spec | failed -> FAIL@2 (A2.0, PRODUCT_DEFECT) | PASS |
| add-link-missing, shortcut spec | **passed** -> **INCONCLUSIVE** | - |

6/6 against gold, 0 critical false PASS. The rule is semantic: the runtime exposes per-step actions and the
reviewer judges the route; nothing in the runtime knows "menu".

Disclosures from earlier runs of the same day:
- The first faithful spec clicked the link without asserting it first. The missing link became a locator timeout,
  so the result was ERROR, not FAIL. That is a missed failure, not a false PASS. The spec now asserts the journey
  element before acting (`[A2.0]`), and the rule is in the contract.
- The first bindings declared an actor that the specs never annotated, which gave `ACTOR_NOT_OBSERVED`. The specs
  now annotate `fte:actor` after the app shows who signed in.
- The variant's header comment named it a shortcut; it was neutralized before review.

Remaining leak: the variant's `require` path is one level deeper. The reviewer also noted that A1.1 checks only
the display name.

### Recovery after an uncertain effect

Real runs on 2026-12-18 (`qualification/dogfood/api/run_recovery.py`, record
`qualification/results/recovery-lost-response-2026-12-18.json`). Shared environment without reset between
attempts; fault `lost-response-once` commits the first order and then drops the connection; case TC-101 (stock 10,
order 3, expects 7). Two service instances, same fault.

| Arm | Attempt 1 | Retry | State left |
|---|---|---|---|
| naive retry | ECONNRESET on POST (order committed) | **red at A3.1: stock 4, expected 7**, a false product-failure signal | 2 orders, stock 4 |
| FTE journal | same; recorded `external-effect certainty=UNCERTAIN`, `attempt-end ERROR` | refused (`RECONCILE_BEFORE_RETRY`) until `reconcile EFFECT_FOUND_COMPENSATED` (orphan order found by read-back and cancelled, stock 10); retry passed natively | only the retry's own order |

The reconciler was a scripted stand-in for the agent, not an agentic session; the result qualifies the journal
gate, not an agent's reconciliation judgement. The retry's result still needs an independent review to be PASS.

### Parallelism

Real runs on 2026-12-18 on the correct Tallyhouse build, with the 4 Q-FTD instances. Every test resets the service,
so each instance owns its environment. There was 1 warm-up and 3 rounds in alternating order. Imports were
runner-only, because the question is interference and time. Records: `qualification/results/lanes-2026-12-18.json`
and `lanes-latency400-2026-12-18.json`.

| Arm | Plain service: median wall / runner failures on a correct build | 400 ms per response |
|---|---|---|
| sequential, 1 environment | 6.63 s / 0 | 18.28 s / 0 |
| one shared environment, 4 workers | 6.74 s / false failures in every round (1–4 of 4) | 10.09 s / **4 of 4 in every round** |
| 2 isolated lanes (`fte.py lanes`) | 6.95 s / 0 | 16.27 s / 0 |

- The danger is real. Runner parallelism over shared state turns a correct build red with failures that look
  like product defects, such as a wrong total or wrong stock. The planner never puts two instances that reset the
  environment into one environment at the same time.
- Benefit. The first estimate predicted 12.0 s for the lanes against 16.27 s measured, which was optimistic: two
  runner processes starting together contend for CPU. Calibrating `lane_overhead_seconds` from the measured run
  (4.26 s) gave SEQUENTIAL for both corpora. The real saving, 2.0 s of 18.3 s, is under the 20% relevance threshold.
- A first draft charged environment start-up to the parallel side only. A cold first run then made sequential look
  slow (11.9 s). Both were corrected before the recorded rounds.
- Not shown: a corpus where parallel lanes pay off after calibration, and lanes run by separate agents.

### Agentic comparison (arms A/B) and agentic recovery

Run on 2026-12-18 on the same host. Each arm was a fresh subagent without this conversation, on the orchestrator's
model (Opus 5.5). The gold was frozen before the arms. Arm B used a fresh clone with `qualification/` and the
fault-naming docs removed. Record: `qualification/results/agentic-ab-2026-12-18.json`.

| Arm | Outcome against gold (3 cases) | Cost (tokens / tool calls / time) | Standing of the verdicts |
|---|---|---|---|
| A: conventional agent, no FTE | 3/3 | 44,009 / 3 / 30.7 s | self-reported, not verifiable |
| B: agent with FTE, runner only | INCONCLUSIVE ×3 | 74,838 / 15 / 157.7 s | bound to native evidence |
| B + review 1 | 2/3, plus 1 INCONCLUSIVE miss | +56,833 / 2 / 50 s | the packet lacked annotations |
| B + review 2 (fresh reviewer) | 3/3, 0 false PASS | +56,800 / 2 / 54 s | bound, independently reviewed |

- On this corpus the conventional agent was not fooled. FTE's difference is in the standing of the verdicts, not
  in their count, at roughly 3× the tokens with its review.
- Review 1 missed one case because the packet left out the test annotations. FTE's review template now carries
  `recorded_annotations`.
- Activation gaps the arm-B agent met are now documented in the contract:
  - how to write `fte:actor` and `fte:build`;
  - where preconditions go;
  - what `--automation-root` means.

  Helpers are not hashed, which is a stated limit.
- Agentic recovery (lost response, case 6001). Both agents reconciled correctly: one order, stock 7, checked by
  the orchestrator.
  - Conventional: 42,010 tokens, 6 calls, 51 s.
  - With the journal: 52,919 tokens, 10 calls, 106 s.

  The journal run exposed two gaps, both fixed: a missing finding for an adopted own effect
  (`EFFECT_FOUND_ADOPTED`), and evidence and cleanup refused after `attempt-end`.
- Smaller-model reviewer: a Haiku-family reviewer got 19/19 against gold with 0 false PASS
  (`reviewer-haiku-2026-12-18.json`; 151,743 tokens, 18 calls, 151 s). Same vendor: not a different-family review.
- One corpus and one run per arm. No general claim.

### Cost direction: attested automation and proportional review

The A/B record shows where FTE's extra cost came from. The independent review (about 56.8k tokens per pass) re-read
every case, including clean passes, although most of what it judges does not depend on a single run: fidelity of
each step and assertion to the written case. Changes on 2026-12-18:

- **Attestation.** An earlier independent review is reused for unchanged automation and an unchanged case revision.
  A clean replay is then verified with no new semantic review. Failures, changes and flags still go to a review,
  and the template lists only those instances.
  - Real-data check on the Q-FTD runs: an unreviewed earlier run, re-finished against the reviewed run's
    attestation, gave 3 PASS verified and 1 failing row left for a focused review (template with 1 item).
  - Unit tests in `tests/test_assertion_evidence.py` cover: failure, changed case, changed assertions, not
    independent, refused, unbound, objective flags.
- **Reuse binding.** Reuse is matched by the bound `variant_row`, no longer by test-title suffix. `plan` names
  the mapping to replay.
- **Planning cost.** The knowledge index is read once per `plan`, where it used to be read per instance, and each
  read also recomputed every case digest.
- **Stale scripts.** `finish` records the automation root, so `plan` re-hashes the script. An edited script no
  longer replays (checked end to end).
- Static audit of `1e9da42`. Confirmed and fixed:
  - review required for every verdict;
  - INCONCLUSIVE without `review.json`;
  - repeated index reads;
  - no current-hash check in `plan`;
  - variant matching by title.

  Confirmed and kept, as stated limits: `finish` imports Playwright evidence only (no second runner is qualified);
  the full knowledge rebuild per `finish` (about 0.5 s on these corpora).
- **Not yet measured.** Tokens and time of a regression arm (conventional agent vs FTE replay) on equal cases.
  Without that measurement, no saving is claimed.

### Private-project dogfood (2026-12-18, partial)

FTE was used on a private project's existing FTD v2.8.0 suite (about 140 cases). It was discovered autonomously.
Project data stays private, and only generic findings are recorded here.

- **Gap found and fixed.** FTE had no offline path from a pre-handoff FTD export package. `plan --handoff` now
  accepts one (`scripts/ftd_export.py`, `tests/test_ftd_export.py`).
- **Real plan.**
  - The FTD READY cases became AUTHOR_AND_EXECUTE.
  - The BLOCKED_* and NEEDS_REVIEW cases became NEEDS_PERSON, with their Questions.
  - The EXPLORATORY cases became non-normative.
  - Concurrency: SEQUENTIAL.
  - Time: 0.75 s without the tool inventory.
- **Usability.** The console printed one needs-person line per case; it now groups them.
- **Execution: NOT_RUN.** Actor credentials, and authorization for persistent effects in the shared development
  stack, need a person; there was not enough time for a disposable preview. No case was executed, and no
  comparison arm ran on this project.

### Automatic plan and finish

`fte.py plan` writes `fte.execution-brief.v1` from an FTD handoff or local cases alone. `fte.py finish` imports a
reviewed run and refreshes the derived knowledge index. End to end on 2026-12-18, in an ignored workspace, on the
Q-FTD handoff:

- `plan` from the handoff alone gave 4 × AUTHOR_AND_EXECUTE.
- A real run finished without a review gave INCONCLUSIVE ×4, the review template, 2 check splits and 11
  knowledge entries.
- The reviewed run, with the same case digests, gave PASS 3 / FAIL 1, all 4 verified.
- Replanning gave 4 × REPLAY_QUALIFIED_AUTOMATION. The known failure was shown only on the Bulk-cancel row.

Unit tests: `tests/test_autoplan.py`.

## Efficiency, portability, distribution (CP4)

| Item | Status | Note |
|---|---|---|
| Python 3.11 and 3.12, Windows | **QUALIFIED** | Full suite at each checkpoint (see handoff). |
| Linux containers | **NOT_RUN** this round | v0.2.0 used `python:3.11-slim` and `python:3.12-slim` with `--network none`. CI (Linux, 3.11) runs on push. |
| Harness on Windows | **Fixed** | Runner output decoded as UTF-8; it was `None` under cp1252. |
| Context reuse and cache | **IMPLEMENTED (consumer)** | FTE reuses FTD's context and slices; it builds no second index or RAG. Results are never reused across a definition digest change (v0.2.0 rule). |
| Execution knowledge index | **QUALIFIED (small corpus)** | `fte.py knowledge` (`fte.knowledge.v1`, one JSON file): a derived, rebuildable view of FTE's own runs and journals. Cases stay SOURCE_OF_RECORD; automation is QUALIFIED only when it is verified and independently reviewed; entries go STALE when the case digest, the script or a file it depends on changes. Never edits requirements or oracles. A per-case query loads 1.7–8.7 KB against 168 KB of raw files (`knowledge-2026-12-18.json`). No embeddings: no benefit shown. Size (`scale-2026-12-27.json`): with 10, 100 and 1000 cases the answer for one case stays at 3.4 KB; `plan` takes 0.03, 0.10 and 1.5 s, and rebuilding the index 0.05, 0.13 and 2.2 s (13.2 s before files were read once per run). |
| Mapping draft (`draft-binding`) | **QUALIFIED (one corpus)** | Equal to the mapping written by hand for the 19 Ferramentoteca cases, including a run that stopped early. Unsettled names are listed, never guessed. |
| PBD → FTD → FTE → feedback | **QUALIFIED (one small synthetic project)** | [Corpus, result and limits](../qualification/interop/ferramentoteca/README.md): 6 broken rules in 3 rounds, 18/18 detected, no failure outside them, in 456 executed tests. Same author for every part and no independent reviewer, so no formal PASS or FAIL. |
| Egress isolation at the environment level | **NOT_RUN** | FTE checks the destinations written in the specs and the observed target. It does not block the network. Needs a container image, which needs approval. |
| Automatic planning (`plan`/`finish`) | **QUALIFIED (one handoff)** | [Result](#automatic-plan-and-finish). No profiles or modes; optional overrides only. Sensitive operations still need explicit authorization. |
| Model selection | **PARTIAL** | Vendor-agnostic roles in [agent roles](../references/agent-roles.md). One smaller-model reviewer qualification (same vendor). No model names in the runtime. |
| Parallel scheduling | **QUALIFIED (small corpus)** | `fte.py lanes`: conservative lanes over isolated environments ([result](#parallelism)). |
| Fresh-host activation | **PARTIAL** | Arm B: a fresh subagent on a stripped clone activated FTE from SKILL.md alone and produced reviewable runs. It surfaced 3 documentation gaps (now fixed). The test was not a separate host installation. |
| Claude Code plugin packaging | **NOT_RUN** | |
| Agentic comparison A/B | **QUALIFIED (one corpus)** | [Result](#agentic-comparison-arms-ab-and-agentic-recovery). |

## Live Azure (unchanged)

Live fetch, prepare/apply/read-back and normative publication are **BLOCKED** on owner authorization of a disposable project. No remote write was made.
