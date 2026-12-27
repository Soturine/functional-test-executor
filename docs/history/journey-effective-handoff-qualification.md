# Journey fidelity and effective handoff qualification

Status: proposed, NOT_RUN. Scope: existing FTE 0.2.0 local execution and future authorized tracker qualification. Companion proposals: [FTD #5](https://github.com/Soturine/functional-test-designer/pull/5), [PBD #4](https://github.com/Soturine/product-backlog-designer/pull/4). Examples are fictional; no external project evidence or live credentials are needed. This does not establish a current FTE defect.

Read [execution contract](../../references/execution-contract.md), [FTD compatibility](../../references/ftd-compatibility.md), [agent/runtime boundary](../agent-runtime-boundaries.md), and [qualification ledger](../qualification-ledger.md). Preserve approved actions/oracles, native runners, exact instance identity, separate semantic review, and disabled live normative PASS/FAIL publication.

| ID | Priority | Proposed extension |
| --- | --- | --- |
| JF-01 | P0 | Real entry-point/action fidelity; no direct URL substitute |
| JF-02 | P1 | Exact role, shell/client, configuration, revision and deployment identity |
| JF-03 | P1 | Effective handoff, lineage, step and oracle binding invalidation |
| JF-04 | P1 | Human-readable readiness, fixture/reset and Questions/Findings context |
| JF-05 | P1 | Deterministic race, persistent state and export observations |
| JF-06 | P1 | Read-back/recovery and explicit result publication scope |
| JF-07 | P2 | Bounded qualification, risk order and feedback |

## JF-01/02 — A reachable URL is not a working journey

Synthetic app: fictional library with Classic and Compact shells. Both have a working Reservations URL; Compact lacks its required member-menu entry. The approved case starts at the member home and opens Reservations through the menu. A generated script that navigates directly to the URL must never receive functional PASS for this case, even when every native assertion passes. An explicit direct-route case may pass. Preserve each action and assertion's semantic intent; inspect actual native Playwright trace, step bindings, locator role/name, click/navigation history and destination under the intended actor. Do not use source-code or endpoint presence as proof of a visible entry. A missing required item is a product observation, not an automatic locator-healing opportunity.

Controls: both menus available; unauthorized role expected not to see entry and direct access denied; role setup broken before assertion (BLOCKED/ERROR not PASS); same direct URL case as distinct authority; only one shell in scope. Verify each supported instance independently. Do not aggregate a passing shell into PASS for the other. Bind revision, built/deployed identity when observable, environment, configuration, identity scope and case revision; unknown deployment identity is explicitly unknown, never guessed. Same-model independent review is not different-model/human qualification. Use native evidence and semantic reviewers, not brittle URL/string rules.

## JF-03 — Preserve effective definition and execution evidence

Consume verified effective FTD definitions across successive ADRs, including unchanged canonical keys and earlier additions. Validate current case revision, ordered actions/oracles, claim-specific observation bindings, E2E component anchors and lineage. Missing/stale ADR metadata or unresolved mapping produces actionable inspection, not fabricated lineage. Never silently rewrite the approved procedure. Invalidate reusable automation when its bound case, fixture/configuration, entry surface or target revision materially changes; preserve historical attempts. Old metadata remains readable with disclosed limits.

Synthetic regression: first overlay changes a journey's first action, second changes a component oracle; an old automation still visits a direct route. Reject stale binding, require review/reexecution of affected instances, retain unchanged evidence only when compatible. Test full and partial metadata, root-only and grouped placement with repeated case membership, no duplicate execution unless distinct intended test points/configurations. FTE does not create or reorganize Test Cases or plans.

## JF-04 — Make execution readiness actionable

Read both portable machine metadata and localized human-readable context. Surface exact blocker reason, current Question/Finding disposition, missing fixture/permission/tool, next action and required observation. Preserve unknowns and report inconsistent status/metadata rather than promote automatically. READY is not executed; NEEDS_REVIEW, EXPLORATORY and external blockers are not bugs. Never infer approval from a title prefix. Prepare actual data and controls in an authorized isolated environment; distinguish per-case owned cleanup, harness reset, read-only, disposable database and external state. A test requiring shared reset cannot be treated as safely replayable without verifying reset. Preserve isolation of consumed state and case-local aliases; do not depend on another case's unrecorded effects.

## JF-05 — Meaningful observations, not incidental success

Synthetic negative/positive pairs:
- delayed A response arrives after B; retain/release requests deterministically and verify B remains; separately clear field during pending request;
- concurrent edit/send with independent sessions and a barrier; two tabs without coordination are characterization, not proof;
- mutation asserts only after a success notification versus reopen/read actual persistent state; transient notifications verified before reload;
- file downloaded versus opened with required rows, column order, units, identifiers, permission and data scope independently checked;
- equal record counts with corrupted values versus snapshot comparison of IDs, values and relations;
- induced audit failure that never reaches the mutation versus confirmed injection and positive control plus rollback verification;
- response lost after commit versus safe retry and exact no-duplicate state.

Use real observation surfaces and native tools; avoid arbitrary sleep and false-negative environment diagnosis. Require authorization for fault injection, destructive operations and external state. Do not claim the actual environment/device has passed from a simulated equivalent.

## JF-06 — Read-back and recovery

Keep existing protected result prepare/apply/read-back (mock only); no live verdict writes in this proposal. Read exact test points, configurations, iterations, steps, case revisions and expected fields; preserve raw attempt evidence and previous execution history. Verify full selected set, not only counts/sample. Lost response, interrupted placement, changed remote case, stale approved plan, mixed readiness and duplicate-key synthetic controls. Reconcile existing records without creating duplicates or modifying upstream Test Case definitions. Support root-only plans as a read/execute selection topology; group membership alone does not define execution identity. No permission escalation, fake results or implied live qualification.

## JF-07 — Efficiency and feedback

Use priority rationale to order work, never as evidence of execution or to skip an applicable release gate. Preserve completed/remaining case instances and code/config/fixture/evidence digests across host interruptions. Rerun affected cases only when valid evidence can be reused under policy; a selected subset is not a completed full suite. Aggregate actionable diagnostics, stop on unsafe state, retain first failures. Return typed feedback by stable PBD criterion/FTD case/claim IDs and exact revision when available; distinguish product failure, missing evidence, environment/harness error and definition issue. Do not automatically edit source or close work items.

## Qualification

Reconcile existing checks, especially the v0.2.0 false-green controls and FTD compatibility fixtures. Add standalone fictional reproductions, known-bad automation with green native runner, positive and scope controls; execute real Playwright local runs and independent semantic review. Record exact test/attempt counts, actual evidence, versions and limitations; exercise old FTD handoffs, mock tracker recovery and Windows/Linux native suite. No fabricated benchmark, new mandatory dependency, runtime modification, release or remote Azure call in this documentation PR.

## Adaptive execution engineering and semantic qualification (2026-12-15)

Retrospective: README/AGENTS and JF-01–07 correctly assign the agent interpretation/tool selection and runtime identity, integrity and publication. Retain this; v0.2.0 local qualification does not establish live Azure or universal runner support. Reconcile API #5, FTD #8, JF-01/03/04/05/06/07 before implementation.

Distinguish developing FTE from executing approved tests. For development, contract-first/selective TDD/property/state-model/fault injection protect bindings, attempts, evidence hashes, verdict safety and recovery. For semantic execution planning, use native tools, source/approved-oracle grounding, observed environment, context-sensitive selection and independent review. Research current applicable runner capabilities/methods when material through authorized agent, compare native APIs and cost, no fixed tool/model/domain vocabulary or obligatory script generation. A test can be manual, assisted, automated, specialized or blocked; preserve approved actions/oracles and exact case revision. Manual evidence and technical tool handoff need explicit human observations; never invent missing evidence. A Playwright healing agent may repair a locator after verifying equivalent actual action, never weaken assertions or rewrite FTD intent without approved maintenance.

Controls (NOT_RUN): two legitimate UI trajectories that preserve the same approved action contract; direct-route shortcut bypassing a required menu; same expected string from wrong actor/variant; missing fixture; human-only observation awaiting human; re-run after interrupted evidence commit; changed oracle with stale bindings; benign valid native runner different from the first tool; zero exit with missing assertion. Compare bare agent and released/candidate skill on unseen tasks and real local authorized fixtures; measure false PASS/FAIL, evidence completeness, rework, cost, activation and reviewer independence. Keep actual execution separate from design and mock transport. No live normative publication before separate authorization/qualification. [OpenAI skill evals](https://developers.openai.com/blog/eval-skills), [Anthropic agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents), [Playwright Test Agents](https://playwright.dev/docs/test-agents) are research leads, not mandatory runtime dependencies.

## Worked handoff and evidence qualification (2026-12-15)

Reconcile JF-01–07 with API #5, FTD #8 and existing roadmap; #5 may target a different base, so check actual combined revision before integration. Do not turn FTE into a second test designer. Suggested order: first freeze identity/revision and actual runner contract; then native journey and mode evidence; then interrupted attempt recovery and publication safety. No live write or tool installation in this proposal.

Synthetic approved case revision R1: authorized operator enters catalog through required menu, chooses known item, saves, verifies exact persisted state. R2 changes required state. Bind case key + approved revision, environment/variant, actor, attempt identity, action/oracle references and evidence artifact digest to existing owner contract; this is a logical example, not a new schema. Compare:
- Manual: operator observes and records each required result; FTE may guide, not fabricate UI evidence.
- Assisted: tool verifies persisted state; operator attests physical observation. Missing human observation cannot become PASS.
- Automated: native tool follows allowed route, captures actual action and state. Direct URL shortcut is invalid if entry path is an obligation; alternative locator valid if equivalent action is observed.
- Negative controls: stale R1 bindings with R2, wrong actor/item, green runner without oracle, assertion healed by weakening expected state, interrupted commit/retry. Verdict remains incomplete/blocked/failed as appropriate; never auto-PASS. Resume only with evidence and exact authorization.

Capture native runner revision, case binding, attempt, observations, raw artifact identity, final verdict rationale, tool permissions, latency and recovery. Compare released vs candidate vs bare agent on matched unseen fixtures; independent reviewer checks approved oracle not tool name, with benign and negative controls. Actual human/browser/physical/API environments qualify separately; fake provider verifies transport only. Test deterministic bindings and recovery via contracts/property/fault injection, use semantic evals for route choice. Reconsider method/tool when current primary evidence materially changes fit; no fixed adapter list. [OpenAI agent evals](https://developers.openai.com/api/docs/guides/agent-evals), [Anthropic agent evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents). NOT_RUN.

## Source-level retrospective: native evidence and modality boundaries (2026-12-15)

STATIC_PARTIAL / proposed experiments NOT_RUN. Inspected `develop@da54f21db1b98852c3aad7ada8411095b0c167fd`; tree contains 130 files, not all inspected. Existing source does more than the initial proposal implies.

| Source | Observed behavior | Decision |
| --- | --- | --- |
| [native_evidence.py:48–91](https://github.com/Soturine/functional-test-executor/blob/da54f21db1b98852c3aad7ada8411095b0c167fd/scripts/native_evidence.py#L48-L91) | Playwright-specific binding validates ordered steps, distinct native titles, unique assertion IDs, every expected result bound; unresolved shared steps flagged. Literal/same-argument assertion detected lexically. | Keep exact wire contract where it is contractual. Do not generalize Playwright shape to all manual/assisted/native tools. Lexical tautology flag is not semantic completeness. |
| [native_evidence.py:127–222](https://github.com/Soturine/functional-test-executor/blob/da54f21db1b98852c3aad7ada8411095b0c167fd/scripts/native_evidence.py#L127-L222) | Checks ordered/missing/duplicate/skipped/empty steps, assertion ancestry, hook/fixture context, swallowed errors, and maps earliest failure. | Reuse existing evidence checks; assess alternate native grouping only through a compatible representation, not weakening required action/oracle. |
| [native_evidence.py:256–314](https://github.com/Soturine/functional-test-executor/blob/da54f21db1b98852c3aad7ada8411095b0c167fd/scripts/native_evidence.py#L256-L314) | Review checks case/automation/evidence digest, declared independence, every step/assertion faithful, interception and diagnosis. decide consumes objective state and review flags. | Structural consistency does not establish review truth. Inspect upstream computation of objective before claiming a bypass; verify all blocking flags affect correct final outcome. |
| [tests/test_assertion_evidence.py](https://github.com/Soturine/functional-test-executor/blob/da54f21db1b98852c3aad7ada8411095b0c167fd/tests/test_assertion_evidence.py) | Synthetic reporter-shape tests cover no review, stale/non-independent review, tautology, missing assertion, incorrect target, retries, interception, and diagnosis. | Reuse. They are contract regressions, not proof of actual native runner or semantic review. |
| [scripts/fidelity.py](https://github.com/Soturine/functional-test-executor/blob/da54f21db1b98852c3aad7ada8411095b0c167fd/scripts/fidelity.py) | Separate comparisons for text/list, request/state/automation, tags and suites, readiness cross-tab. | Inspect exact normalization before modifying cross-version handoff; FTD authoritative case content remains independent of projection. |

### FTE-S1 — evidence mechanism versus functional requirement

A binding may validly require one native title per case step because the current wire format explicitly says so. That requirement does not prove every actual tool should adopt the Playwright mechanism. Compare: existing adapter-specific contract, an existing common evidence envelope with multiple provider-specific witness mappings, and a minimal extension if a real manual/assisted consumer cannot represent the obligation. Do not import unsupported runner or rewrite FTD case intent. Audit source compatibility with FTD #8 and FTE #5, preserve prior readers and exact identity.

Example: case requires operator submits request and checks persisted record. Playwright route through UI with one authorized setup and bound evidence is valid. API tool or manual route can be valid only if source allows it and required UI obligation is not bypassed. A human witness for a physical label has no fake Playwright expect; mark missing observation instead of manufacturing a native step. A valid alternative assertion or locator is acceptable if action and oracle proven, but an assertion testing a mock or wrong entity must not pass.

### FTE-S2 — qualify reviewer and actual execution separately

An independent flag and digests are essential for binding but not proof reviewer actually read source. Use a synthetic native event with correctly hashed evidence and a semantically wrong assertion (e.g., success message for wrong actor). Blind reviewer should reject; compare actual native action, state and approved oracle. Test incorrect declared independence, missing step, stale revision, duplicate assertion, soft assertion failure, partial cleanup, and permitted alternative locator. Existing tests cover many of these; map and reuse before adding new ones. Inspect actual native Playwright reporter and import path, journal and publication recovery (tree found owners); test on isolated target only after approval. For other native tools use actual output/effect and binding, not mimic names. Distinguish action result, product defect, harness/environment defect, design defect and unresolved status. No passing transport means passing functional obligation.

### Delivery and evaluation

1. Characterize baseline and existing tests against binding v2, review v1 and FTD wire revisions. Identify already-met items before extensions.
2. Validate evidence flow end-to-end from actual authorized local runner to read-back; exact case revision and variant, evidence/attempt identities, actual end-state, errors, reviewer provenance and costs. Mock/native/human evidence kept distinct.
3. Compare bare agent, existing FTE and candidate on matched unseen cases; normal activation; independently labelled benign/negative controls, judge disagreements and unknowns. Evaluate wrong-pass and wrong-fail, missing evidence, time and rework separately.
4. Inspect and qualify mechanical recovery using fault injection, state models and contracts; test semantic planning with alternative-valid strategies. No new schema unless a real consumer needs it; no live publication or test execution without authorization.

References: [Google behavior vs implementation](https://testing.googleblog.com/2013/08/testing-on-toilet-test-behavior-not.html), [Playwright test agents](https://playwright.dev/docs/test-agents), [OpenAI skill evals](https://developers.openai.com/blog/eval-skills). No runtime changes or passed experiments claimed.
