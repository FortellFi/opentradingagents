---
name: relative-volume-breakout
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 800
params:
  rvol_min: 2.0
  rvol_baseline_days: 20
  channel: 20
  atr_period: 14
  atr_stop: 1.5
tags: [volume, breakout, regime, idea]
---

# Relative volume gated breakout

The gate is the idea, not the entry. Relative volume compares this bar's volume to the median
volume of the same bar-of-day over the last 20 days - not to a flat daily average, which is
the usual mistake and makes the number meaningless. Take a plain 20-bar channel breakout and
only trade it when relative volume for the breakout bar is at least 2x that same-time
baseline; otherwise stand aside. Exit on a close back inside the channel, with a stop at
1.5 x ATR below entry.

**When it works:** as a conditioning filter on any intraday signal. High relative volume means
new participants were actually pulled in, which is what separates a breakout with follow-through
from a drift through a level in dead hours.

**When it fails:** on its own it is pure selection and zero edge - it tells you nothing about
direction, so a bad entry gated on high volume is still a bad entry. It also selects for the
most slippage-heavy, halt-prone names. Crypto venue volume is fragmented across exchanges and
partly wash-traded, so a 2x reading can be one venue's incentive programme rather than real
participation.

**Evidence:** The catalog calls relative volume "the highest-value cheap filter in this
document - every intraday idea here improves when gated on it," citing roughly 40% more gap
follow-through at above 5x premarket relative volume versus 1-2x, while warning that on its own
it has zero edge and that most people compute it wrong by comparing against a daily average
instead of the same time of day.
