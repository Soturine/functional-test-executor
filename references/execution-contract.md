# Execution contract — 0.2.0 candidate

The selected, approved Azure Test Case (or explicitly selected local case) is the execution authority.
`fetch` preserves raw fields, normalized actions and expected results, revision, suite memberships, point
assignments, Shared Steps, Shared Parameters and FTD metadata. Structured `FTD_METADATA_V1` is protocol data,
not semantic authority. An unknown metadata version is reported as `FTD_METADATA_UNKNOWN_VERSION:Vn` and never
becomes READY. Compatibility with FTD is pinned in [FTD compatibility](ftd-compatibility.md).

## Instance identity

An execution instance is `(test_case_id, test_point_id, iteration)` at an exact case revision and
`case_digest` (`scripts/evidence.py:case_digest`, printed by `fte.py case-digests`). The point fixes the
configuration. A case in several suites is still one definition; nothing fans out implicitly. Two configurations
may legitimately disagree. Parameter iterations are separate instances. A case aggregates to PASS only when every
selected instance is PASS.

A binding may also declare `variant_row` (`{"matrix", "values"}`), one of the case's declared FTD variant rows.
The instance is then `(case, point, iteration, row)`; reviews and reports carry the row, and a row result is reported
locally only, never published as an Azure Test Point outcome. Undeclared rows are refused.

## Native Playwright path (binding `fte.binding.v2`)

1. The agent reads the case and writes automation with **one `test.step` per written step**. Each step's title
   starts with its step index (`"3: Submit the form"`). Each expected result is checked by an `expect` whose
   custom message carries an assertion id: `expect(row, '[A3.1] new book listed').toBeVisible()`.
   When the case requires a path (a menu, a link, a button the user must use), perform the step that way, never by
   a direct address, and assert the journey element before acting on it
   (`expect(link, '[A2.0] the menu offers Add a book').toBeVisible()`): a missing element is then an assertion
   contradiction (FAIL after review), not an action timeout (ERROR). Seen on a real run (JF-01 control).
2. Run the real runner with the FTE reporter beside the JSON reporter:
   `npx playwright test ... --reporter=list,json,<fte>/scripts/playwright/fte-evidence-reporter.cjs`.
   The reporter records attempts, the step tree (`hook`, `fixture`, `test.step`, `expect`, `pw:api`), errors,
   `skip` annotations, expect source lines, bound source files with SHA-256, and the runner version.
   Local paths are redacted. A handcrafted report is fabricated evidence.
3. Write the mapping. `fte.py draft-binding --cases C --evidence E --origin URL --out mapping.json` drafts it from
   the case id that starts each test title, the numbers of the `test.step`s and the assertion ids. What the names do
   not settle (a title without a case id, a variant row, a test that stopped early) goes to `draft.to_resolve` and
   is left out of the bindings. `--previous` completes a test that stopped early from an earlier mapping of the same
   script. The draft says which test ran for which case; the review still judges whether it is faithful.

```json
{"schema": "fte.binding.v2",
 "configurations": {"1": "standard", "2": "compact"},
 "environment": {"base_url_origin": "http://127.0.0.1:4310", "build": "shelfwise-1.4.0"},
 "bindings": [{"test_case_id": 2001, "test_point_id": 6001, "iteration": null,
               "case_digest": "<sha256>", "automation_sha256": "<sha256 of the spec file>",
               "file": "tc2001.spec.js", "title": "TC-2001 ...", "project": "standard",
               "steps": [{"index": 1, "native_step": "1: Sign in as LIB_ADA", "assertions": ["A1.1"]}]}]}
```

4. Ask an **independent** reviewer (not the author) to complete `fte.py review-template` as `fte.review.v1`.
   For every step and every assertion the reviewer gives `FAITHFUL` / `NOT_FAITHFUL` / `UNCERTAIN` with a
   rationale, sets `interception` to `NONE`/`ACCEPTED`/`REJECTED`, gives a verdict, and for a failure a
   diagnosis: `PRODUCT_DEFECT`, `HARNESS_DEFECT`, `ENVIRONMENT`, `TEST_CASE_DEFECT` or `UNKNOWN`. Each item is
   bound to `case_digest`, `automation_sha256` and `evidence_sha256`. Any change to the case, code or evidence
   makes it stale.
5. Import:
   `fte.py import-playwright --cases C --mapping M --evidence E --review R --automation-root DIR --root .fte`.

### Decision rules (runtime, objective)

| Outcome | Requires |
|---|---|
| PASS (`ASSERTION_VERIFIED`) | One attempt passed with no retry. Every written step maps to exactly one executed, non-skipped, non-empty native step in order. Every expected result has executed, non-literal assertions inside its step. No swallowed error, setup/global error or unreviewed interception. The observed target and build match. The automation is unchanged since the run. The review is present, independent, bound to the exact digests, covers everything and says PASS. |
| FAIL (`ASSERTION_VERIFIED`) | The earliest failure is a bound assertion inside its own step, with no blocking flag up to that step. The review is bound and independent, says FAIL and diagnoses `PRODUCT_DEFECT`. |
| ERROR | Harness defect, cleanup failure (never BLOCKED) or unclassified runner error. |
| BLOCKED | Reviewed `ENVIRONMENT` diagnosis of a dependency that prevented execution. |
| INCONCLUSIVE, reason `TEST_CASE_DEFECT` | Reviewed diagnosis: the case no longer describes this build (a renamed or removed control, a replaced rule). Neither a product failure nor a harness error; `finish` lists these cases to revise at their source. |
| INCONCLUSIVE | Anything else, including runner green without a covering review, flaky retry pass, stale or non-independent review, or reviewer disagreement. |
| SKIPPED / ABORTED | Runner skipped or interrupted. |

Flag codes (in `observed`): `EMPTY_STEP`, `STEP_SKIPPED`, `STEP_NOT_EXECUTED`, `STEP_ORDER_MISMATCH`,
`STEP_DUPLICATED`, `UNMAPPED_ACTION`, `UNMAPPED_NATIVE_STEP`, `ASSERTION_MISSING_FOR_EXPECTED_RESULT`,
`ASSERTION_NOT_EXECUTED`, `ASSERTION_OUTSIDE_STEP`, `UNBOUND_ASSERTION_ID`, `TAUTOLOGICAL_ASSERTION`,
`LITERAL_ASSERTION_UNBOUND`, `SWALLOWED_ERROR`, `SETUP_FAILED`, `CLEANUP_FAILED`, `RUNNER_GLOBAL_ERROR`,
`INTERCEPTION_UNREVIEWED`, `WRONG_TARGET`, `WRONG_BUILD`, `BUILD_NOT_OBSERVED`, `STALE_AUTOMATION`,
`AUTOMATION_CHANGED_AFTER_RUN`, `SHARED_STEPS_UNRESOLVED`, `ACTOR_NOT_OBSERVED`, `WRONG_ACTOR`, `FLAKY_RETRY_PASS`, `REVIEW_MISSING`, `REVIEW_STALE`,
`REVIEW_NOT_INDEPENDENT`, `REVIEW_STEP_NOT_FAITHFUL`, `REVIEW_ASSERTION_NOT_FAITHFUL`, `REVIEW_DIAGNOSIS_INVALID`.

The runtime does not judge semantics. It checks only that a review exists, is bound and independent, and covers
every step and assertion.

### Actions, actor and execution context (0.3.0 candidate)

- Each step record lists the native `pw:api` actions inside it. Playwright 1.64 titles them generically
  (`Navigate`, `Click`, `Fill "…"`, `GET`), without URL or target. A step containing a navigation gets the
  non-blocking `STEP_NAVIGATES` flag, and the review template shows `observed_actions` per step. Whether the case
  allows a direct route is the reviewer's judgment (step verdict), never a runtime rule.
- A binding may declare `"actor": "CLERK_A"` or a list for multi-actor cases (role or fixture aliases, never
  credentials). The automation annotates `fte:actor` after the system confirms who is acting. An undeclared
  observed actor is `WRONG_ACTOR` (blocking). A declared actor that never acted is `ACTOR_NOT_OBSERVED`, blocking
  only when the run completed.
- Each instance records `execution_context`: declared vs observed actor, build and target, native project,
  browser and channel, runner versions and attempts. What the run did not observe is `UNKNOWN`.
- API cases use the same contract through `APIRequestContext` (no browser): one isolated request context per
  actor, and oracles on persisted state read back, not on a status code alone.
- How to annotate (test-level annotations, written by the automation itself):
  `test.info().annotations.push({ type: 'fte:actor', description: 'CLERK_A' })` after the system confirms the actor
  (for example `/api/me`, or the signed-in name on screen), and `{ type: 'fte:build', description: <build id the
  system reports> }`, usually in a `beforeEach`.
- Preconditions and setup (reset, seed, sign-in that is not itself a step) go in hooks or fixtures, outside the
  numbered `test.step`s. A failure there is a setup failure (BLOCKED or INCONCLUSIVE), never a product FAIL.
- `--automation-root` is the directory that the bindings' `file` paths are relative to. Only those spec files are
  hashed as `automation_sha256`. The files they load (helpers, page objects, fixtures, the runner config) and the
  versions of the packages are hashed in the evidence as the dependency closure (see
  [attested automation](#attested-automation-proportional-review)). Give them to the reviewer with the spec.

### Same control, another label

A case may name a control whose label differs in the build ("Save" / "Save changes").

- Accept it as the same control only when its role, its place in the flow and its effect are the ones the case
  describes. A similar text alone is not enough: "Delete" and "Delete all" are two controls.
- Record it every time: annotate `{ type: 'fte:label-variant', description: 'case "Save" -> build "Save changes"' }`.
  The reviewer sees the annotation and decides.
- When no control in the build plays that part, do not look for a substitute. Let the step fail, and let the review
  diagnose `PRODUCT_DEFECT` or `TEST_CASE_DEFECT`.
- When the case leaves out the configuration (desktop, compact, a role), take it from the case text or from the
  project's own configuration and record where it came from. Do not run every combination on your own account.

### Shells on Windows

Git Bash rewrites arguments that look like Unix paths, also inside `docker exec`. Prefix that one command with
`MSYS_NO_PATHCONV=1`. When a required secret or variable is empty, stop before the run and name the variable, never
its value.

### Destinations and credentials in evidence (0.3.0 candidate)

The binding `environment` may declare `allowed_origins` (a list of origins) beside `base_url_origin`. The reporter
records every literal absolute URL of the executed spec as `ABSOLUTE_DESTINATION` with its origin only (user info,
path and query dropped). An origin outside the declared set gives the blocking flag `UNDECLARED_DESTINATION`; user
info in a URL gives `URL_CREDENTIALS_IN_SOURCE`. Helper modules and URLs built at run time are not seen, so this is a
review aid, not egress control: isolating the network stays the environment's job (e.g. a container with only the
declared target reachable).

### What the evidence records

The reporter removes before it saves (`scripts/playwright/redaction.cjs`). Typed values and credentials from the
process environment go wherever they reappear. Credentials in URLs, headers, JSON and form fields go by pattern;
request headers keep their name, and their value only when it is plain (`content-type`, `accept`, ...). Expected and
received texts, object diffs, page HTML in call logs and assertion source lines are recorded as shapes
(`"<text: 18 chars>"`, `<input value>`). Numbers, booleans, element states, locators, steps and lines stay.

- To diagnose a text mismatch, open the runner's own local output, or run with `FTE_EVIDENCE_VALUES=visible` when the
  data is synthetic. Typed values and credentials are removed in that mode too.
- Titles, actors, projects and files identify the test, so only credentials are removed from them. Do not put personal
  data or secrets in titles; `privacy.typed_values_in_titles` lists the titles that contain a typed value.
- `privacy.attachments_not_scanned` counts attachments. Playwright attaches `error-context.md` with a snapshot of the
  page on failure: review it, screenshots, traces, videos, HAR, storage state and raw runner reports before sharing.
- A free-text error thrown by the test (`throw new Error(...)`) keeps its words unless a typed value, an environment
  credential or a pattern matches. This is not complete secret detection.
- Evidence written before v0.3.0 may hold typed values. Search it locally for the values your tests use, delete or
  restrict what you do not need, and change any real password found.

### Legacy v1 bindings

`{"step_titles": [...]}` mappings with `--report` still import. Runner success and runner failure both stay
INCONCLUSIVE, as on develop.

## Optional FTD execution handoff

`fte.py handoff --handoff ftd-execution-handoff.json [--cases .fte/cases.json]` reads FTD's optional
`ftd-execution-handoff/1` package offline and writes `fte.handoff-plan.v1`. The package is untrusted data:

- it is validated, and its `package_digest` is re-derived;
- identity is `export_key` + `definition_digest`;
- retired cases and aliases are never executed;
- a blocking Question is a contract gap.

Joined to an Azure snapshot by `ftd-key`, any step-text difference becomes a discrepancy for FTD, and neither
version is executed until it is resolved. The handoff is never required: Azure cases with `FTD_METADATA_V1`,
or legacy manual cases, remain sufficient. See [FTD compatibility](ftd-compatibility.md).

The plan also carries (FTD v2.8–v2.9, all optional, malformed values refused):

- `scope`: `FULL_PACKAGE`, or `SELECTION` with mode, counts, the excluded inventory and the full package digest. A
  selection is never a full-suite result.
- `schedule`: phases (a recommendation), `waits` for mandatory predecessors (a case whose predecessor has not
  passed is BLOCKED, not FAIL), predecessors outside the package, unplanned cases and retired predecessors whose
  state must be restored explicitly.
- per case: `checks` with `continue_after_failure`, `execution_instances` (one per declared variant row, with
  `judged_with`; never a combination), `restoration` (`RESET_REQUIRED:*` signal), `cleanup`, and `fixtures` with
  human guidance.

`fte.py checks --handoff H --cases C --results R` splits a consolidated case into per-check verdicts using only a
verified result. Checks before the failure keep their PASS when their steps passed. After the failure:
`continue_after_failure: false` gives `NOT_EVALUATED_DEPENDENCY`; with `true`, a later check whose own oracle ran
(one bound execution, no blocking flag or review objection on its steps) keeps its PASS, and a later FAIL needs the
reviewer's per-check judgement (`checks: {claim_id: {verdict, diagnosis}}` in the review item) with a
PRODUCT_DEFECT diagnosis. An unverified PASS/FAIL gives INCONCLUSIVE. Azure runner setup/cleanup steps (PM-32) are
mapped back: `step_refs` stay canonical, `runner_steps` gives the Azure index.

`fte.py handoff-cases --handoff H --out C` writes `fte.local-cases.v1` local cases for a run without Azure: each
case is bound to `export_key` + `definition_digest`, carries its declared variant rows and handoff facets, and has
one local point. Results of such runs carry `ftd: {export_key, definition_digest}`; they are never published.

`fte.py context --context F [--handoff H]` validates an optional `ftd-project-context/1` document or slice and
binds it to the handoff. `fte.py observe` writes an `ftd-execution-observation/1` record locally. A RESULT
observation needs a verified result row. FTE never writes into FTD; FTD validates on `contribute`.

## Results

Results carry case ID, revision, test point, configuration, iteration, engine, status, verification level,
claimed status, steps, attempt statuses, flags, duration and artifacts. Statuses: PASS, FAIL, BLOCKED, ERROR,
MANUAL_REQUIRED, NOT_RUN, SKIPPED, INCONCLUSIVE, ABORTED. FAIL means a verified contradiction of a written
expected result, never just a runner failure.

## Lanes (`fte.lanes.v1`, plans only)

`fte.py lanes --cases C [--resources R] [--durations RESULTS...]` distributes execution instances (point x
iteration x declared variant row) over isolated environments. The agent declares `fte.resources.v1`:

- environments (`id`, `isolated`, `startup_seconds`), `concurrency_limit`, `lane_overhead_seconds`,
  `min_saving_ratio` (default 0.2) and `min_saving_seconds`;
- per instance: `uses` (`resource`, `access` read/write, `scope` ENVIRONMENT/GLOBAL), `resets_environment` and
  `estimated_seconds`. Durations of earlier results can be reused as estimates.

Rules:

- An undeclared instance is exclusive, and so is FTD `REQUIRES_FIXTURE_RESET`.
- Inside one environment, everything runs in sequence.
- A mandatory predecessor and the GLOBAL resources it writes keep the instances that share them in one lane.
- Lanes never exceed the isolated environments or the declared limit.
- SEQUENTIAL is recommended when estimates are missing or the saving is not relevant.
- Calibrate `lane_overhead_seconds` from a measured parallel run. A plan is not an execution and carries no verdict.

## Brief and knowledge (`fte.execution-brief.v1`, `fte.knowledge.v1`)

`plan` gives every selected instance one `next` action:

- `RECONCILE_FIRST`, `REIMPORT_EVIDENCE`, `CONTINUE_ATTEMPT`, `DONE`, `STALE_CASE_REVISION`: taken from the journal.
- `NEEDS_PERSON`: a blocking Question, a definition conflict, or a manual reconciliation.
- `NOT_NORMATIVE_PER_FTD`: for example EXPLORATORY_ONLY. The case may be explored, but never given a verdict.
- `REPLAY_QUALIFIED_AUTOMATION`, `REVIEW_AND_REUSE_CANDIDATE`: automation found in the knowledge index.
- `REVISE_EXISTING_AUTOMATION`: a script exists, but the case or a file it depends on changed. `outdated` names the
  script and what changed; revise it instead of writing another.
- `AUTHOR_AND_EXECUTE`: nothing to reuse.

The brief is advice with reasons, not authority. Replayed automation is still judged on its new evidence and its
review, and the agent may override any decision if it records why.

The knowledge index is derived and rebuildable. It is built from the cases, FTE's own results, bindings and
journals.

- A case entry is SOURCE_OF_RECORD.
- An automation entry is QUALIFIED only when its run was verified and its reviewer was independent. Otherwise it is
  a CANDIDATE.
- An entry goes STALE when the case digest changes, or the script or any file it depends on.

Observed results never change requirements, expected results or oracles.

### Attested automation (proportional review)

A review item's per-step and per-assertion fidelity verdicts depend on the case revision and the automation's bytes,
not on one run. `finish` reuses the independent reviews of earlier runs in the workspace as attestations. Each one
is listed in the receipt and regenerated on verification. An attestation applies only when all of these hold:

- the reviewer was independent;
- the review is bound to its own run's evidence;
- the reviewer did not refuse reuse (`attest_automation: false`);
- the case digest and the executed automation hash are the same.

Every bound step and assertion must still be attested FAITHFUL, and every deterministic gate still applies: target,
build, actor, destinations, flakiness and objective controls.

An attested, complete, unflagged run is PASS / ASSERTION_VERIFIED. An attestation never supplies a verdict or a
diagnosis: a failure still needs its own review, and the template lists only what needs one.

The spec alone is not the automation. The dependency closure (files loaded through relative imports, the runner
config and package versions) must be complete and equal in both runs, or the attestation is refused with the reason:
`NO_DEPENDENCY_CLOSURE`, `DEPENDENCIES_INCOMPLETE` or `DEPENDENCIES_CHANGED`. A dynamic import, or a package that
cannot be found, makes the closure incomplete. Known limits: a package patched in place with the same version, and
files read at run time (`fs`), are not seen.

### Older FTD output

An FTD export package without an execution handoff (for example v2.8 `azure-export-package.json`) is accepted by
`plan --handoff`:

- Steps and expected results are kept verbatim.
- FTD's status decides readiness: READY means execute; BLOCKED_* and NEEDS_REVIEW need a person; EXPLORATORY and
  unknown statuses are non-normative.
- The package has no `definition_digest`, so the revision is FTE-derived (`fte-derived:`) and is never presented as
  FTD's.

## Interruption and retries

`fte.py journal init|record|status` keeps an append-only, hash-chained journal (`fte.journal.v1`). Events:
`attempt-start`, `setup-done`, `external-effect`, `evidence`, `native-complete`, `result-materialized`,
`cleanup`, `attempt-end`, `reconcile`. `status` derives a conservative next action per instance (`EXECUTE`,
`SAFE_CASE_RESTART`, `REIMPORT_EVIDENCE`, `RECONCILE_BEFORE_RETRY`, `MANUAL_RECONCILIATION_REQUIRED`,
`CLEANUP_FAILED_REVIEW_RESIDUAL_STATE`, `STALE_CASE_REVISION`). An `external-effect` with `certainty=UNCERTAIN`
(response lost, timeout) needs a `reconcile` event even when the attempt ended. The agent reads the system of record
and records `finding` and `observed`:

- NO_EFFECT_FOUND or EFFECT_FOUND_COMPENSATED release a retry.
- EFFECT_FOUND_ADOPTED (the effect is the attempt's own intended one) gives `CONTINUE_ATTEMPT`: go on from the
  read-back, never retry. It is DONE once ended.
- EFFECT_FOUND_KEPT and UNDETERMINED give `MANUAL_RECONCILIATION_REQUIRED`.

The runtime never decides the system state. `evidence` and `cleanup` may be recorded after `attempt-end`; each
evidence event names one file inside the evidence root. Restart is case-level only, and only when no external effect or fixture state may remain. A later success never replaces an earlier failed attempt.

## Maintenance (`fte.reexecution-plan.v1`)

`fte.py plan-reexecution --before OLD --after NEW --results R` compares snapshots by facet (actions, oracle,
preconditions and data, parameters, shared steps, fixture and execution, readiness metadata, points). It decides
per case: `UNCHANGED`, `REVISED_REEXECUTE`, `POINTS_CHANGED_EXECUTE_NEW`, `NEW_EXECUTE`, `REMOVED_KEEP_HISTORY`,
or, when FTD metadata declares lineage, `CONSOLIDATED_DO_NOT_EXECUTE`, `RETIRED_ALIAS_DO_NOT_EXECUTE`,
`HISTORICAL_ONLY_NOT_INHERITED` or `DUPLICATE_IDENTITY_REVIEW`.
A result stays bound to the revision it executed. A corrected case never inherits an older PASS.

## Publication (`fte.publication-receipt.v2`)

Publication requires all of the following:

- an unchanged reviewed plan digest (`--approve --approved-digest`);
- the current remote revision;
- the exact organization, project and plan;
- reviewed attachments with SHA-256, confined to the evidence root;
- a journal of every write.

Recovery after a lost response or an interruption adopts what already exists, by read-back:

- the run is found by the token `fte:<plan_sha[:16]>` in its name;
- results are matched by Test Point;
- an attachment is skipped when its `sha256:` comment is already present;
- the run is completed only if it is not already completed.

A conflicting remote result stops publication.

**Functional PASS/FAIL publication stays disabled** (`NORMATIVE_PUBLICATION_ENABLED = False`) even for
`ASSERTION_VERIFIED` results. Enabling it needs separate approval after live, authorized Azure qualification.
All publication tests use a REST double. No live Azure write has been made.
