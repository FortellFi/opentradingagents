---
name: rsi-mean-reversion
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
params: {rsi_period: 14, oversold: 30, overbought: 70, atr_period: 14, atr_stop: 2.0}
tags: [mean-reversion, rsi, idea]
---

# RSI mean reversion

Buy fear, sell greed, on the assumption that a stretched market snaps back. Go long when
RSI(14) closes back above the oversold line having been below it, and short when it closes
back below the overbought line having been above. Exit when RSI returns to the middle (50).
Stop at 2 x ATR, because a market that is oversold can become far more oversold.

**When it works:** ranges, where price keeps returning to a middle.

**When it fails:** trends. In a real downtrend RSI stays oversold for weeks and every
entry is early. The stop is doing all the work here, not the signal.
