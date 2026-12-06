---
name: stoch-cross-extreme
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  k_period: 14
  d_period: 3
  oversold: 20
  overbought: 80
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, stochastic]
---

# Stochastic %K/%D cross in the extreme zone

The Stochastic oscillator produces a fast line (%K) and a smoothed version of itself (%D).
This strategy waits until both lines are below 20 — a genuinely oversold market — and then
buys only when the fast line crosses up through the slow one, which is the first sign the
selling is actually slowing rather than merely being extreme. It closes the position when
the lines cross back down with both above 80. The stop goes 2 x ATR below entry.

**When it works:** ranges. Requiring the cross, rather than just the low reading, filters
out a good share of the knife-catching that plain oversold entries suffer from.

**When it fails:** trends, in both directions. On the way down, waiting for the cross gets
you a later and worse fill than the simple oversold entry. On the way up it is worse: %K
pins at 80-100 for the whole move, so the exit cross keeps firing against a position that is
still working, and you hand back the trend. The 2 x ATR stop is the only hard floor here.

**Evidence:** the catalog reports this as a filter on the plain oversold entry — fewer bad
entries, later fills — with no independent performance test of its own. A separate 33,792
backtest comparison found that which oscillator you use barely matters; the setup and the
regime filter dominate.
