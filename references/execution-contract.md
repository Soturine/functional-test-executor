# Execution contract — development 0.2

Azure Test Case is the source of truth. `fetch` preserves raw fields, normalized actions and expected results, revision, suite memberships, point assignments and FTD metadata. Structured `FTD_METADATA_V1` is parsed as protocol data, not semantic authority; identity/tag conflicts and missing managed metadata are reported. The agent must inspect the case and all required data/variants. Shared Steps are unresolved in the runtime. No automatic semantic classification.

## Native Playwright path

Generate code with the installed Playwright Test runner after reading and interpreting the case. Use one unique native `test.step` per written step, with meaningful assertions. Review the code against the approved oracle. Run the real runner with JSON reporter and save output in the private evidence root (e.g. `.fte/native/report.json`). Do not handcraft a report. A native report is not cryptographically attested execution; an agent must not fabricate it.

Create an explicit mapping JSON:

```json
{"bindings":[{"test_case_id":123,"test_point_id":456,"case_digest":"<SHA256>","file":"tests/login.spec.ts","title":"TC-123","project":"chromium","step_titles":["1: Open login","2: Submit credentials"]}]}
```

The digest is `scripts/evidence.py:case_digest(case)`; run `python scripts/fte.py case-digests --cases .fte/cases.json`. File/title/project must match the native JSON report exactly. No matching by title alone; no fan-out to configurations. Current importer accepts a single binding per point, one successful attempt with ordered top-level step titles; even a successful run remains INCONCLUSIVE because native JSON does not establish assertion execution or oracle fidelity. Parameterized variants and native assertion-level proof need further implementation; do not publish a partial variant as a complete case.

```sh
python scripts/fte.py import-playwright --cases .fte/cases.json --mapping .fte/mapping.json --report .fte/native/report.json --root .fte
python scripts/fte.py validate
python scripts/fte.py publish --config fte.config.json --dry-run
# only after reviewing exact destination and evidence:
python scripts/fte.py publish --config fte.config.json --approve --approved-digest REVIEWED_SHA256
```

## Results

Results carry case ID, case revision, explicit test point, configuration, engine, status, steps, attempts, duration and artifacts. Statuses: PASS, FAIL, BLOCKED, ERROR, MANUAL_REQUIRED, NOT_RUN, SKIPPED, INCONCLUSIVE, ABORTED. FAIL means verified contradiction, not a runner failure. Legacy validate is a shape check; publication has stricter verification. Functional PASS and FAIL publication are deliberately disabled until assertion/diagnosis receipts are qualified. Do not bypass with fabricated data.

Publication requires an unchanged reviewed plan digest, a reserved local receipt, current remote revision, matching organization/project/plan, native receipt consistency for normative outcomes, reviewed attachment with sha256, and files confined to evidence root. An artifact is `{"path":"...","kind":"trace","reviewed_for_secrets":true,"sha256":"..."}`. Review is not automatic redaction. No screenshot mandatory for every PASS. Incomplete publication receipts are not resumable automatically yet: inspect/reconcile the existing run before another write. Never upload private information without consent.

The legacy fidelity comparison is diagnostic only. Readiness reports are structural and require agent interpretation. Publication status mappings are provisional until live verification.
