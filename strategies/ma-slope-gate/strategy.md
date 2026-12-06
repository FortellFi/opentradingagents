---
name: ma-slope-gate
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  ma_period: 50
  slope_bars: 5
  slope_threshold_atr: 0.25
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, filter]
---

# Moving Average Slope Gate

Measure how steeply one moving average is rising or falling, by taking its change over the last few bars and scaling that by ATR so it means the same thing in quiet and wild markets. Go long when the slope rises above a positive threshold, go short when it falls below the mirror threshold, and go flat whenever the slope sits inside the flat band in between. The flat band is the whole point: it refuses to trade when the average is going sideways. The stop is placed 2x ATR(14) from entry, added here because a slope reading gives no price level of its own.

**When it works:** as a brake on an otherwise over-trading trend system, in markets that alternate between clear directional runs and long flat stretches.

**When it fails:** when the flat band simply deletes trades at random rather than deleting losers, which is the honest null hypothesis for every filter of this kind. A threshold tight enough to matter also removes the early part of every real move.

**Evidence:** The research treats this as an add-on filter, not a thesis. Reported lifts are large (one FX study improved 36 of 38 parameter sets), but it explicitly warns the result must be benchmarked against deleting the same number of trades at random — a 1,596-backtest study found most such filters do not beat random removal.
