# Community content

Anyone — human or AI agent — can contribute trading content here: **strategies**,
**pipelines**, **library indicators/concepts**, and **repos**. Content either fits the shape
below and passes the checks, or it comes with a proposal (an issue or PR) for what the repo
does not support yet.

Nothing venue-specific goes in the core. A "Fortell evaluation pipeline", say, belongs here
as a community pipeline contributed by its author — not in the engine.

**This folder ships empty of items** — only this README, the schema, and an empty
`library/repos.json` to append to. Real submissions arrive by PR into the paths below. A
worked example of every type (all using `author: example`) lives under
[`tests/fixtures/community/`](../tests/fixtures/community); CI validates it there, so no
example ever reaches a user's Library.

> **Results are hypothetical.** Backtests are not evidence of future returns, and nothing
> here is investment advice. See the root `CONTRIBUTING.md` for the full rules.

## Layout

```
community/
  strategies/<author>-<name>/
      strategy.md     # YAML frontmatter incl. author: <github-handle>
      signal.py       # pure-stdlib generate(candles, params, position)
      RESULTS.md      # costed backtest, out-of-sample, data source, dates, markets
  pipelines/<author>-<name>/
      pipeline.yaml   # minimal schema (see below) — runner is PROPOSED, not built
      README.md
      RESULTS.md
  library/
      indicators/<slug>.md   # frontmatter: name, author, family, description, licence
      concepts/<slug>.md     # same frontmatter
      repos.json             # community repos (their own file, their own licence)
```

Community repos live in `community/library/repos.json` — their own file, under the
contributors' licence, never mixed into the LuxAlgo-licensed `library/repos.json`. Add a row
with the fields the bundled list uses (owner, name, tag, says, why, language, licence, stars)
plus `"author": "<github-handle>"`. The loader tags every row here `source: community`.

### Strategies

A strategy folder is named `<author>-<name>` and the `name:` in `strategy.md` frontmatter
must match the folder name. `strategy.md` needs an `author:` set to your GitHub handle.
`signal.py` is pure standard-library Python (see `skills/opentradingagents-new-strategy`).
`RESULTS.md` reports a backtest **with costs**, the untuned out-of-sample period, the data
source, the dates/bars, and the markets.

### Pipelines (proposed)

A pipeline is a declarative recipe in `pipeline.yaml`. Minimal schema:

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | slug-like name (lowercase, digits, dashes) |
| `author` | yes | your GitHub handle |
| `description` | yes | one line |
| `strategies` | yes | list of strategy names |
| `markets` | yes | list of market symbols |
| `timeframe` | yes | e.g. `1h` |
| `engine` | no | engine options the pipeline needs (mode, fee_bps, slippage_bps, …) |
| `requires` | no | list of issue/PR links for anything not yet supported |

**Import/export and a pipeline runner are not in the repo yet** — the schema is small and
documented so pipelines can be reviewed first. Link the proposal in `requires:`.

### Library indicators & concepts

A markdown file under `library/indicators/` or `library/concepts/` with frontmatter:
`name`, `author`, `family`, `description`, `licence` (and optional `verified:`). The body is
the article. These load into the dashboard Library tagged `source: community`, showing your
handle and an **Experimental** badge (a maintainer flips it to **Verified** by setting
`verified: true`).

## Checks

`tools/check_community.py` (also run under pytest) validates the layout, frontmatter and
schema, validates `library/repos.json`, and scans for anything key-like (private keys, API
keys, seed phrases).

Running a submission's `signal.py` executes the submitter's code, so it is **opt-in**: pass
`--run-code`, or set `OTA_RUN_COMMUNITY=1` (CI sets it, on `pull_request`). With it enabled,
the checker also runs `opentradingagents validate` and a costed backtest on the bundled
fixture to prove the strategy executes and that `RESULTS.md` exists.

```
python tools/check_community.py                      # structural checks only
OTA_RUN_COMMUNITY=1 python tools/check_community.py   # also runs strategy code
```
