---
name: floor-trader-pivots
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  day_bars: 24
tags: [levels, idea]
---

# Floor trader pivots

From the prior day's high, low and close, fixed arithmetic projects a central pivot plus support and
resistance bands (S1-S3, R1-R3). The levels are known before the day starts, so there is no
guessing: buy a limit at S2 and sell a limit at R2, targeting the central pivot, and skip the trade
if price opens beyond the band. The stop goes just beyond the next level out, below S3 for a long and
above R3 for a short.

**When it works:** inside a day that rotates around the pivot, which is most days. The levels are
widely watched, so part of the reaction is self-fulfilling.

**When it fails:** on trend days price walks straight through S2/S3 or R2/R3 and the fade is on the
wrong side of the whole move. The multipliers behind each level are arbitrary convention, not
microstructure, so a slightly different formula gives different levels on the same chart.

**Evidence:** EURUSD Camarilla pivots over 10 years are reported at 59% win rate and profit factor
1.72. The research flags that every multiplier is convention rather than mechanism, and recommends
preferring plain prior-day levels unless pivots add measurable lift.
