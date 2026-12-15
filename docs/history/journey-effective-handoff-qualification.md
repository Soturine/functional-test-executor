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
