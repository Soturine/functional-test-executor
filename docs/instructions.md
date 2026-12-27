# Optional execution instructions (example)

Say what to run, not how. Give:

- the cases: a Test Plan or suite, explicitly selected local cases, or an FTD handoff;
- the authorized test environment;
- the goal, for example "execute and report", "inspect and report readiness only" or "regression after this change";
- the constraints: time, budget, tools you do not want used, data that must not be touched;
- the authorizations: allowed side effects, cleanup, and whether publication or any external write is approved.

FTE works out the rest: tools, reuse of qualified automation, order, isolation and concurrency, recovery and
reporting. It shows each decision in `.fte/brief.json`. Keep credentials outside this file. The agent reads this
guidance as free text, not as a DSL. Anything not authorized here (publication, production, destructive actions,
installs) still needs explicit approval.

Example: Execute the selected plan against the staging URL I gave you and report. Do not publish. Clean up the
orders you create.
