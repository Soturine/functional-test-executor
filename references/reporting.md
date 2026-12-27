# Offline report

`python scripts/fte.py report --cases .fte/cases.json --results .fte/results.json --out .fte/report`

Add `--root DIR` to re-derive which PASS/FAIL results are assertion-verified: only results whose verdict FTE itself derived from native evidence plus a bound, independent review count as verified.

Outputs:

- `report.html`: one offline page for readers without technical background, in English, Portuguese and Spanish, light and dark. It opens with a plain verdict, one block per test and what to do next; each test shows its steps, what was checked and the exact technical record. Source text is always escaped. The only script is the bundled one (language, theme, search, filters), allowed by its hash in the page's Content-Security-Policy; without scripts every test is still shown.
- `report.md`.
- `report.json`.
- `report.ctrf.json`.

The denominator is every point and iteration of every case in the supplied snapshot, or one local instance when no points exist. A missing result is NOT_RUN.

The headline counts are:

- selected;
- attempted;
- completed;
- verified;
- unverified claims;
- retried.

A claimed PASS/FAIL that FTE cannot re-derive is shown as INCONCLUSIVE, with the claim kept in `claimed_status`. Other statuses are reported claims, not verified facts.

## CTRF 0.3.0

`report.ctrf.json` has `reportFormat: "CTRF"`, `specVersion: "0.3.0"` and `results.{tool, summary, tests}`. PASS maps to `passed`, FAIL to `failed`, and SKIPPED and NOT_RUN to `skipped`. INCONCLUSIVE, BLOCKED, ERROR, MANUAL_REQUIRED and ABORTED map to `other`. Every lossy mapping keeps the FTE status in `rawStatus`. `extra` carries `fte_status`, `claimed_status`, `verification_level` and `revision`. An INCONCLUSIVE result is never exported as `passed`.

JUnit XML is not produced: it cannot express INCONCLUSIVE without misreporting it.

No artifact content or links are embedded. Review the output for private information before sharing. This is not a publication receipt.
