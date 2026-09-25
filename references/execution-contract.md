# Execution contract

The Azure DevOps Test Case is the execution source of truth. The executor does not consult PRDs, requirements, ADRs, user stories, source code, or unrelated documentation to reinterpret a case.

## Input

`fte.py fetch` writes a normalized `cases.json` document. Without `--suite-id` it reads every suite of the explicit Test Plan; a Work Item placed in several suites appears once, with every membership in `suites` and every test point in `point_assignments`.

Each Test Case carries two views of the same Azure revision:

- normalized fields (`title`, `priority`, `description`, `tags`, `steps`, `parameters`, `parameter_values`, `suites`, `point_assignments`) — what execution consumes;
- `raw.fields` — the Azure field values verbatim (Description HTML, Steps XML, Tags, Parameters, LocalDataSource, AutomationStatus, Priority, Rev) — evidence for debugging, never a second source of truth.

Execution sections published in the Description (for example by Functional Test Designer v2.4 as `<h3>` headings with `<li>` items) are parsed generically into `preconditions`, `test_data` (`name`/`description`), `postconditions`, `cleanup`, and `execution` (`state_contract`, `request_contract`, `variants`, `required_resources`, `environment_requirements`). An absent section is `null`; a present but empty one is `[]`. Values are kept as written — nothing is inferred to fill a missing section. Unknown headings are kept in `other_description_sections`.

`ftd` holds the provenance identity from the `ftd-key:<export-key>` tag (`ftd_key`, `ftd_id`, `source_kind`, `chaos_run_id`). A missing, malformed, or ambiguous key leaves the case usable and is reported in `ftd.diagnostics`. The title is never used as identity.

A step's `index` is its 1-based position in the TC and is what `failed_step` refers to. `step_id` is the Azure step id. A `kind: "shared_steps"` entry references a Shared Steps Work Item whose text is not part of this TC.

The minimum useful case is:

```json
{
  "id": 123,
  "title": "Login with valid credentials",
  "steps": [
    {"index": 1, "action": "Open the login page", "expected": "The login form is displayed"},
    {"index": 2, "action": "Submit valid credentials", "expected": "The dashboard is displayed"}
  ],
  "point_assignments": [
    {"id": 456, "configuration_id": 1, "configuration_name": "Chrome"}
  ]
}
```

## Result

The agent or execution adapter writes `.fte/results.json`:

```json
{
  "schema_version": "0.1",
  "results": [
    {
      "test_case_id": 123,
      "status": "FAIL",
      "failed_step": 2,
      "observed": "Dashboard did not load; the page stayed on /login.",
      "summary": "The expected navigation after login did not occur.",
      "technical_error": "Timed out waiting for URL **/dashboard",
      "duration_ms": 30214,
      "artifacts": [
        {"path": ".fte/artifacts/TC-123/failure.png", "kind": "screenshot"},
        {"path": ".fte/artifacts/TC-123/trace.zip", "kind": "trace"}
      ]
    }
  ]
}
```

Result fields: `status`, `failed_step` (the step `index`), `expected` (filled from the TC when omitted), `observed`, `summary` (or `reason`), `technical_error`, `stack_trace`, `duration_ms`, `configuration_id`, and `artifacts`. An artifact is either a path string or `{"path", "kind"}` with `kind` one of `screenshot`, `trace`, `video`, `console`, `network`, `log`, `other`; for a plain path the kind is inferred from the extension. When published, the Azure error message starts with the failed step and its expected result, followed by summary, observed behavior, and technical error.

Allowed statuses are `PASS`, `FAIL`, `BLOCKED`, `ERROR`, and `MANUAL_REQUIRED`.

- `PASS`: all written steps and expected results were satisfied.
- `FAIL`: a written expected result was not satisfied. `failed_step` is required.
- `BLOCKED`: the TC could not be executed because a required environment, dependency, credential, or test datum was unavailable.
- `ERROR`: the execution mechanism itself failed and no valid product verdict can be made.
- `MANUAL_REQUIRED`: the TC depends on a physical or otherwise non-automatable action that the configured engine cannot perform.

## Evidence

On failure, prefer a screenshot plus a Playwright trace. Logs and video are useful additions, not mandatory gates. Missing evidence is a warning unless the execution engine itself cannot prove a verdict.

The LLM may summarize observed evidence. It must not override the execution engine's factual verdict or invent behavior that was not observed.
