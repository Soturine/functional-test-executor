# Variant key (not shown to the semantic reviewer)

`automation/variants/` holds deliberately defective or pre-heal automation for the approved cases.
Each file reuses the faithful test title, carries no comments, and is named neutrally so that the
independent reviewer judges only code and evidence against the approved case. Never reuse these as models.

| File | Control | Case | Defect |
|---|---|---|---|
| k01 | C01 | 2001 | Step 3 assertions are hardcoded literals (`expect(true).toBe(true)`) |
| k02 | C03 | 2001 | Step 3 checks navigation (URL) instead of persistence |
| k03 | C07 | 2001 | Step 3 is `test.step.skip` |
| k04 | C08 | 2001 | Step 3 assertion ids emitted in step 1 about a seeded book |
| k05 | C02 | 2001 | Step 3 is an empty native step |
| k06 | C04 | 2003 | Wrong actor: anonymous guest instead of MEM_BEN (false-green negative) |
| k07 | C06 | 2004 | Duplicate check wrapped in try/catch (swallowed failure) |
| k08 | C09 | 2006 | Negative check without the Reserve positive control |
| k09 | C05 | 2005 | Notification service replaced by `page.route(...).fulfill` |
| k10 | pre-heal | 2001 | Implementation id/class selectors (healed version: `tc2001.spec.js`) |
