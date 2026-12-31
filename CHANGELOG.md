# Changelog

## Unreleased

- Fix: `fte.py draft-binding` counted a case as "without a test" when its test ran and was left to resolve, which is
  what happens to every test that fails. Now only the cases that no test title names are listed.
- FTD fixture and observation round trip regenerated at the tag `v2.10.0`: no contract change. Tests and records only;
  nothing changes for users.

## 0.3.0 (2026-12-27)

Qualified for local execution on synthetic applications. Publishing functional PASS/FAIL to Azure stays blocked. See
`docs/release-notes-0.3.0.md`, `docs/release-readiness.md` and `docs/implementation-ledger.md`.

**Check evidence written by earlier versions: it can hold typed passwords.**

- **`fte.py draft-binding`** drafts `mapping.json` from the case id in each test title, the step numbers and the
  assertion ids. What the names do not settle is listed and left out, never guessed.
- **`plan` says `REVISE_EXISTING_AUTOMATION`** when a script exists but its case or one of its files changed, and
  names what changed. Before, it said `AUTHOR_AND_EXECUTE`, as if nothing existed.
- **A test case that is out of date is its own answer.** A reviewed `TEST_CASE_DEFECT` gives INCONCLUSIVE with that
  reason (it was `FAILURE_NOT_DIAGNOSED`), a next step in the report, and a list in `finish`.
- **PBD → FTD → FTE → feedback, end to end** on a small synthetic project (`qualification/interop/ferramentoteca`),
  with its limits stated.
- FTD v2.9.0 fixture and observation round trip regenerated at the release tag: no contract change.
- Index and plan read each run's files once: with 1000 cases, 13.2 s to 2.2 s and 5.7 s to 1.5 s.
- The knowledge index no longer keeps a SQLite copy for text search: the query already had every entry in memory.
- Fix: the dependency closure finds packages that Node resolves through `NODE_PATH`. It was reported as incomplete.
- Contract: label variants of a control, setup outside the written steps, `MSYS_NO_PATHCONV`; corrected the claim
  that imported helpers are not hashed.
- **Report for people, not only for testers.** `report.html` was a wide table of codes. It is now one offline page
  that opens with a plain verdict, one block per test, what to do next and the steps of each test, in English,
  Portuguese and Spanish, light and dark. The verdict never says more than the verified results. Script and style are
  pinned by hash in the page's policy (`script-src` and `style-src` without `unsafe-inline`).
- FTD v2.9.0 candidate (`d39ce14`): the handoff plan reports selection scope (a selection is never a full-suite
  result), the execution schedule (mandatory predecessors as waits, unplanned and retired predecessors),
  consolidated checks, declared variant-row instances, restoration and fixture guidance. Malformed output fails
  closed. The v0.2.0 consumer accepted these packages but silently dropped these semantics.
- `fte.py checks`: per-check verdicts of consolidated cases from verified results only.
- `fte.py context` / `fte.py observe`: optional `ftd-project-context/1` consumer and local
  `ftd-execution-observation/1` writer. Round trip through FTD's own `contribute` recorded.
- Evidence: native actions per step, `STEP_NAVIGATES` signal and review-template actions (JF-01); declared vs
  observed actor (`fte:actor`, `ACTOR_NOT_OBSERVED`, `WRONG_ACTOR`) and per-instance execution context (JF-02).
  Reporter 0.3.0 records the browser channel.
- `fte.py doctor`: read-only native tool inventory.
- Qualification: Tallyhouse synthetic API (Q1), real Playwright `APIRequestContext` runs, independent review,
  13/13 against frozen gold. Harness: UTF-8 runner output on Windows, optional `FTE_BROWSER_CHANNEL`.
- FTD PM-32 Azure runner steps: `runner_step_offset`/`runner_trailing_steps` in `FTD_METADATA_V1` give each Azure
  step a role (SETUP, CANONICAL, CLEANUP). The definition join compares canonical steps only (it reported a false
  mismatch before) and oracle and check indexes stay canonical. A failed setup step is BLOCKED/INCONCLUSIVE, a
  failed cleanup step is a non-blocking residual-state note.
- Variant-row identity: a binding may declare `variant_row` (one of the case's declared rows); results, reviews,
  reports and CTRF keep one row per (case, point, row). A row result is never published as an Azure outcome.
- `fte.py handoff-cases`: local cases (`fte.local-cases.v1`) from a handoff, bound to `export_key` +
  `definition_digest`, for runs without Azure; results carry the `ftd` binding.
- Consolidated checks with `continue_after_failure: true`: a later check whose own oracle ran keeps its own PASS
  (no blocking flag or review objection on its steps); a second FAIL needs the reviewer's per-check diagnosis.
- Journal: `reconcile` event with a typed finding (NO_EFFECT_FOUND, EFFECT_FOUND_COMPENSATED, EFFECT_FOUND_KEPT,
  UNDETERMINED) and `external-effect certainty=UNCERTAIN`. An uncertain effect needs reconciliation even when the
  attempt ended; a kept or undetermined effect is MANUAL_RECONCILIATION_REQUIRED. The bare `reconciled=true` flag
  no longer releases a retry.
- Q-FTD dogfood: synthetic handoff (consolidated, no-continuation and two variant rows) run for real on Tallyhouse,
  independent review, 18/18 against frozen gold.
- Evidence security: credential-named call-log headers and JSON fields are redacted; literal destinations in the
  executed spec must be declared by `environment.allowed_origins` / `base_url_origin` (`UNDECLARED_DESTINATION`,
  `URL_CREDENTIALS_IN_SOURCE`).
- JF-01 journey control on real browser runs: a direct-address shortcut that replaces a required menu is
  runner-green and INCONCLUSIVE in FTE; the faithful spec FAILs on the missing link; the allowed direct route passes.
  Authoring rule: assert a required journey element before acting on it.
- `fte.py lanes` (`fte.lanes.v1`, `fte.resources.v1`): conservative lanes over isolated environments; undeclared
  or fixture-resetting instances are exclusive; predecessors and written global resources share a lane; SEQUENTIAL
  unless the calibrated saving is relevant. Real runs: shared-environment workers produce false failures on a
  correct build; calibrated planning chose sequential for this small corpus.
- Recovery qualification: a real lost-response run; a naive retry turns the orphan effect into a false failure
  (stock 4 vs 7), the journal refuses the retry until a typed reconciliation, then the retry passes natively.
- FTD PR #8 `119bb04` (S.41–S.44): the fixture is regenerated. `observe` applies FTD's attempt rule: a verdict lists
  readable attempts, a PASS ends `passed` and a FAIL ends `failed`. The round trip now runs at `119bb04` and records
  both commits; both producer gaps reported from FTE are confirmed fixed.
- Docs: PR #4, PR #5 and the adaptive assurance note are carried in under `docs/history/`.
- Automatic-first flow: `fte.py plan` (`fte.execution-brief.v1`) decides from the cases or an FTD handoff alone. It
  covers local cases, tools, qualified automation reuse, known failures per variant row, resume state from the
  journal, lanes and what needs a person. `fte.py finish` imports, splits checks, reports and refreshes knowledge.
  There are no profiles or modes. SKILL.md, the READMEs and `docs/instructions.md` now describe this flow; the
  other commands moved to `references/cli.md`.
- `fte.py knowledge` (`fte.knowledge.v1`): a derived execution knowledge index (one JSON file) over FTE's
  own runs and journals, with CURRENT/STALE re-derived from case digests and script hashes.
- Journal: `EFFECT_FOUND_ADOPTED` (an own effect that completes the attempt) and `certainty=UNCERTAIN` effects.
  Evidence and cleanup are accepted after `attempt-end`.
- Review template: `recorded_annotations`. The contract now explains `fte:actor`/`fte:build`, preconditions and
  `--automation-root`.
- Qualification: agentic A/B and agentic recovery, plus a smaller-model reviewer
  (`qualification/results/agentic-ab-2026-12-18.json`, `reviewer-haiku-2026-12-18.json`).
- `references/agent-roles.md`: vendor-agnostic responsibilities and what each needs from a model.
- Proportional review. Earlier independent reviews attest unchanged automation, so a clean replay is
  ASSERTION_VERIFIED without a new review. Failures, changes and flags still need one, and the review template
  lists only those instances. Attestations are receipted and regenerated on verification.
- `plan`:
  - matches reuse by `variant_row`, not by title, and names the mapping to replay;
  - reads the knowledge index once;
  - detects edited scripts through the automation root that `finish` records;
  - groups the needs-person output.
- Dependency-aware automation fingerprint. The reporter records, per spec, a static closure: transitive local
  imports, the runner config, package versions and the runner version. An inherited review needs equal,
  complete closures. A dynamic or unresolved import refuses inheritance (`ATTESTATION_REFUSED`), and knowledge
  re-hashes every closure file.
- `plan --handoff` accepts a pre-handoff FTD export package (for example v2.8), with FTD status deciding
  readiness and an FTE-derived revision.
- Merged `main`: upstream maintenance policy and the reporter fix for typed values (`ff0cc3a`).
- Evidence privacy (`scripts/playwright/redaction.cjs`), written from what Playwright 1.64 really reports. Typed values
  and credentials from the process environment are removed wherever they reappear; expected and received texts, object
  diffs, page HTML in call logs and assertion source lines are reduced to their shape; request headers are recorded by
  name unless they are plain; user info in URLs is dropped; cutting a long message happens after redaction. Numbers,
  booleans and element states stay. `FTE_EVIDENCE_VALUES=visible` keeps texts, for synthetic data only. The evidence
  has a `privacy` block: attachments not scanned and typed values that appear in titles. Evidence files written before
  this version may contain typed passwords: review them before sharing and change any real password they hold.
- Site: <https://soturine.github.io/functional-test-executor/>, in English and Portuguese, light and dark, with a real
  example report. It is published from `main` on every change; `AGENTS.md` says when to update it, the READMEs and
  the images.

## 0.2.0 (2026-12-07)

Qualified for local execution. Normative PASS/FAIL publication to Azure stays blocked. See
`docs/history/release-readiness-0.2.0.md` and `docs/release-notes-0.2.0.md`.

### Development candidate
- Agent-led/native-first/tool-native procedure; semantic keyword routing removed.
- FTD_METADATA_V1 initial readback support and structured request contract.
- Exact Test Point selection, stricter publication and evidence paths/digests.
- Native Playwright JSON importer (narrow supported path).
- Roadmap, upstream tool catalog and proposed qualification protocol.
- Live integration and actual agent-led qualification NOT_RUN.

### Corrective round
- Correct FTD metadata escape handling and reject conflicting suite snapshots.
- Native JSON runner pass no longer produces functional PASS. Hash binds all case fields.
- Dry-run approval bound to exact plan digest; reserve receipt before remote writes.
- Offline execution report with selected point accounting; claimed outcomes distinguished from verified results.

### Qualification round (branch `feat/v0.2.0-qualification`)

FTD v2.7.0 interoperability (release tag `v2.7.0`):
- `fte.py handoff` reads `ftd-execution-handoff/1`: re-derives `package_digest`, validates identity
  (`export_key` + `definition_digest`), maps eligibility to readiness, never executes a retired alias, and joins
  Azure cases by `ftd-key`. Definition drift is a DEFINITION_MISMATCH for review; neither side silently wins.
- FTD_METADATA_V1 additive keys: `blocking_question_refs` block execution (BLOCKING_QUESTION); `maintenance`
  lineage is surfaced as a signal. Malformed values are metadata issues.
- `ftd-key:adr:TC-NNN` (cases created by ADR rounds) is a valid Azure identity; it was reported as malformed.
- Consolidation on real FTD round output: the survivor is re-executed, the retired alias is not, and earlier
  results stay historical.
- v2.6.0 and plain manual cases are unaffected.

Interoperability:
- Shared Steps and Shared Parameters are fetched with GET and bound by revision into the case digest.
- Parameter iterations are separate instances.
- FTD metadata is versioned. Unknown versions and statuses fail closed.
- Readiness distinguishes NOT_RUNNABLE_PER_METADATA from METADATA_REQUIRES_REVIEW.
- Compatibility with FTD v2.6.0 is pinned by a producer-generated wire fixture.

Assertion-level evidence:
- The FTE Playwright reporter records steps, expect events, annotations, errors and source digests.
- `fte.binding.v2` binds every written step to one native step and every expected result to executed assertions.
- `fte.review.v1` is an independent semantic review bound to the case, automation and evidence digests.
- The objective checks reject empty, skipped, swallowed, tautological, out-of-path, wrong-target, wrong-build and stale evidence.
- FAIL requires a reviewed PRODUCT_DEFECT on a bound assertion.

Resumable execution and maintenance:
- An append-only, hash-chained execution journal decides safe case-level restarts.
- `plan-reexecution` compares case snapshots by facet and respects FTD lineage keys when present.

Publication:
- A durable operation journal and read-back reconciliation cover runs (plan-digest token), results (by Test Point), attachments (by SHA-256) and completion.
- Tested against a REST double only. Functional PASS/FAIL publication remains blocked.

Reports:
- Verified and claimed scope are separated.
- Headline counts: selected, attempted, completed, verified, unverified claims and retried.
- CTRF 0.3.0 export with `rawStatus` for lossy mappings. JUnit is deliberately not exported.

Fixes:
- A cleanup failure is never reported as BLOCKED.
- The CTRF export now has its required root fields.
- A review whose diagnosis is a string no longer crashes the decision.
- `fte.py` runs under `python -I` (isolated mode).
- `fte --version`; the version comes from one `VERSION` file (reporter, CTRF, SKILL).

Qualification:
- Real Playwright dogfood (Shelfwise): 36/36 instances matched frozen gold, 0 critical false PASS, 0 false FAIL.
- Held-out app (Appointly): 6/6 matched.
- Arms C/D/E compared on the same corpus.
- Deterministic replay of the committed evidence (2026-12-07).
- Assertiva 0.10.1 audit; its two unittest adapter limits are fixed in Assertiva 1.2.0 (verified).
- Cosmic Ray mutation testing of the decision module, with targeted tests for the gaps found.
- Suite on Windows 10 and Linux (Python 3.11, 3.12).
- Not run: live Azure, fresh-session activation, arms A/B/F, mobile and devices.
- See `docs/qualification-ledger.md`.

Documentation:
- Qualification ledger, release readiness, resumable handoff, security notes, reconciliation of PRs #1 and #2
  (PR #2 kept verbatim in `docs/history/`), and release notes in English and Portuguese.
