---
name: atr-trailing-momentum
timeframe: 1d
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
params: {lookback: 90, atr_period: 20, atr_trail: 3.0}
tags: [momentum, trend, long-only, idea]
---

# ATR trailing momentum

The simplest thing that has historically worked across markets: own what is going up, and
leave when it stops. Go long when the close is the highest of the last 90 days. Trail a
stop at 3 x ATR(20) below the highest close since entry, and exit when it is hit. No target
- the trail decides.

**When it works:** long, slow trends. A handful of trades carry years of results.

**When it fails:** sideways years, where it buys every false high and trails out. Also
long-only, so it does nothing in a bear market.
