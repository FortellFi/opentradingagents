---
name: adx-di-trend
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  adx_period: 14
  adx_threshold: 25
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, adx]
---

# ADX Strength Gate with DI Cross

ADX measures how strongly a market is trending without saying which way; the two DI lines say which way. Go long when the plus-DI line is above the minus-DI line and ADX is above 25, meaning there is a real up-trend rather than drift, and go short on the mirror condition. Exit when ADX decays back below the threshold or the DI lines cross against you. ADX has no price level in it, so the stop is placed 2x ATR(14) from entry and that distance sets the position size.

**When it works:** it keeps a directional system out of quiet, rangebound periods, which is where most trend-following losses are made.

**When it fails:** ADX rises on strong moves in either direction, including the violent shakeout that ends a trend, so the gate can open right at the turn. It is also slow: by the time ADX clears 25 a good part of the move is gone.

**Evidence:** Genuinely disputed in the source research. Practitioners call it the most consistent single improvement (profit factor 1.2, +32% net across 64 backtests), while a random-removal study says it does not reliably remove losers. The research's instruction is to test it against deleting the same number of trades at random before believing it.
