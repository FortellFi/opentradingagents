---
name: saicharanpogul-bollinger-fade
author: saicharanpogul
version: 0.1.0
license: Apache-2.0
mode: algo
markets: [OPENUSDT]
data: binance
timeframe: 1h
lookback: 60
params:
  bb_period: 20
  bb_mult: 2.0
  atr_period: 14
  stop_mult: 1.0
  take_mult: 2.0
risk:
  risk_per_trade_pct: 1.0
  max_leverage: 1.0
  allow_short: true
exits:
  time_limit: 24
tags: [mean-reversion, bollinger, range, community]
built_from: [atr]
---

# Bollinger-band fade (short only)

A short-horizon mean-reversion rule for a ranging market. It fades an upside overshoot:

- Go **short** when the close prints above the upper Bollinger band (20-period SMA plus
  2.0 standard deviations), a stretch that often snaps back.
- The stop sits 1.0 ATR(14) above the close, the target 2.0 ATR below, so the
  reward-to-risk at entry is 2:1 and the engine can size the position and the venue can hold
  a protective stop.
- A `time_limit` of 24 bars closes a trade that has neither stopped nor reached its target.

This rule is short only by design: it fades upside spikes. It does not buy downside breaks.

**When it works:** choppy, range-bound conditions where a band stretch reverts.

**When it fails:** a genuine upside breakout, where price rides the band higher and the fade
is run over. The ATR stop and the 24-bar time limit bound each loss, but a trending breakout
is this rule's worst case.

**Decisions made while writing this:** the band period and width (20 / 2.0), the ATR stop
and target multiples (1.0 / 2.0) and the 24-bar time limit are taken directly from a running
mean-reversion rule on this market, not tuned here. See `RESULTS.md` for an honest, costed,
out-of-sample backtest on real Binance data.

> Results are hypothetical. A backtest is not evidence of future returns, and nothing here
> is investment advice.
