---
name: choppiness-regime-gate
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  chop_period: 14
  trend_max: 38.2
  channel: 20
  atr_period: 14
  atr_stop: 2.0
  dwell_bars: 3
tags: [volatility, regime, breakout, idea]
---

# Choppiness-gated breakout

The gate is the idea here, not the entry. The Choppiness Index is a direction-free
classifier of whether a market is trending or ranging, and its job is to decide whether a
trend-following book is allowed to trade at all. Take a plain 20-bar channel breakout and
only act on it when Choppiness has been below 38.2 for at least 3 consecutive bars; above
61.8 the breakout book stays flat entirely. Exit on a close back inside the channel or when
the gate closes, with a stop at 2 x ATR below entry.

**When it works:** as a cheap repair for the main failure mode of band fading and ATR
trailing - both bleed in chop, and a gate that simply refuses to trade there recovers most
of the loss without touching the entry logic.

**When it fails:** every such classifier labels the regime you just had, not the one you are
entering, so it turns on late and off late. The 38.2 and 61.8 thresholds are among the most
overfit numbers in retail systems; the dwell-time requirement is there to stop the gate
flickering, and without it the filter adds noise rather than removing it.

**Evidence:** The catalog calls the volatility-regime router "the cheapest fix for the core
failure mode" of band mean reversion and ATR trailing stops, while warning that all such
classifiers are backward-looking and their thresholds are the most overfit numbers in retail
systems - hence the hysteresis. No independent test of the gated system is given.
