---
name: market-structure-bos
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  pivot_lookback: 5
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, structure]
---

# Market Structure Break of Structure

Mark the confirmed swing highs and lows on the chart — a high with lower highs either side of it, and the mirror for lows. A series of higher highs and higher lows is an uptrend; the trend state only changes when price closes beyond the last swing point. Go long when price closes above the most recent confirmed swing high (a break of structure), and exit when it closes below the last protected swing low. That protected swing low is the stop, so position size follows directly from how far away it sits; if the swing is unusually far, a 2x ATR(14) cap is used instead.

**When it works:** as a bias filter. Knowing whether the structure is up, down, or broken is the layer nearly every pattern and level strategy is secretly built on, and the stop it hands you is tight and well defined.

**When it fails:** repainting pivot detection is the single biggest look-ahead trap here — a swing high is only confirmed after the bars to its right exist, so a detector that marks it on the bar itself is reading the future, and much published structure-trading performance is that bug. In chop, structure breaks in both directions within a few bars and every break is a loss.

**Evidence:** The research finds thin independent evidence for it as a standalone system but calls it the single most reusable layer in the catalogue, the bias filter beneath a whole family of level and pattern strategies. It names pivot lookback as the one critical parameter and repainting pivot detectors as the number one look-ahead trap in this family of backtests.
