# Functional Test Executor v0.3.0

[Português](release-notes-0.3.0.pt-BR.md)

**One command plans the run, one command closes it, and the report says in plain words what was proven.**

**Scope: qualified for local execution on synthetic applications.** Publishing functional PASS or FAIL to
Azure DevOps stays blocked in code. A live Azure organization was never used.

> **Security: check your old evidence.** Evidence files written before this version can hold passwords typed by a
> test. Search them, delete or restrict what you do not need, and change any real password you find. New
> evidence removes typed values and credentials ([contract](../references/execution-contract.md)).

## Highlights

- **You do not pick modes.** `fte.py plan` reads the cases or an FTD handoff and decides what to reuse, what to
  write, what to run apart and what needs a person. `fte.py finish` imports, checks, reports and updates the index.
- **A report for people.** One offline page with a plain verdict, one block per test and what to do next, in English,
  Portuguese and Spanish, light and dark. It never says more than the verified results.
- **An unchanged test does not need a new review.** A clean replay of automation that was already reviewed inherits
  that review, as long as every file it depends on is the same.
- **Less work by hand.** `draft-binding` drafts the link between the written steps and the automation. What the names
  do not settle is listed, never guessed.
- **Three answers that used to be mixed.** A defect of the product, a failure of the automation, and a test case that
  is out of date.
- **Safe recovery.** After a lost response, FTE refuses to repeat an action whose effect is unknown until someone
  checks it.
- **FTD v2.9.0 and v2.10.0.** Selections, execution order, consolidated checks, variants and project context are
  read. Observations go back to FTD, and from there to the story in Product Backlog Designer.
- **Large suites.** With 1000 cases, planning goes from 5.7 s to 1.5 s and the index from 13.2 s to 2.2 s.

## Qualification (synthetic data only)

| Check | Result |
|---|---|
| Library app with 6 rules broken on purpose, one at a time, real browser, 3 rounds (2026-12-27) | The runner failed on the broken rule every time (18 of 18) and on nothing else, in 456 test runs. **0 formal PASS or FAIL**: no independent reviewer took part |
| Synthetic API, with independent review (2026-12-18) | 13/13 and 18/18 matched the frozen answers |
| Journey control in a real browser (2026-12-18) | A test that skips a required menu is green in the runner and inconclusive in FTE |
| Lost response (2026-12-18) | A naive retry gives a false failure; FTE refuses it until the effect is checked |
| Round trip with FTD v2.9.0 and v2.10.0 | Same answers; only versions and digests differ |
| Unit and contract tests | 343, 1 skipped on Windows; Python 3.11 and 3.12 on Windows, 3.11 on Linux |
| Results of v0.2.0 (Shelfwise 36/36, Appointly 6/6) | Kept as recorded on 2026-12-06. Their evidence and reviews were verified again; the tests were not run again |

## Known limitations

- Live Azure DevOps is not qualified; publication of functional results is disabled.
- Every reviewer so far was an agent of the same model family as the author.
- FTE was not compared with an agent that has no skill on repeated regression.
- Only Playwright evidence is imported, for web and API. Mobile, IoT and devices are procedures only.
- Network isolation of the test environment is up to you.

## Upgrading from 0.2.0

- Old cases, bindings, reviews and results are still read.
- Automation recorded by 0.2.0 has no list of the files it depends on, so its review is not inherited. The first replay
  needs a new review.
- Expected and received texts are recorded as shapes. For synthetic data, `FTE_EVIDENCE_VALUES=visible` keeps them.
- `reconciled=true` alone no longer allows a retry after an uncertain effect. Record what was found.

Details: [CHANGELOG](../CHANGELOG.md) · [implementation ledger](implementation-ledger.md) ·
[release readiness](release-readiness.md).
