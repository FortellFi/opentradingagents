<!-- Thanks for contributing! Fill in what applies and delete what does not. -->

## What this changes

Briefly, what and why.

## Type

- [ ] Bug fix
- [ ] Feature
- [ ] Community content (strategy / pipeline / indicator / concept / repo)
- [ ] Docs

## Checklist

- [ ] `pytest -q` passes locally (offline).
- [ ] `opentradingagents validate` passes.
- [ ] If this touches `community/`: `python tools/check_community.py` passes.
- [ ] No keys, secret keys, seed phrases or private keys anywhere in the diff.
- [ ] Screenshots below for anything visible (dashboard / Library / cards).

## Trading safety (if this touches trading code)

- [ ] Signals stay pure functions (stdlib only, no network, no side effects).
- [ ] Every entry carries a stop; stops are placed on the venue.
- [ ] Tests and checks are offline — no live venue, network or wallet is touched.
- [ ] No default risk limit is introduced; the user still sets the total-loss limit.

## Results (for community strategies / pipelines)

- [ ] `RESULTS.md` is present and reports a backtest **with costs**.
- [ ] It states the data source, dates, markets, and the untuned out-of-sample period.
- [ ] It says plainly what the numbers do and do not show. Results are hypothetical and not
      investment advice.

## Screenshots

<!-- before / after, for anything a user can see -->
