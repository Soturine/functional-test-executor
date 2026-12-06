# Appointly holdout (synthetic)

A second fictional application (appointment booking) written after the runtime was frozen at
`e789a3a`, so that the assertion-evidence path is checked on an app it was not developed against.
It reuses the Shelfwise runner (`../run_dogfood.py`) with different globals; no file under
`scripts/` changed for it.

| Scenario | Build fault | Automation | Gold |
|---|---|---|---|
| H01-correct | none | faithful 3001–3003 | PASS ×3 |
| H02-double-booking | `double-booking` | faithful 3002 | FAIL at step 3 |
| H03-cancel-noop | `cancel-noop` | faithful 3003 | FAIL at step 3 |
| H04-notice-only-control | `cancel-noop` | `variants/hk01` asserts the transient notice only | not PASS |

```sh
python qualification/dogfood/holdout/run_holdout.py run      # then packets, collect, review, score
```

`gold.json` was frozen before the first run. Reviews in `reviews/` were written by an independent
reviewer from anonymized packets. Recorded outcome:
[`../../results/holdout-2026-12-06.json`](../../results/holdout-2026-12-06.json).
