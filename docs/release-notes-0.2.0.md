# Functional Test Executor v0.2.0

[Português](release-notes-0.2.0.pt-BR.md)

FTE v0.2.0 makes functional verdicts evidence-bound. A green native runner is no longer a functional PASS:
every expected result must map to an executed assertion, and an independent review bound to the case,
automation and evidence digests must agree.

**Scope of this release: qualified for local execution.** Normative PASS/FAIL publication to Azure DevOps
stays blocked until a live, authorized qualification. Live Azure was not exercised.

## Highlights

- **Assertion-level Playwright evidence.** An FTE reporter records steps, expect events, errors and source
  digests (`fte.native-evidence.v1`). `fte.binding.v2` binds each written step to a native step and each
  expected result to executed assertions.
- **Independent semantic review.** `fte.review.v1` is bound by digest to the case, automation and evidence;
  a stale or non-covering review is refused.
- **Fail-closed decisions.** Empty, skipped, swallowed, tautological, out-of-path, wrong-target,
  wrong-build and stale evidence cannot become PASS. FAIL needs a reviewed product defect on a bound assertion.
  Earliest-failure diagnosis separates product FAIL from harness ERROR and BLOCKED.
- **Azure test identity.** Shared Steps and Shared Parameters are resolved by revision into the case digest.
  Parameter iterations are separate instances. Exact Test Point and configuration checks.
- **FTD interoperability.** FTD v2.6.0 metadata is pinned by a producer fixture. The FTD v2.7.0 candidate's
  `ftd-execution-handoff/1` is consumed by `fte.py handoff`: digest and identity checks, eligibility,
  blocking Questions, retired aliases, and an Azure join that reports definition drift instead of picking a winner.
- **Resumable execution and maintenance.** A hash-chained journal decides safe restarts. `plan-reexecution`
  selects cases to re-run after maintenance, by facet and FTD lineage.
- **Publication safety (still blocked for functional verdicts).** An operation journal and read-back
  reconciliation prevent duplicate writes after interruption. Tested against a REST double only.
- **Reports.** Verified and claimed scope are separated; CTRF 0.3.0 export.
- `fte --version`; one `VERSION` file; `fte.py` runs under `python -I`.

## Qualification (synthetic data only)

| Check | Result |
|---|---|
| Shelfwise dogfood, real Playwright (2026-12-06) | 36/36 matched frozen gold; 0 critical false PASS; 0 false FAIL; 9/9 defective-automation controls kept off PASS |
| Appointly held-out app (2026-12-06) | 6/6 matched, no runtime changes |
| Same corpus, v0.1.0 (`main`) | 21/36; 10 critical false PASS; 4 false FAIL |
| Same corpus, previous `develop` | 13/36; never PASS or FAIL |
| Deterministic replay (2026-12-07) | Holdout 6/6, identity controls 9/9; Shelfwise 34/36 with 2 points refused as REVIEW_STALE (fail-closed) |
| Mutation testing, decision module | 1069 mutants, 835 killed in the full run; 23 more killed by targeted tests; the other 211 reviewed and classified equivalent, with no open gaps and no runtime defect found |
| Platforms | Windows 10 (Python 3.12); Linux containers (Python 3.11, 3.12) |
| Assertiva | 0.10.1 audit passed; its unittest adapter limits are fixed in 1.2.0 (verified) |

The candidate was developed on the Shelfwise corpus; the held-out app is the less biased check.

## Known limitations

- Live Azure fetch and publication are not qualified; functional PASS/FAIL publication is disabled.
- The semantic reviewer was a subagent of the same model family as the automation author.
- Fresh-session activation and unassisted-agent baselines were not run.
- The FTD v2.7.0 handoff comes from an unreleased FTD commit (`5a26669`).
- Only Playwright is qualified. Mobile, IoT and physical devices are procedures only.

## Upgrading from 0.1.0

- Agent-claimed runner outcomes are no longer accepted as results. Import native evidence and add a review.
- Results are per Test Point (and per iteration), not per case.
- FTD metadata is versioned; unknown versions and statuses fail closed.

Full details: [CHANGELOG](../CHANGELOG.md) · [qualification ledger](qualification-ledger.md) ·
[release readiness](release-readiness.md).
