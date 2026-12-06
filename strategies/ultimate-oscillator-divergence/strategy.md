---
name: ultimate-oscillator-divergence
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  short_period: 7
  mid_period: 14
  long_period: 28
  oversold: 30
  exit_level: 50
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, divergence]
---

# Ultimate Oscillator divergence break

The Ultimate Oscillator blends three lookbacks — 7, 14 and 28 periods, weighted 4:2:1 — so
no single window's quirks dominate the reading, and there is no period knob left to fiddle
with. The entry needs three things in order: price makes a lower low while the oscillator
makes a higher low (a divergence) with the oscillator below 30, and then the oscillator
breaks above the high it made between those two lows. The exit is a reading back above 50,
and the stop goes 2 x ATR below entry, under the second low.

**When it works:** at genuine exhaustion lows. Needing three conditions in sequence makes it
far more selective than any single-level oscillator rule, and the fixed weighting means
there is very little to overfit.

**When it fails:** two ways. Divergences are only identifiable after the second low is in,
which means the signal can look different on a live bar than it does on history — treat any
backtest of it with suspicion for that reason. And because the conditions are strict, it
fires very rarely, so you will never accumulate enough trades to be statistically confident
in it.

**Evidence:** the catalog calls it structurally the most honest oscillator, with a far more
selective three-condition entry, but notes very few signals and gives no performance
figures. No independent test in the source research.
