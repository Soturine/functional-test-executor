# Changelog

## 0.2.0-dev (unreleased)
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

Qualification:
- Real Playwright dogfood (Shelfwise): 36/36 instances matched frozen gold, 0 critical false PASS, 0 false FAIL.
- Held-out app (Appointly): 6/6 matched.
- Arms C/D/E compared on the same corpus.
- Assertiva 0.10.1 audit, plus Cosmic Ray mutation testing of the decision module.
- See `docs/qualification-ledger.md`.
