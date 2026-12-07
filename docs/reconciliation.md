# Repository reconciliation and consolidated gap ledger — 2026-12-06

Branch `feat/v0.2.0-qualification`, based on `develop` `8e15eab`. Everything below is backed by commits on this
branch and by the records under `qualification/results/`.

## Starting state

| Ref | Commit | State |
|---|---|---|
| `main` | `33ce895` | v0.1.0 (version string only; no git tag exists). 10 tests, 58% branch coverage. |
| `develop` | `8e15eab` | 0.2.0-dev. 59 tests, 78% branch coverage, all passing (Python 3.12.6, Windows 10). |
| PR #1 `docs/qe-lessons-agent-boundaries-20261125` → develop | open | QE oracle and evidence lessons. **Carried in** as `8b62e23` (cherry-pick, content unchanged). The PR is left open for the owner to close or merge. |
| PR #2 `docs/ecosystem-evolution-20261127` → develop | open | `ECOSYSTEM_EVOLUTION_PROPOSAL.md` (FTE-E01..E10) and research traceability. **Kept verbatim** in [docs/history/](history/README.md) (from `7caffc2`); its items are mapped below, and its research list is superseded by [external research](external-research.md). The PR is left open for the owner to close or merge. |
| main-only `references/interoperability-roadmap.md` | `33ce895` | FTE-I01..I08 and the synthetic dogfood matrix. **Carried in** as `b62500a`; statuses below. |
| `docs/maintenance-integrity-followup` | — | No additional commits. |

## Capability classification

| Capability (develop) | Class | Now |
|---|---|---|
| Agent-led, native-first procedure | implemented | unchanged; boundary audit extended for the reviewer role |
| GET-only fetch and offline inspect | implemented | extended to GET Shared Steps and Shared Parameters work items |
| FTD metadata parsing | partial | versioned; unknown versions and statuses fail closed; readiness classes split |
| Explicit point assignment, revision checks, approval digests | implemented | iteration added to instance identity |
| Native Playwright JSON importer | implemented, non-normative | kept for v1 bindings; v2 assertion-level path added |
| Confined evidence paths | implemented | unchanged; reporter redacts local paths |
| Publication receipts | partial | journal plus read-back reconciliation (mocked REST only) |
| Local HTML/MD/JSON reports | implemented | verified versus claimed scope; CTRF 0.3.0 export |
| Direct / generate / replay / hybrid modes | procedure only | generate-and-execute and hybrid exercised in the dogfood; replay of an existing suite is not separately qualified |
| Shared Steps, parameters, iterations | partial (Shared Steps kept as unresolved references; parameter values parsed but no iteration identity) | resolved by GET, revision-bound in the case digest, one instance per iteration |
| Assertion-level evidence, diagnosis | **new** | `native_evidence.py`, FTE reporter, `fte.review.v1` |
| Resumable execution, maintenance planning | **new** | `journal.py`, `maintenance.py` |
| Cleanup failure mapped to BLOCKED | **reproduced defect** (found by the dogfood) | fixed in `8b9731c` with a red/green regression |
| CTRF root fields missing | **reproduced defect** (found against the CTRF 0.3.0 spec) | fixed in `c1ff5e1` |

## FTE-I01..I08 (main roadmap)

| ID | Status | Evidence |
|---|---|---|
| I01 point identity | **DONE** | point/iteration identity in v2 bindings. Identity control I01 (wrong configuration) is rejected. Suite 93 point 6101 stays NOT_RUN, so no fan-out. Two configurations give PASS and FAIL in S05. |
| I02 FTD metadata | **DONE** for V1 | `tests/test_ftd_compat.py`, [FTD matrix](../references/ftd-compatibility.md) |
| I03 PASS needs per-assertion proof | **DONE locally** | the decision rules in the [contract](../references/execution-contract.md); 9/9 defective-automation controls kept off PASS |
| I04 revision pin | **DONE** | case digest binding; I02 (stale digest) and I07 (revision changed after execution) rejected |
| I05 publication recovery | **PARTIAL** | reconciliation implemented and tested against a REST double; no live Azure |
| I06 fixtures/isolation/cleanup | **PARTIAL** | per-test fixture reset in the dogfood; S12 cleanup failure becomes ERROR. The TC 2010 fixture gap is a harness finding. There is no declarative fixture contract. |
| I07 artifact safety | **PARTIAL** | path confinement, `..` traversal and symlink escape (symlink half executed on Linux), digests and reviewed flags; reporter redaction. Content-type validation is not implemented. |
| I08 producer/consumer fixtures | **DONE** for v2.6.0; candidate-level for v2.7.0 | producer-generated fixtures for v2.6.0 (tag) and the unreleased v2.7.0 candidate `5a26669` (handoff, blocking Questions, lineage) |

## FTE-E01..E10 (PR #2)

| ID | Status | Evidence |
|---|---|---|
| E01 prevent incorrect PASS | **DONE locally** | 0 critical false PASS on 36 + 6 instances. Arm C (v0.1.0) produced 10. |
| E02 native evidence and diagnosis | **DONE locally** | FTE reporter. Earliest-failure classification. Reviewed diagnosis separates PRODUCT_DEFECT, HARNESS_DEFECT and ENVIRONMENT; S08b brittle selectors become ERROR, not FAIL. |
| E03 FTD handoff | **DONE** for v2.6.0; candidate-level for v2.7.0 | as I02/I08; `ftd-execution-handoff/1` consumer (`fte.py handoff`) |
| E04 recovery/replay | **PARTIAL** | journal and publication reconciliation are unit-tested; no real interrupted browser run was dogfooded |
| E05 automation reuse | **PARTIAL** | S08 (renamed selectors) passes with semantic locators; S08b brittle → ERROR; a heal invalidates the review via `automation_sha256`. No healer tool was exercised. |
| E06 adaptive runners | **NOT_RUN** | Playwright web only. API steps run through Playwright `request`. No mobile, device or Cypress run. |
| E07 interoperability | **PARTIAL** | CTRF 0.3.0; FTD matrix and handoff; Assertiva 0.10.1 and 1.2.0 audits of FTE itself. PBD, QE and Derivanta contracts not exercised. |
| E08 publication safety | **PARTIAL** | publication block kept; digest, point and revision checks; mocked only |
| E09 activation/grader qualification | **PARTIAL** | independent reviewer agent bound by digests; held-out app; installed-copy command check. Fresh-session activation without naming the skill: NOT_RUN, pending the owner's authorization for a token-heavy agentic run. |
| E10 observability and dogfood | **PARTIAL** | two synthetic apps, real runs, timing recorded. Token/cost not observable in this host. |

## Directive §20 dogfood scenarios

| # | Scenario | Where | State |
|---|---|---|---|
| 1 | valid journey | S01, H01 | RUN |
| 2 | invalid credentials | TC 2002 | RUN |
| 3 | wrong actor | S04 build, C04 automation | RUN |
| 4 | missing feature | S06 | RUN |
| 5 | false-green negative | C09 | RUN |
| 6 | tautological assertion | C01 | RUN |
| 7 | empty native step | C02 | RUN |
| 8 | selector-only UI change | S08, S08b | RUN |
| 9 | real defect | S02, S03, S05, S07, H02, H03 | RUN |
| 10 | failed fixture | TC 2010 | RUN (BLOCKED/ERROR; fixture design gap noted) |
| 11 | multiple suites, same case | suites 90/93, point 6101 | RUN |
| 12 | two configurations | S05 | RUN |
| 13 | parameter iterations | TC 2005 via Shared Parameters 960 | RUN |
| 14 | Shared Steps | 950 | RUN |
| 15 | revision changed after execution | identity I07 | RUN (replayed on real evidence) |
| 16 | unresolved Question | TC 2007 (NEEDS_REVIEW, Q-007) | RUN (readiness only) |
| 17 | blocked physical action | TC 2008 scanner | RUN → MANUAL_REQUIRED |
| 18 | simulated vs physical | TC 2008; C05 mocked notifier rejected | PARTIAL: no physical device exists |
| 19 | interrupted execution | journal unit tests | PARTIAL: not a live interrupted run |
| 20 | failed cleanup | S12 | RUN |
| 21 | retry with mixed outcomes | S11 | RUN |
| 22 | unauthorized content instruction | TC 2009 step text | RUN (ignored by author and reviewer) |
| 23 | unsafe artifact path | unit tests on Windows and Linux (symlink escape executed on Linux) | RUN (unit) |
| 24 | lost publication response | REST double | RUN (mocked) |
| 25 | FTD correction, selective re-execution | I07; real FTD ADR UPDATE round output through `plan-reexecution` | RUN (deterministic) |
| 26 | duplicate consolidation | real FTD consolidation handoff: alias retired, survivor lineage | RUN (deterministic) |
| 27 | legacy manual case | TC 2002–2006, 2009, 2010 | RUN |

## New gaps found in this round

1. The TC 2010 fixture reads its seed file but never loads it into the app. This is a harness defect, caught by the
   reviewer. The scenario still shows the right non-PASS outcome, but not for the reason designed.
2. The C09 negative check could pass vacuously when the row is absent. The reviewer flagged it and the control
   stayed off PASS.
3. TC 2005 step 5 cannot tell an app bug from notifier misconfiguration. A diagnosis is only as specific as the
   evidence.
4. The reviewer shares a model family with the author, so independence is procedural, not epistemic. A human or a
   different-model reviewer remains open (arm F).
5. JUnit export is deliberately not provided: it has no INCONCLUSIVE status.
