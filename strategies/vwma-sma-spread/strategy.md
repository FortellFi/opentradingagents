---
name: vwma-sma-spread
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 250
params:
  ma_period: 50
  trend_ma: 200
  volume_mult: 1.5
  atr_period: 14
  atr_stop: 2.0
tags: [trend, volume, idea]
---

# Volume-Weighted vs Plain Moving Average Spread

Take two averages of the same 50 closes: a plain one, and one that weights each day by how much was traded. If the volume-weighted average is the higher of the two, the up-days carried the volume and the move has real participation behind it. Go long when price is above its 200-day average, the volume-weighted average is above the plain one, and today's volume is at least 1.5 times normal; exit when the volume-weighted average crosses back below the plain one. The stop is placed 2x ATR(14) below entry, added here because the spread gives no price level, and that distance sets position size.

**When it works:** on stocks, where a central exchange reports volume you can trust, and where institutional accumulation genuinely shows up as volume arriving on the up-days.

**When it fails:** anywhere the volume number is not real. The research flags it as weak in FX, which has no true volume, and unreliable on fragmented or wash-traded crypto venues — which is why this is set up on equities rather than crypto. Standalone it is also thin, and a high-volume day often marks capitulation rather than accumulation.

**Evidence:** Thin standalone, per the source research, which warns specifically that it is weak in FX with no true volume and unreliable on fragmented or wash-traded crypto venues. No independent test in the source research.
