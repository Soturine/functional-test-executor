# Ferramentoteca: PBD, FTD and FTE on one small project

A neighbourhood tool library, invented for this check. It follows one requirement from the document to the executed
test and back: PBD writes the backlog, FTD designs the tests, FTE runs them, and the result returns to the story.

| Folder or file | What it is | Who wrote it |
|---|---|---|
| `project/docs` | The product document, API description and limits table | Input |
| `gold.json` | What must be found, frozen before anything was generated | Input |
| `app/server.py` | The app, with five switchable defects and a configurable volunteer limit | Input |
| `change/docs/adr-001.md` | A later decision: the volunteer limit goes from 4 to 3 | Input |
| `handoff.json`, `handoff-adr.json` | FTD's execution handoff before and after the decision (19 test cases) | FTD, from PBD's handoff |
| `automation`, `automation-adr` | Playwright tests for the 19 cases, and the version revised after the decision | The agent, with FTE |
| `run_interop.py` | Runs everything again and scores it against the gold | |

```sh
cd qualification/dogfood && npm ci && cd ../..
python -X utf8 qualification/interop/ferramentoteca/run_interop.py
```

`FTE_BROWSER_CHANNEL=msedge` uses an installed browser. Each round runs 152 tests in about two to four minutes.

## Result (2026-12-27, three rounds)

[Record](../../results/interop-ferramentoteca-2026-12-27.json).

- 18 of 18 broken rules were detected (six per round), and no test failed outside them, in 456 executed tests.
- The mapping of the 19 tests was drafted by `fte.py draft-binding` with nothing left to resolve.
- After the decision, FTE asked to revise 2 of the 19 tests and offered the other 17 for reuse. Against the old
  build, only the volunteer-limit test fails.
- Going back: FTD accepted the two observations, and `pbd handoff ftd-impact` reached the story and the acceptance
  criterion affected. PBD's contract test keeps the recorded files (`tests/fixtures/interop/ferramentoteca`).

## What this does not show

- One agent wrote the gold, the app, the cases and the automation. The chain works; the quality of an independent
  author is not measured.
- Nobody independent reviewed the automation, so FTE keeps every formal result INCONCLUSIVE. Detection is counted on
  the runner's own failures. Independent reviews were qualified on other corpora (`qualification/dogfood`).
- The app is small and each defect is planted. It says nothing about finding unknown defects in a real product.
