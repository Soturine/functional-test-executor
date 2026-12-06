# FTD interoperability and execution integrity roadmap

Status: originally proposed against v0.1.0 (main). Current per-item status and evidence are in [the reconciliation ledger](../docs/reconciliation.md#fte-i01i08-main-roadmap); the synthetic dogfood below was executed as `qualification/dogfood/`. Keep Azure Test Case as execution authority and the four checkpoints FETCH, RUNNABLE, EXECUTION and PUBLISH. No proprietary data or external environment is needed.

## Prioritized gaps

| ID | Priority | Evidence in current runtime | Acceptance criteria |
|---|---|---|---|
| FTE-I01 | P0 | scripts/ado.py resolve_point_assignments returns every point if configuration is omitted; scripts/fte.py validate_results rejects duplicate case IDs regardless of configuration. | Execution identity includes project/plan, case ID, case revision and exact selected point/configuration. Two configurations may yield different verdicts. No implicit fan-out; never publish to an unexecuted point. Multiple suite memberships do not justify copying a verdict. |
| FTE-I02 | P0 | normalize_case preserves tags and flattened Description but does not decode FTD_METADATA_V1. | Parse and validate versioned metadata from HTML before flattening, preserve raw provenance; recognize explicit blocked/review/exploratory states, automation readiness, questions, blockers and layer/tool hints. Missing, conflicting or unknown metadata must not silently become READY. Legacy manual Azure cases remain supported. |
| FTE-I03 | P0 | validate_results checks FAIL step ID but accepts PASS without per-step proof. | PASS requires evidence of every required written assertion for the exact executed variant. Missing/ambiguous oracle or setup is not PASS; engine errors remain ERROR. Exploratory observations must not become normative verdicts. Distinguish not attempted from attempted BLOCKED. |
| FTE-I04 | P0 | Normalized cases have no explicit revision pin and publish does not re-read the selected revision/points. | Freeze execution snapshot and case/step digest; before publish verify target, revision and exact point assignment. On changed definition or configuration stop/review, preserve prior evidence; no silent rebase. |
| FTE-I05 | P0 | cmd_publish creates a run and posts results without durable per-operation recovery; attachment mapping falls back to response position. | Explicit approved target and dry-run with exact points; durable receipts and safe resume after partial or uncertain writes; never attach to guessed result by position; reconcile run/result IDs. Repeated publish must not duplicate completed results. |
| FTE-I06 | P1 | Input contract is mostly text, with no explicit structured setup/cleanup or variant routing. | Consume approved fixture contracts, configuration applicability, request contracts and safe resource requirements. Use local allowlisted fixtures, verify cleanup and isolation; route physical/manual actions honestly. API/DB/load adapters are optional capabilities, not existing support. |
| FTE-I07 | P0 | Artifact validation primarily checks existence and suffix. | Check approved artifact root, content sensitivity, symlinks/path traversal and exact association to execution identity; redact or omit unsafe attachments, never upload credentials. |
| FTE-I08 | P1 | Current tests exercise normalization and basic outcome mapping, not the complete producer-to-consumer contract. | Add versioned synthetic FTD-generated Azure field fixtures, legacy cases and unknown-version tests. Pin contract compatibility and test malformed XML/HTML, missing fields and pagination. |

Do not infer requirements from application code, PRDs or previous results during execution. A human can resolve an ambiguity in the Test Case through the approved design workflow; the executor cannot repair the oracle itself.

## Synthetic dogfood matrix

Use a fictional library lending application with standard and compact UI, synthetic users/items, an isolated local database and a mock notification service. Use fake REST responses and a local browser harness; live Azure qualification only in a separately authorized disposable project.

| Scenario | Expected proof |
|---|---|
| Same case in two suites, same configuration, different points | Fetch deduplicates definitions; execution selects explicit point(s); no accidental result fan-out. |
| Same case in two configurations | Execute each separately; one PASS and one FAIL may coexist; attach evidence only to its matching result. |
| Blocked and review metadata; unknown metadata version | No automatic execution or invented PASS; explain blocker and retain provenance. |
| Missing feature / negative scenario | Missing positive control cannot pass an acceptance assertion simply because the feature is absent. |
| Missing fixture or physical resource | Not attempted / BLOCKED / MANUAL_REQUIRED as appropriate; no fabricated device evidence. |
| Failure, engine crash, skipped assertion | FAIL, ERROR and incomplete execution remain distinct; PASS with unobserved assertions is rejected. |
| Case revision changes after execution | Publication refuses stale or misbound result; evidence preserved for review. |
| Timeout during run/result/attachment POST and retry | Reconcile exact IDs and receipts; no duplicate or misbound result. |
| Untrusted artifact path and sensitive log | Reject or sanitize; no accidental attachment outside authorized root. |
| Real local Playwright journey with isolated fixture | Capture objective step evidence and cleanup; validate round-trip using synthetic FTD metadata. |

## Exit criteria

Implement the smallest compatible changes, retain the existing checkpoints and run targeted red/green regressions plus the full suite. Record exact code versions, commands, executed cases, evidence, limitations and actual before/after outcomes. Never claim a live or independent dogfood from mocked tests alone. No new release until qualified. See [execution contract](execution-contract.md) and [skill instructions](../SKILL.md).
