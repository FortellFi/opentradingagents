---
name: donchian-breakout
timeframe: 4h
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
lookback: 120
params:
  entry_period: 55
  exit_period: 20
  atr_period: 20
  atr_stop: 2.0
risk:
  risk_per_trade_pct: 1.0
tags: [trend, breakout, turtle]
version: 0.1.0
author: opentradingagents
license: Apache-2.0
---

# donchian-breakout

A classic turtle-style breakout. Go long when the close breaks the highest high of the
previous 55 bars, short when it breaks the lowest low. Exit a long when price closes below
the 20-bar low (and the mirror for shorts). The initial stop is 2 x ATR(20). There is no
profit target, so a few large trends pay for many small false breakouts.

**When it works:** markets that trend for weeks, where one breakout runs far.

**When it fails:** range-bound markets. It buys the top of the range and sells the bottom,
losing a little over and over until a real trend appears.
