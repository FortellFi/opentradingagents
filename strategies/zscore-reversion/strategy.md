---
name: zscore-reversion
timeframe: 1d
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
lookback: 300
params:
  period: 20
  entry_z: 2.0
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, statistical]
---

# Z-score distance from the mean

This measures how far price has strayed from its own recent average, counted in units of how
much it normally wanders. Take the 20-day average close and the 20-day standard deviation;
the z-score is the gap between them divided by that deviation. When the z-score drops to -2
— a move twice as large as the usual wobble — it buys, and it sells when the z-score climbs
back to 0, meaning price has simply returned to the average, not reached the opposite
extreme. The stop goes 2 x ATR below entry, because a z-score of -2 can become -4.

**When it works:** range-bound markets. Because the measure is scale-free, the same -2
threshold means the same thing on Bitcoin as on a quiet large cap, which makes it the
natural form for comparing many instruments on one yardstick.

**When it fails:** trends, sharply. Worse, the maths assumes the average is stable and it is
not: in a crash the standard deviation itself expands, so a -2 reading quietly represents a
much bigger loss than it did last month, and the exit target drifts away from you. Taking
profit at the mean rather than the far band is deliberate — waiting for the opposite extreme
is where this family turns small wins into large losses.

**Evidence:** a 2,400-variant study on ES/SPY found it best in range regimes and sharply
degrading in trends. The source flags the stationarity assumption as unsound for prices and
warns that volatility expands during the very selloff you are buying.
