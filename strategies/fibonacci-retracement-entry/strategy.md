---
name: fibonacci-retracement-entry
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 50
tags: [levels, idea]
---

# Fibonacci retracement entry

Take the last confirmed swing leg — the low and high of the past 50 bars, in that order for an
uptrend — and buy a limit where price has given back 61.8% of it. Target is the swing high, and the
stop goes below the swing low that started the leg, since a move past there means the leg is over.
The rule is scale-free: it measures pullback depth as a fraction of the move, so the same single
number works on any instrument and any timeframe.

**When it works:** in trends that pull back deeply before continuing. Buying a measured depth rather
than a chased breakout puts the entry close to the stop, so the same risk funds a bigger position.

**When it fails:** shallow pullbacks never reach the level and you miss the move entirely, while in a
real reversal the 61.8% level is just one more place price passes through on the way down.

**Evidence:** the research notes the ratios have no mechanistic basis — 0.705 is numerology — and
warns that once five or more levels are drawn, something always appears to have worked. Use one
level, not a grid. No independent test in the source research.
