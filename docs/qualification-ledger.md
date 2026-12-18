# Qualification ledger and exit criteria

Status describes recorded evidence, not aspiration. Each row names the record or test that supports it.
`NOT_RUN` means no evidence exists; it is never counted as a pass. All fixtures are synthetic.

Records live in [`qualification/results/`](../qualification/results/). The dogfood (2026-12-06) and holdout
(2026-12-06) records are the historical executions. The 2026-12-07 replay re-decided their committed evidence
with the candidate runtime; it is not a new execution.

| ID | Exit criterion | Status | Evidence |
|---|---|---|---|
| M0 | Audit agent/runtime boundaries; upstream reuse, license and version decisions | DONE | [reconciliation](reconciliation.md), [external research](external-research.md), [boundaries](agent-runtime-boundaries.md) |
| M1 | Fresh host installs the skill and completes a natural-language request; no semantic bypass, fixed model or fabricated evidence | PARTIAL | Installed-skill check from a `git archive` copy (frontmatter, links, all subcommands, offline commands). Generate-and-execute and hybrid exercised in the dogfood. **Fresh-session activation without naming the skill: NOT_RUN** (token-heavy agentic run, awaiting owner authorization). |
| M2a | FTD producer wire round-trip; managed, legacy and plain manual cases; exact point and revision; malformed metadata | DONE | `tests/test_ftd_compat.py` (v2.6.0 producer fixture), `tests/test_ftd_handoff.py` (v2.7.0 release tag, including `adr:` identity and a real consolidation round), [matrix](../references/ftd-compatibility.md) |
| M2b | Shared Steps, parameters, per-iteration results, exact plan approval, read-back; no duplicate writes after interruption | PARTIAL | Fetch and publication reconciliation tested against a REST double. **Live Azure: NOT_RUN** (no remote writes authorized). |
| M3a | Real native runner with command, code, environment and exit receipt and assertion events; empty steps and tautological assertions cannot become PASS | DONE (local) | Shelfwise dogfood 36/36 (2026-12-06); 9/9 defective-automation controls kept off PASS; `tests/test_assertion_evidence.py` |
| M3b | Independent review separates product FAIL from harness ERROR/BLOCKED on correct and faulty builds | DONE (local) | Dogfood and Appointly holdout 6/6 (2026-12-06), including the cancel-noop faulty build. Reviewer: independent subagent, same model family (limitation recorded). |
| M4 | Replay bound to oracle, tool version, configuration and fixture; isolation, retries, resume | PARTIAL | Deterministic replay 2026-12-07 (34/36 + 6/6 + identity 9/9; the 2 S02 points refused as REVIEW_STALE, fail-closed); journal and retry tests. Interrupted live run not dogfooded. |
| M5 | Direct, manual, hybrid, API, mobile, IoT; physical vs simulated evidence | PARTIAL | Web and API through Playwright; hybrid with a manual step (MANUAL_REQUIRED). **Mobile, IoT, physical devices: NOT_RUN** (no tools in this environment). |
| M6a | Full denominator and offline reports; verified vs claimed; exports | DONE | `tests/test_reporting.py`; CTRF 0.3.0 with required root fields. JUnit deliberately not exported. |
| M6b | FTD/PBD trace, Assertiva evidence contract, QE feedback, Derivanta via versioned artifacts | PARTIAL | FTD handoff consumer; Assertiva 0.10.1 audit and 1.2.0 recheck (2026-12-07). PBD, QE and Derivanta exchanges: NOT_RUN. |
| M7 | Independent holdout, baseline comparison, Windows/Linux, privacy, mutation; zero critical false PASS | PARTIAL | Holdout 6/6; arms C/D/E (2026-12-06); Windows and Linux suites; [security](security.md); mutation (below). **Arms A (agent without FTE), B (runner-only gate), F (human expert): NOT_RUN.** |

## 2026-12-18 integration branch

Recorded in the [implementation ledger](implementation-ledger.md): FTD v2.9.0 candidate producer fixture and
observation round trip; Tallyhouse API Q1 (13/13 against frozen gold, independent same-family review); full suite
on Windows with Python 3.11.18 and 3.12.10. Linux containers were not re-run this round (CI runs on push).

## Comparison arms (same 36-instance Shelfwise corpus)

| Arm | Matches | Critical false PASS | False FAIL |
|---|---|---|---|
| C: v0.1.0 (`main` 33ce895), agent-claimed outcome + validate | 21/36 | 10 | 4 |
| D: `develop` 8e15eab, native import only | 13/36 | 0 | 0 (never PASS or FAIL) |
| E: candidate | 36/36 | 0 | 0 |

The candidate was developed on this corpus, so arm E is biased upward; the held-out Appointly record is the
less biased check.

## Mutation testing (decision module `scripts/native_evidence.py`)

Cosmic Ray 8.7.0, full run on `8c5c002` (record `mutation-2026-12-07.json`): 1069 mutants, 835 killed
(78.1 %), 234 survived. Every survivor is classified individually:

| Survivor category | Count |
|---|---|
| Equivalent: postponed type annotations | 155 |
| Equivalent by construction (single-element lists, set vs list size, ordering facts) | 22 |
| `is` on interned strings and small ints | 21 |
| Killed afterwards by targeted tests in `59ff308` (re-applied, not a full re-run) | 8 |
| Reviewed (open gaps, closed-vocabulary order, `is` identity: 49): killed by targeted tests in `67275bb` | 15 |
| Reviewed: accepted as equivalent, each with its reason in the record | 34 |

The targeted review prioritised survivors that could affect identity, evidence integrity, mandatory assertions,
Test Point selection, configuration, retries or result classification. It found no runtime defect and changed no
gate. No mutation-score target is set. Residual assumption: equivalences over the reporter's category and
Playwright's status vocabularies; forged evidence outside them stays non-PASS.

History: 1090/478 survivors on `83c5de7` → 377 after new tests → 1069/307 after the `decide()` refactor →
1069/234 → 211 survivors, all classified equivalent.

## Platforms

Full suite at the release candidate commit (record `platform-2026-12-07.json`): Windows 10 with Python 3.12,
and Linux containers (`python:3.11-slim`, `python:3.12-slim`, no network, read-only `git archive` copy). The
symlink-escape test is skipped on Windows (no link privilege) and runs on Linux. CI (Linux) is green on every push.

## Open blockers to normative PASS/FAIL publication

- No authorized live Azure qualification. `NORMATIVE_PUBLICATION_ENABLED` stays `False`.
- The semantic reviewer was the same model family as the automation author.
- No fresh-session activation evidence and no unassisted-agent baseline (arms A and B).
- Mobile, IoT and physical-device execution are procedures only.

Use the [protocol](../benchmarks/protocol.md). A green unit suite is necessary but not sufficient for closure.
