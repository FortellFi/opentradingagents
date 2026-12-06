---
name: donchian-pullback
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
params: {channel: 55, ema_period: 20, atr_period: 20, atr_stop: 2.0}
tags: [trend, pullback, idea]
---

# Donchian pullback

A breakout entry pays the worst price of the move. This waits for the move to breathe.
Establish the trend with a 55-bar Donchian breakout, then do not enter on the break: wait
for price to pull back to the 20 EMA while the trend is still intact, and enter there.
Stop below the pullback low (2 x ATR).

**When it works:** trends that retrace. The entry is nearer the stop, so the same risk
buys a larger position.

**When it fails:** the strongest trends never pull back, and you watch them leave. Fewer
trades than the plain breakout, and some of the best ones are missed entirely.
