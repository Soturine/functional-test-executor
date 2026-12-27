# Development instructions

Read SKILL.md and docs/agent-runtime-boundaries.md. Preserve agent semantic ownership; use official tools, not custom wrappers without demonstrated need. Do not hardcode project vocabulary, model names, tool routing or fixture behavior in the runtime. Maintain explicit schemas/identity/evidence/security checks. Test with synthetic data only. Never fabricate benchmarks or qualify mock execution as live. No remote Azure writes during development. Do not modify main, tag or release without user instruction. Record actual checks, limitations and remaining work.

Fixes for defects found while using FTE in another project follow references/upstream-maintenance.md. The owner's standing authorization described there counts as user instruction for low-risk merges to main; tags and releases still need an explicit request.

## The public face: README, site, screenshots and GIF

The site is <https://soturine.github.io/functional-test-executor/>. Every push to `main` rebuilds and publishes it (`.github/workflows/site.yml`). Version, test count and the qualification numbers come from the repository, so they follow by themselves. The words, the example report, the screenshots and the GIF do not.

**Before finishing any change, ask whether it makes the README, the site or an image untrue.** If a capability, limit, install step or the look of the report changed, update them in the same pull request:

| What changed | What to update |
|---|---|
| A capability, limit or install step | `site/page.html` and both READMEs (`README.md`, `README.pt-BR.md`) |
| The report | `site/example/report.html`, from real reviewed runs only, and its provenance in `site/example/README.md`; then the row below |
| The first screen of the site or the report | `python site/capture.py` (GIFs, screenshots, social card; needs Playwright for Python and ffmpeg) |

- `site/page.html` holds both languages together, as `[[English||Português]]`. Never change one alone.
- Check it with `python site/build.py`, which fails on a missing fact, translation, file or anchor, and open `site/_out/index.html` through a local server in light, dark and phone width.
- Write for two readers: someone who never ran a test must understand the first screen; a recruiter or engineer must find real numbers and links to evidence. Plain words, no jargon without explanation, no claim without evidence, limits stated.
- `site/build.py`, `site/capture.py`, `site/layout.html`, `site/assets/base.css`, `head.js` and `app.js` are the same in the three sibling repositories (PBD, FTD, FTE). Change them in all three or in none.
