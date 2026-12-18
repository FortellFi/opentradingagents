---
name: saicharanpogul-rsi-reversion
author: saicharanpogul
version: 0.1.0
license: Apache-2.0
mode: algo
markets: [ARBUSDT]
data: binance
timeframe: 1h
lookback: 60
params:
  rsi_period: 14
  lower: 30
  upper: 70
  atr_period: 14
  stop_mult: 1.0
  take_mult: 2.0
risk:
  risk_per_trade_pct: 1.0
  max_leverage: 1.0
  allow_short: true
exits:
  time_limit: 24
tags: [mean-reversion, rsi, range, community]
built_from: [rsi, atr]
---

# RSI(14) mean reversion (both sides)

A short-horizon mean-reversion rule for a ranging market. It fades momentum extremes:

- Go **long** when RSI(14) closes below 30 (oversold dip to fade up).
- Go **short** when RSI(14) closes above 70 (overbought spike to fade down).
- The stop sits 1.0 ATR(14) the wrong side of the close, the target 2.0 ATR the right side,
  so the reward-to-risk at entry is 2:1 and the engine can size the position and the venue
  can hold a protective stop.
- A `time_limit` of 24 bars closes a trade that has neither stopped nor reached its target,
  so a position does not sit in a drifting market forever.

**When it works:** choppy, range-bound conditions where overshoots snap back.

**When it fails:** a strong trend, where an oversold reading gets more oversold and the fade
is run over. The ATR stop and the 24-bar time limit bound each loss, but a trending regime
is this rule's worst case.

**Decisions made while writing this:** the RSI thresholds (30/70), the ATR stop and target
multiples (1.0 / 2.0) and the 24-bar time limit are taken directly from a running
mean-reversion rule on this market, not tuned here. Shorts are allowed because the rule is
symmetric. See `RESULTS.md` for an honest, costed, out-of-sample backtest on real
Binance data.

> Results are hypothetical. A backtest is not evidence of future returns, and nothing here
> is investment advice.
