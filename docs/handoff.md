# Resumable handoff

State of the v0.2.0 qualification work, for whoever continues it. Everything here is reproducible from the
repository; nothing depends on a private workspace.

## Where things are

- Branch `feat/v0.2.0-qualification`, implementation PR to `develop`. `main` is v0.1.0 (`33ce895`).
- Release candidate 0.2.0 (`VERSION`). Merge, tag `v0.2.0` and GitHub Release wait for the owner's approval.
- PR #1 is carried in as `8b62e23`. PR #2's documents are kept verbatim in [history](history/README.md); its items
  are mapped in [reconciliation](reconciliation.md). Both PRs are left open for the owner.

## Evidence and how to reproduce it

| What | Record | Reproduce |
|---|---|---|
| Unit and contract suite | ledger, Platforms | `python -m unittest discover -s tests` |
| Shelfwise dogfood (historical) | `qualification/results/dogfood-2026-12-06.json` | `qualification/dogfood/README.md` (needs Node and Playwright 1.64.0) |
| Appointly holdout (historical) | `qualification/results/holdout-2026-12-06.json` | `qualification/dogfood/holdout/run_holdout.py` |
| Deterministic replay | `qualification/results/replay-2026-12-07.json` | re-decides committed evidence; no browser |
| Arms C/D/E | `qualification/results/comparison-2026-12-06.json` | `qualification/comparison/run_arms.py` |
| Assertiva audit | `qualification/results/assertiva-2026-12-07.json` | Assertiva installed in a throwaway venv |
| Mutation | `qualification/results/mutation-2026-12-07.json` | `qualification/mutation/run_parallel.py` (Cosmic Ray in a throwaway venv) |
| FTD v2.7.0 fixture | `tests/fixtures/ftd_v2_7_0_candidate.json` | `qualification/ftd-compat/generate_handoff_fixture.py` on a `git archive` of FTD `5a26669` |

Mutation runs bind to the committed module and tests; the driver refuses a dirty tree. On Windows, Cosmic Ray
restores files with CRLF, so compare content modulo line endings.

## Open work, in priority order

1. **Live Azure qualification** (owner authorization required): fetch, dry run, approved publication and
   read-back on a disposable project. Only after that can `NORMATIVE_PUBLICATION_ENABLED` be reconsidered.
2. **Fresh-session activation** (M1) and **arms A and B** (agent without FTE, runner-only gate). These are
   token-heavy agentic runs and need authorization first.
3. **Independent reviewer diversity**: a reviewer outside the author's model family, or a human (arm F).
4. **FTD v2.7.0 release**: when FTD releases the handoff, regenerate the fixture from the release tag and
   update the [matrix](../references/ftd-compatibility.md).
5. Mutation: all survivors are classified equivalent; re-run the full campaign only when `native_evidence.py` changes.
6. Mobile, IoT and devices, only when the tools exist in the environment.

## Rules that carry over

Synthetic fixtures only. No Azure writes without authorization. Never count NOT_RUN as a pass. Do not present
the 2026-12-06 dogfood and holdout numbers as new results. No AI co-author trailers in commits.
