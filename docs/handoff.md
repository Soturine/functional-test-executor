# Resumable handoff

State for whoever continues (any host). Everything here can be reproduced from the repository and public FTD
commits; nothing depends on chat memory, temporary files or local credentials.

## Where things are (2026-12-18)

- `main` = `develop` = `da54f21`: v0.2.0 release plus onboarding docs. Tag `v0.2.0`.
- Integration branch `feat/v0.3.0-execution-integration`, with its PR to `develop`. It carries PR #4, PR #5 and the
  adaptive assurance note as merge commits. PRs #4 and #5 stay open for the owner to close as superseded.
- Item status: [implementation ledger](implementation-ledger.md). The v0.2.0 history is in
  [reconciliation](reconciliation.md).
- `VERSION` is still 0.2.0. Version bump, merge, tag and release wait for the owner.
- FTD reference: PR #8 head `119bb04` (S.41–S.44; fixture regenerated there). FTD v2.9.0 is not
  tagged yet: re-generate the fixture at the tag.

## Reproduce

| What | Command |
|---|---|
| Unit and contract suite | `python -m unittest discover -s tests` (Python 3.11 and 3.12) |
| FTD v2.9 fixture | `python -I qualification/ftd-compat/generate_v2_9_fixture.py FTD_CHECKOUT tests/fixtures/ftd_v2_9_0_candidate.json <commit>` (clean clone of FTD; FTD needs `jsonschema`, `PyYAML`) |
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
| Shelfwise/Appointly | `qualification/dogfood/README.md`. If the Playwright 1.64 browser build is not cached, `FTE_BROWSER_CHANNEL=msedge` (or `chrome`) uses an installed browser. |

Committed API reviews are bound to evidence digests from the 2026-12-18 run. A fresh run needs a fresh review;
the raw evidence under `.fte/` is not committed.

## Last checks

Full suite at the integration branch head, on Windows 11, Python 3.12.10 and 3.11.18: 320 tests, 1 skip
(symlink, no privilege). Linux containers were not re-run; CI (Linux, 3.11) runs on push.

## Open work, in priority order

1. Owner decisions: close PRs #4 and #5, review the integration PR, and decide the version (0.3.0 is proposed once
   the FTD v2.9.0 tag is re-checked).
2. Measure the regression arm on equal cases: a conventional agent re-executing, against an FTE replay with
   attested automation (tokens, calls and time; first run and recurring cost kept separate). Then resume the
   private-project dogfood. Its exact steps are in the private checkpoint kept with that project, outside this
   repository: a disposable environment or actor credentials (a person decides), a representative READY sample,
   and arms A, B and D.
3. A reviewer from a different model family, or a person, on the gold corpora. Needs authorization.
4. Egress control at the environment level: a container that exposes only the declared origins. Docker is
   present, but pulling an image needs approval.
5. A corpus where calibrated lanes pay off, and lanes run by separate agents.
6. A real handoff of about 300 specs from FTD. It needs model generation on the FTD side: NOT_RUN.
7. A second API runner (Hurl or Bruno) only when a case needs it, with the installation approved.
8. Live Azure qualification. BLOCKED on a disposable project and owner authorization.

## Rules that carry over

Synthetic fixtures only. No Azure writes. `NORMATIVE_PUBLICATION_ENABLED = False`. NOT_RUN is never a pass. Do not
present older dogfood numbers as new runs. No AI co-author trailers in commits. Do not modify the FTD repository;
report producer gaps with reproductions.
