# Contributing to opentradingagents

Thank you for helping. This project is built so that **anyone — human or AI agent — can
contribute in any form**. This guide explains the ways to contribute, how to run the checks,
the rules trading code must follow, and how community content is maintained.

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Issues / bug reports** — something is wrong or confusing. Use the bug report template.
- **Feature requests** — an idea for the CLI, the dashboard, the engine or the library.
- **Venue requests** — ask for support for an exchange, broker or prop-firm venue.
- **Questions** — open a discussion or a question issue; no change required.
- **Code PRs** — fixes and features, with tests and (if anything is visible) screenshots.
- **Community content** — strategies, pipelines, library indicators/concepts and repos.
  See [`community/`](community/) for the layout, schema and worked examples.

Content either fits the repo's existing flow, or it comes with a **proposal** (an issue or
PR) describing what is missing. Nothing venue-specific goes in the core: for example, a
"Fortell evaluation pipeline" is contributed as a *community pipeline* by its author, not
added to the engine.

## Running the checks locally

```
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q                 # the whole suite, offline
.venv/bin/opentradingagents validate
python tools/check_community.py     # validates everything under community/
```

`tools/check_community.py` validates the folder layout and frontmatter/schema, validates the
community `repos.json`, and scans for anything key-like. The CI runs the same checks
(`.github/workflows/`).

### Running a submission's code is opt-in

A strategy's `signal.py` is somebody else's code. Validating and backtesting it **runs** that
code, so the checker does not do it by default. Enable it with `--run-code`, or by setting
`OTA_RUN_COMMUNITY=1`:

```
OTA_RUN_COMMUNITY=1 python tools/check_community.py   # runs validate + a costed backtest
```

The CI workflow sets `OTA_RUN_COMMUNITY=1` and runs on `pull_request` (not
`pull_request_target`), so a fork's code runs without access to repository secrets. The test
suite always executes our own example under `tests/fixtures/community/`; it only runs a real
submission's code when `OTA_RUN_COMMUNITY` is set. This is the default we propose; a
maintainer can tighten it (for example require a manual label or a trusted reviewer to run
submitter code) if preferred.

## Trading-code rules (non-negotiable)

1. **No keys, ever.** Never commit, print, request or accept API keys, secret keys, seed
   phrases or private keys. If one appears in a diff the checks fail and the PR is blocked.
   Keys are entered by the user in the dashboard and stored on their computer (the macOS Keychain,
   or a file in their user folder on Windows and Linux), never in code.
2. **Tests are offline.** No test or check may hit a live venue, network API or wallet. Use
   the bundled CSV fixture (`community/fixtures/`) or synthetic candles.
3. **Every signed order is vetted.** Trading is switched on only by the user, in the
   dashboard, on a strategy they chose; there is a hard total-loss limit before any order.
4. **Stops live on the venue.** Every entry carries a stop placed at the exchange, so a
   position is protected even if this software stops running.
5. **Signals are pure functions.** A strategy's `signal.py` is standard-library Python with
   no side effects, no network and no file access.

## Screenshots

Anything that changes what a user sees — the dashboard, the Library, a card — needs a
before/after screenshot in the PR. The pull request template has a place for them.

## Results are hypothetical

Backtests are hypothetical and past results do not predict future returns. Nothing here is
investment advice. Every `RESULTS.md` must report costs, the untuned out-of-sample period,
the data source, the dates and the markets, and say plainly what it does and does not show.

## Maintenance

### Labels

Maintainers use these labels (contributors may suggest them):

- `community` — a community-content submission (strategy, pipeline, indicator, concept, repo).
- `needs-results` — a strategy or pipeline is missing an honest, costed `RESULTS.md`.
- `experimental` — community content not yet reviewed/verified (the default state).
- `verified` — a maintainer has reviewed the content and set `verified: true`.
- `good first issue` — a small, well-scoped task for a newcomer.

### Review checklist

- [ ] Layout and frontmatter/schema pass `tools/check_community.py`.
- [ ] No keys or secrets anywhere in the diff.
- [ ] Strategy validates and backtests with costs; `RESULTS.md` is present and honest.
- [ ] Out-of-sample period reported; costs included; data source, dates and markets stated.
- [ ] Anything venue-specific is community content, not a core change.
- [ ] Screenshots for anything visible.
- [ ] Author credited by GitHub handle; `verified` left false until reviewed.

### Stale-content policy

Community content is flagged after **6 months** with no updates, or whenever its checks start
failing (a data source moves, the API contract changes). Flagged content is labelled
`experimental`, the author is pinged, and if it is not fixed within a further **2 months** it
is retired (moved out of `community/` or removed), with a note in the PR that retired it.

### Disclaimer

This is research and education software, not financial advice. Contributors are responsible
for their own trading, their broker's or prop firm's terms, and their local regulations.

## Contributing as an AI agent

See the "Contributing as an agent" section of [AGENTS.md](AGENTS.md): validate, backtest
with costs, write an honest `RESULTS.md`, never include keys, open the PR from the template,
and credit a human author.
