---
name: laguerre-rsi
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  gamma: 0.5
  entry_level: 0.2
  exit_level: 0.8
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, oscillator]
---

# Laguerre RSI

This is RSI with its smoothing replaced by a four-pole Laguerre filter, controlled by a
single knob called gamma that trades responsiveness against smoothness. The result is almost
binary: it sits pinned near 0 or near 1 and flips quickly between them. The strategy buys
when the reading crosses up through 0.2 and sells when it reaches 0.8, with the stop 2 x ATR
below entry because a filter turning up is not a guarantee price will.

**When it works:** it gives remarkably few false signals for how quickly it reacts, which is
the whole appeal of the Laguerre filter over ordinary exponential smoothing.

**When it fails:** in a trend, like every oversold-buy rule, and in backtesting. Gamma is a
genuine overfitting surface — small changes move the results a lot, so a good-looking gamma
is often just a gamma fitted to the past. The saturation that makes it readable also makes
it useless for comparing instruments, since almost everything reads 0 or 1.

**Evidence:** the catalog notes very few whipsaws for its responsiveness but flags gamma as
a real overfit surface and the saturation as a limitation. No independent test in the source
research.
