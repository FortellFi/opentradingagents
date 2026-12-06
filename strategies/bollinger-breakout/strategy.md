---
name: bollinger-breakout
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
params: {period: 20, std: 2.0, atr_period: 14, atr_stop: 1.5}
tags: [breakout, volatility, idea]
---

# Bollinger band breakout

Volatility clusters: a quiet market tends to be followed by a loud one. Take a 20-period
moving average with bands at 2 standard deviations. When the bands are unusually narrow
(a squeeze) and price then closes outside a band, enter in that direction. Exit on a close
back inside the opposite band, with an ATR stop in case the breakout fails immediately.

**When it works:** after a long quiet stretch that resolves into a real move.

**When it fails:** false breakouts. Price pokes out of the band, triggers the entry, and
closes back inside - repeatedly, in a range.
