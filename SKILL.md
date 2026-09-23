---
name: functional-test-executor
description: Execute Azure DevOps Test Cases exactly from their written steps and expected results, collect objective evidence with Playwright or TestSprite, and publish outcomes back to Azure DevOps Test Plans.
compatibility: Python 3.11+; Azure DevOps Test Plans access; Playwright CLI/Test or TestSprite when selected.
metadata:
  author: Soturine
  version: "0.1.0"
allowed-tools: Bash(python:*) Bash(playwright-cli:*) Bash(npx:*) Bash(testsprite:*) Read Write
---

# Functional Test Executor

Execute existing Test Cases. Do not redesign them.

## Source of truth

For execution, use only the selected Azure DevOps Test Case data:

- Test Case ID and title
- steps in their written order
- expected result for each step
- test data/parameters already present in the TC
- Azure Test Plan/Suite/Test Point metadata needed to publish the result

Do **not** inspect PRDs, requirements, ADRs, user stories, source code, wikis, or unrelated project documents to fill gaps or reinterpret the Test Case. If the TC is not executable as written, report `BLOCKED` or `MANUAL_REQUIRED` instead of inventing missing behavior.

## Workflow

```text
Azure DevOps Test Case
        ↓
fetch + normalize
        ↓
execute written steps
        ↓
assert written expected results
        ↓
PASS / FAIL / BLOCKED / ERROR / MANUAL_REQUIRED
        ↓
collect evidence
        ↓
publish Test Run + Test Result + attachments to Azure DevOps
```

### 1. Fetch

Use the runtime helper:

```bash
python scripts/fte.py fetch \
  --config fte.config.json \
  --plan-id <plan-id> \
  --suite-id <suite-id> \
  --out .fte/cases.json
```

Read `.fte/cases.json`. Do not fetch additional requirement sources.

### 2. Decide only how to execute

This is routing, not test design.

- Browser/UI TC → Playwright.
- TestSprite-selected run → convert the TC steps directly to TestSprite plan steps; do not ask TestSprite to generate a new plan from PRD/code.
- Physical action or unsupported external dependency → `MANUAL_REQUIRED`.
- Missing environment, credential, test data, or reachable target → `BLOCKED`.

Do not silently add, remove, reorder, or repair TC steps.

### 3. Execute

For Playwright, prefer user-facing locators in this order:

1. role + accessible name
2. label
3. visible text
4. test id when the application provides one

Use Playwright waiting/assertion behavior instead of fixed sleeps. Keep the TC's action and expected result as the oracle.

Recommended evidence policy:

```text
screenshot: only on failure
trace: retain on failure
video: optional
console/network: capture when relevant to the failure
```

A failed assertion decides `FAIL`. The model may explain the failure after reading the error, screenshot, trace, console, or network evidence; it does not decide a different verdict because the UI "looks close enough".

### 4. Record

Write `.fte/results.json` using the contract in `references/execution-contract.md`.

For a failure, keep the report factual:

```json
{
  "test_case_id": 72,
  "status": "FAIL",
  "failed_step": 3,
  "observed": "The assets tree did not load after opening the page.",
  "technical_error": "Timed out waiting for the expected tree element.",
  "summary": "The expected UI state for step 3 was not reached.",
  "artifacts": [".fte/artifacts/TC-72/failure.png", ".fte/artifacts/TC-72/trace.zip"]
}
```

Validate before publishing:

```bash
python scripts/fte.py validate --cases .fte/cases.json --results .fte/results.json
```

### 5. Publish

```bash
python scripts/fte.py publish \
  --config fte.config.json \
  --cases .fte/cases.json \
  --results .fte/results.json
```

The runtime creates an automated Azure DevOps Test Run, maps each result to the TC's Test Point(s), uploads existing evidence files to the Test Result, and completes the run.

Use `--dry-run` when the user asks to preview without writing to Azure DevOps.

## Four blocking checks only

Keep the workflow simple. These are execution checkpoints, not a quality framework:

1. `FETCH` — the requested TC data was retrieved.
2. `RUNNABLE` — the written TC can be executed by the selected engine; otherwise use `BLOCKED` or `MANUAL_REQUIRED`.
3. `EXECUTION` — a real engine result exists.
4. `PUBLISH` — Azure accepted the result and requested evidence.

Do not add new gates unless a demonstrated recurring failure mode cannot be handled by an existing check or a warning.

## Boundaries

- Never turn missing TC detail into an inferred requirement.
- Never mark PASS from a narrative guess; PASS comes from satisfied assertions/expected results.
- Never turn an execution-tool crash into product FAIL; use `ERROR`.
- Never treat a missing environment or dependency as product FAIL; use `BLOCKED`.
- Preserve Azure Test Case IDs end to end.
- Keep credentials in environment variables, never in result files, screenshots, logs, or the repository.
