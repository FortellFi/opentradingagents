---
name: example-sma-cross
author: example
version: 0.1.0
license: Apache-2.0
mode: algo
markets: [BTCUSDT]
timeframe: 1h
lookback: 40
params:
  fast: 10
  slow: 30
  atr: 14
  atr_mult: 2.0
risk:
  risk_per_trade_pct: 1.0
  max_leverage: 1.0
  allow_short: true
tags: [example, trend, moving-average]
---

# Example: SMA crossover

This is an **example submission**, not a recommendation. Its `author:` is `example` so the
community checker has something to validate and backtest in CI. Replace the author with your
own GitHub handle in a real submission.

The rules are the simplest trend-following idea there is:

- Go **long** when the fast simple moving average crosses above the slow one.
- Go **short** when it crosses below (the strategy allows shorts).
- Each entry places a stop `atr_mult` ATRs away from the close, so the engine can size the
  position and the venue holds a protective stop.

It exists to show the folder shape a strategy contribution takes
(`strategy.md` + `signal.py` + `RESULTS.md`) and to give the checks a working example. See
`RESULTS.md` for an honest, costed backtest on the bundled sample data.
