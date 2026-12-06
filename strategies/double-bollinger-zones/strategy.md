---
name: double-bollinger-zones
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  period: 20
  inner_std: 1.0
  outer_std: 2.0
tags: [volatility, idea]
---

# Double Bollinger zones

Two band sets at 1 and 2 standard deviations cut the chart into four zones, and the trigger
is the inner cross, not the outer one. A close above the upper 1-sigma band puts price in
the bullish zone and is the long entry; the trade is exited on a close back inside the
neutral band between the two 1-sigma lines, and reversed on a close below the lower 1-sigma
band. The stop goes at the opposite 1-sigma band at entry. The neutral zone is a hard
no-trade area, which is the point: it keeps the system out of the chop that eats both band
fading and band breakouts.

**When it works:** markets that make sustained moves out of a middle. The graded zones also
give a natural sizing map - full size outside 2 sigma, half size between 1 and 2.

**When it fails:** when price oscillates around the 1-sigma line, the entry and exit
triggers sit on top of each other and the system churns. It also enters later than a
2-sigma reversal read, so a sharp single-bar reversal is missed entirely.

**Evidence:** The catalog says the neutral zone is the real contribution because it enforces
no-trade in the chop that damages band fading and band breakouts, but that the idea is
largely discretionary heritage with little rigorous testing. No independent test in the
source research.
