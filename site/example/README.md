# Where this report comes from

`report.html` shows real executions of the synthetic library in [qualification/dogfood](../../qualification/dogfood/README.md), run with Playwright on 2026-12-06 and reviewed from anonymized packets by a separate reviewer agent. Nothing in it was written by hand.

- Cases come from run `S01-correct`. Case 2005, "A member borrows a book and is notified", comes from run `S05-compact-borrow-broken`, a build where borrowing was deliberately broken on the compact layout. That is the problem shown as confirmed.
- FTE v0.2.0, the release that was qualified with these runs, verified the native evidence and the reviews of both again on 2026-12-27: 9 results confirmed.
- The page itself is the report design of v0.3.0, which is still in development. The recorded outcome is in [dogfood-2026-12-06.json](../../qualification/results/dogfood-2026-12-06.json).

Raw evidence stays out of the repository. When v0.3.0 is released, replace this file with a report from a new qualified run.
