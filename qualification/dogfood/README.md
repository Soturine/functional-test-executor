# Shelfwise dogfood (synthetic)

A fictional library lending app with real Playwright Test runs, used to qualify FTE's
assertion-level evidence path. Everything here is synthetic. Nothing touches Azure.

| Path | Purpose |
|---|---|
| `app/` | Zero-dependency app (`server.js`), seed data and mock notification service. `FAULTS` selects deliberate defects. |
| `plan/build_plan.py` | Azure-shaped raw plan: FTD v2.6.0 wire cases, legacy cases, Shared Steps 950, Shared Parameters 960, two configurations, overlapping suites. |
| `gold.json` | Expected outcomes, frozen before any automation was written or run. |
| `automation/` | Agent-authored faithful specs (semantic locators) and `variants/` (defective or pre-heal automation, explained in `VARIANTS.md`, which the reviewer never sees). |
| `bindings.src.json` | Case step → native `test.step` → `[A<id>]` assertion bindings. Digests are added at run time. |
| `run_dogfood.py` | `run`, `packets` (anonymized review packets), `collect`, `review`, `score`. |
| `reviews/` | Independent semantic reviews (fte.review.v1) written by a separate reviewer agent from anonymized packets. |
| `manual-rows.json` | Explicit hybrid/manual observations (physical scanner unavailable). |
| `identity_controls.py` | Wrong configuration, stale digest, forged report, stale automation, wrong target, non-independent review, revision change and the publication block, replayed on real evidence. |

```sh
cd qualification/dogfood && npm ci && cd ../..
python qualification/dogfood/run_dogfood.py run          # real runner, runner-only import
python qualification/dogfood/run_dogfood.py packets      # anonymized packets for an independent reviewer
python qualification/dogfood/run_dogfood.py collect && python qualification/dogfood/run_dogfood.py review
python qualification/dogfood/run_dogfood.py score
python qualification/dogfood/identity_controls.py
```

Raw evidence, reports and packets go to `.fte/dogfood/` (ignored). The recorded outcome is
[`../results/dogfood-2026-12-06.json`](../results/dogfood-2026-12-06.json). Reviews are bound to
evidence digests, so a fresh run needs a fresh review.
