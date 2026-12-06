---
name: vwap-reversion
timeframe: 5m
markets: [BTCUSDT, ETHUSDT]
params: {stretch_atr: 2.0, atr_period: 14, atr_stop: 1.5}
tags: [intraday, mean-reversion, volume, idea]
---

# VWAP reversion

Intraday traders anchor to the volume-weighted average price, so price tends to be pulled
back toward it. Compute VWAP from the start of each day. When price is more than
`stretch_atr x ATR` below VWAP, go long; above, go short. Exit when price touches VWAP.
Stop beyond the stretch.

**When it works:** ordinary ranging days, where VWAP acts like a magnet.

**When it fails:** trend days, where price walks away from VWAP all session and every
entry is on the wrong side of it. On 5m candles, fees matter: check them before believing
any result.
