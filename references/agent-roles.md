# Agent roles (vendor-agnostic)

FTE names responsibilities, not models. The runtime contains no model names, and any host or vendor can fill a role
when it meets what that role needs. Deterministic code does whatever needs no judgment: identity, digests, imports,
journal gates, lanes and reports. No model is used to watch a runner.

| Role | Needs | Notes |
|---|---|---|
| Planner / executor | tool use, reading code and specs, writing faithful automation | Owns the case's meaning, the authoring and the recovery decisions. Uses the brief from `plan`. |
| Independent reviewer | reading evidence packets; precise, step-by-step judgment; no access to the author's reasoning | Must differ from the author (another session at least; another model family or a person is stronger). A smaller model is acceptable once it has been qualified on a gold corpus. |
| Diagnosis | the same as the reviewer | Can be the reviewer. PRODUCT_DEFECT needs evidence that the product, not the test, is wrong. |
| Reconciler | read access to the system of record | Classifies an uncertain effect (journal findings). Never retries before a finding. |

Evidence so far (2026-12-18, synthetic corpora, one run each):

- Same-family reviewers (Opus 5.5) qualified the Q-FTD, JF-01 and A/B corpora.
- A Haiku-family reviewer scored 19/19 against gold with 0 false PASS (`qualification/results/reviewer-haiku-2026-12-18.json`).
- A reviewer from another vendor (Codex, Gemini, Qwen, Gemma, Llama) has not been run. Each needs its own
  qualification on a gold corpus before its verdicts count.

Choose the smallest model that has been qualified for the role. Use a larger one when a review comes back
UNKNOWN or INCONCLUSIVE and the cause is the reviewer's capacity, not missing evidence.
