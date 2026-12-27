# Changelog

## Unreleased

- Site: <https://soturine.github.io/functional-test-executor/>, in English and Portuguese, light and dark, with a real
  example report. It is published from `main` on every change; `AGENTS.md` says when to update it, the READMEs and
  the images.
- Playwright evidence reporter: values typed by a test (fill, type, insert, press sequentially) are no longer recorded
  in step titles or call logs. Evidence files written before this fix may contain typed passwords: review them before
  sharing, and change any real password they hold.

## 0.2.0 (2026-12-07)

Qualified for local execution. Normative PASS/FAIL publication to Azure stays blocked. See
`docs/release-readiness.md` and `docs/release-notes-0.2.0.md`.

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
