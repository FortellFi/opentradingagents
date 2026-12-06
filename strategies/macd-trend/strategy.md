---
name: macd-trend
timeframe: 4h
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
params: {fast: 12, slow: 26, signal: 9, atr_period: 14, atr_stop: 2.0}
tags: [trend, momentum, idea]
---

# MACD trend

Momentum measured as the distance between two moving averages. Go long when the MACD line
(EMA12 - EMA26) crosses above its 9-period signal line while above zero, which asks for
momentum and direction to agree. Short on the mirror. Exit on the opposite cross. ATR stop.

**When it works:** medium-length trends, where the two averages separate and stay apart.

**When it fails:** it is a lagging indicator by construction. Entries arrive after the move
has started and exits after it has ended; in a choppy market that lag is the whole result.
