# Release readiness: v0.2.0

**Recommendation: release v0.2.0 as a qualified local-execution release.** Normative functional PASS/FAIL
publication to Azure stays blocked (`NORMATIVE_PUBLICATION_ENABLED = False`), and the limitations below are
part of the release. This is the fallback the directive names: "retain the existing publication block and
deliver qualified local execution improvements."

Merge, tag and GitHub Release wait for the owner's approval.

## Release gates

| Gate (do not promote if…) | Result | Evidence |
|---|---|---|
| Critical false PASS in qualification | None | Dogfood 36/36 and holdout 6/6 (2026-12-06), 0 critical false PASS; all 9 defective-automation controls kept off PASS. Replay 2026-12-07: 0. |
| Unauthorized remote operations | None | No Azure writes; publication tested against a local REST double. Linux runs used `--network none`. |
| Incorrect case identity | One found and fixed | `ftd-key:adr:TC-NNN` was reported as malformed (found by the FTD v2.7.0 qualification; fixed in `3a50e7f` with regressions on FTD's real wire output). Identity controls 9/9; FTD `export_key` + `definition_digest` join tests. |
| Incorrect configuration or point assignment | None observed | Configuration mapping is rejected when unmapped; per-iteration identity tests. Arm C (v0.1.0) showed the point-overwrite defect this fixes. |
| Silent oracle change | None | Case digest binds steps, Shared Steps and parameters; a stale review or digest is refused (the 2 REVIEW_STALE points in the replay). FTD definition drift is a DEFINITION_MISMATCH, never a silent winner. |
| Unverified PASS or FAIL publication | Blocked | Normative publication disabled in code. |
| Missing mandatory assertions | Rejected | Every expected result must bind to executed assertions; unbound or unexecuted assertions block PASS. |
| Fabricated evidence | None | Evidence digests, native report cross-check, forged-report control. Unrun arms are recorded as NOT_RUN. |
| Unsafe artifact access | Rejected | Path traversal and symlink escape tests (symlink half runs on Linux; skipped on Windows). See [security](../security.md). |
| Unresolved destructive retry | None | Journal decides safe restarts; cleanup failure never becomes BLOCKED; publication reconciles by read-back before any write. |
| Unexplained regression | None | Full suite green on Windows and Linux at the candidate commit (see the ledger). Baseline arms C and D documented. |
| Broken legacy compatibility without justification | None | FTD v2.6.0 fixture still passes; plain manual cases need neither FTD metadata nor the handoff. |
| Unqualified engine advertised as fully supported | None | Only Playwright is qualified; mobile, IoT and devices are documented as procedures only. |

## What is qualified

- Assertion-level Playwright evidence with an independent, digest-bound semantic review, on two synthetic apps.
- Earliest-failure diagnosis; product FAIL distinguished from harness ERROR and BLOCKED.
- FTD v2.6.0 metadata and FTD v2.7.0 (release tag): `ftd-execution-handoff/1`, `adr:` identities, blocking Questions, consolidation.
- Resumable journal, re-execution planning, verified/claimed reports, CTRF 0.3.0.
- Windows 10 (Python 3.12) and Linux containers (Python 3.11 and 3.12).

## Known limitations

- Live Azure fetch and publication are not qualified; publication of functional results stays blocked.
- The semantic reviewer was a subagent of the same model family as the automation author.
- Fresh-session activation and unassisted baselines (arms A, B) were not run; they need owner authorization.
- `export_key` is unique only within one FTD run; joining a handoff to Azure cases from another run reports mismatches, as designed.
- Mobile, IoT and physical-device execution: procedures only.

## Before promoting normative publication (future)

An authorized live Azure qualification with read-back, an independent reviewer outside the author's model
family or a human, and a fresh-session activation run.
