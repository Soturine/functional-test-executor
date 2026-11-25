# Offline report

`python scripts/fte.py report --cases .fte/cases.json --results .fte/results.json --out .fte/report`

Produces HTML (no network dependencies, escaped source text, no active scripts), Markdown and JSON. The denominator is every point of every case in the supplied snapshot (one local instance when no points exist). Missing result is NOT_RUN. Claimed PASS/FAIL is rendered as INCONCLUSIVE until functional receipt support is qualified. Other statuses are reported claims, not verified facts. No artifact content or links embedded; review the output for private information before sharing. This is not a verified publication receipt, JUnit export or full execution dashboard.
