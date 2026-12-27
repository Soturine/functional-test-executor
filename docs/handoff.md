# Resumable handoff

State for whoever continues (any host). Everything here can be reproduced from the repository and public FTD
commits; nothing depends on chat memory, temporary files or local credentials.

## Where things are (2026-12-27)

- `main`: v0.2.0 (tag) plus the site, the plain-language README and small fixes. `develop` is still at `da54f21`.
- Integration branch `feat/v0.3.0-execution-integration`, with its PR to `develop`. It carries PR #4, PR #5 and the
  adaptive assurance note as merge commits. PRs #4 and #5 stay open for the owner to close as superseded.
- Item status: [implementation ledger](implementation-ledger.md). The v0.2.0 history is in
  [reconciliation](reconciliation.md).
- `VERSION` is still 0.2.0. Version bump, merge, tag and release wait for the owner.
- FTD reference: tag `v2.9.0` (`48fd1f9`). The fixture and the observation round trip were regenerated there.

## Reproduce

| What | Command |
|---|---|
| Unit and contract suite | `python -m unittest discover -s tests` (Python 3.11 and 3.12) |
| FTD v2.9 fixture | `python -I qualification/ftd-compat/generate_v2_9_fixture.py FTD_CHECKOUT tests/fixtures/ftd_v2_9_0.json <commit> v2.9.0` (clean clone of FTD; FTD needs `jsonschema`, `PyYAML`) |
| Observation round trip | `python -I qualification/ftd-compat/observation_roundtrip.py FTD_CHECKOUT OUT.json` |
| Tool inventory | `python scripts/fte.py doctor --cwd qualification/dogfood` |
| API Q1 | `cd qualification/dogfood && npm ci`, then `python qualification/dogfood/api/run_api.py run`, an independent review into `qualification/dogfood/api/reviews/`, then `run_api.py score` |
| Q-FTD (checks, variant rows) | `python qualification/dogfood/api/build_handoff.py`, `run_qftd.py run`, an independent review into `qualification/dogfood/api/reviews-ftd/`, then `run_qftd.py score` |
| Recovery after a lost response | after `run_qftd.py run B0-correct`: `python qualification/dogfood/api/run_recovery.py` |
| JF-01 journey control | `FTE_BROWSER_CHANNEL=msedge python qualification/dogfood/journey/run_journey.py run`, review blinded packets into `qualification/dogfood/journey/reviews/`, then `run_journey.py score` |
| Parallelism arms | after `run_qftd.py run B0-correct`: `python qualification/dogfood/api/run_lanes.py [LATENCY_MS]` |
| Handoff-only local cases | `python scripts/fte.py handoff-cases --handoff H --out .fte/cases.json` |
| Automatic plan / finish | `python scripts/fte.py plan --handoff qualification/dogfood/api/handoff.json --workspace .fte/e2e --no-tools`; after a reviewed run under `.fte/e2e/runs/<name>`: `fte.py finish --run ... --cases .fte/e2e/cases.json --handoff ...` |
| Agentic A/B, recovery | prompts and gold in `qualification/agentic/`; record in `qualification/results/agentic-ab-2026-12-18.json` |
| PBD → FTD → FTE → feedback | `python -X utf8 qualification/interop/ferramentoteca/run_interop.py` ([corpus and limits](../qualification/interop/ferramentoteca/README.md)) |
| Cost by suite size | after the line above: `python -X utf8 qualification/scale.py` |
| Shelfwise/Appointly | `qualification/dogfood/README.md`. If the Playwright 1.64 browser build is not cached, `FTE_BROWSER_CHANNEL=msedge` (or `chrome`) uses an installed browser. |

Committed API reviews are bound to evidence digests from the 2026-12-18 run. A fresh run needs a fresh review;
the raw evidence under `.fte/` is not committed.

## Last checks

Full suite at the integration branch head, 2026-12-27, Windows 10, Python 3.12: 343 tests, 1 skip (symlink, no
privilege). CI (Linux, 3.11) runs on push.

## Private-project dogfood: state and findings (generic)

A real-project dogfood is in progress. Its data, automation, evidence and exact resume steps stay in a private
checkpoint on the project's machine, never in this repository. What is generic:

- Environment pattern that worked: a disposable `--rm` container of the project's own local image, with the source
  mounted read-only, an in-container SQLite, a seed modelled on the project's own test fixtures, lab actors, and a
  random password kept inside the container. Limits: SQLite is not the deployment database, and egress was not
  blocked (only the shared stack's network was out of reach).
- First real run (15 READY cases × 2 layouts). FTE gave ERROR for harness failures (an ambiguous locator), not FAIL,
  and INCONCLUSIVE until review. There was no false verdict. `finish` took 1.9 s for 28 instances. The dependency
  closures were complete: spec, support helper, runner config, package.
- Second run: the harness was fixed; not yet finished or reviewed.

What that run asked for, and where it stands:

| Need | State |
|---|---|
| A case that names a control the build no longer has | **Done.** A reviewed `TEST_CASE_DEFECT` is its own result, with a next step in the report and a list in `finish`. Writing the FTD observation stays a separate step (`observe`), because it is a statement to another tool. |
| Label variants of the same control | **Done.** Rule in the [contract](../references/execution-contract.md#same-control-another-label) (`fte:label-variant`). |
| Layouts when an export package has no configurations | **Rule only.** The agent takes them from the case text or the project and records the source. `plan` does not propose them: one project is not enough to know which guess would be right. |
| Mapping written by hand | **Done.** `fte.py draft-binding`. |
| Git Bash rewriting container paths | **Done.** Documented. |
| Setup outside the written steps | **Done.** Documented in the contract (preconditions and setup). |
| `finish` rebuilding the whole index | **Measured.** 2.2 s with 1000 cases, so it stays. |

Still open: a conventional agent against an FTE replay on equal cases; a reviewer of another model family;
environment-level egress isolation; `finish` imports Playwright evidence only.

## Open work, in priority order

1. Owner decisions: close PRs #4 and #5, review the integration PR, and decide the version (0.3.0 is proposed; the
   FTD v2.9.0 tag is re-checked).
2. Resume the private-project dogfood from its private checkpoint: finish and review the second run, replay it,
   measure first-run vs regression cost, run arm A.
3. Measure the regression arm on equal cases: a conventional agent re-executing, against an FTE replay with
   attested automation (tokens, calls and time; first run and recurring cost kept separate). Then resume the
   private-project dogfood. Its exact steps are in the private checkpoint kept with that project, outside this
   repository: a disposable environment or actor credentials (a person decides), a representative READY sample,
   and arms A, B and D.
4. A reviewer from a different model family, or a person, on the gold corpora. Needs authorization.
5. Egress control at the environment level: a container that exposes only the declared origins. Docker is
   present, but pulling an image needs approval.
6. A corpus where calibrated lanes pay off, and lanes run by separate agents.
7. A real handoff of about 300 specs from FTD. It needs model generation on the FTD side: NOT_RUN.
8. A second API runner (Hurl or Bruno) only when a case needs it, with the installation approved.
9. Live Azure qualification. BLOCKED on a disposable project and owner authorization.

## Rules that carry over

Synthetic fixtures only. No Azure writes. `NORMATIVE_PUBLICATION_ENABLED = False`. NOT_RUN is never a pass. Do not
present older dogfood numbers as new runs. No AI co-author trailers in commits. Do not modify the FTD repository;
report producer gaps with reproductions.
