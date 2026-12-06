---
name: range-rotation-fade
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 50
tags: [levels, idea]
---

# Range rotation fade

Markets spend most of their time in balance, so when the last 50 bars have stayed inside a stable
high-low band, sell limit at the top of the band and buy limit at the bottom, taking profit at the
midpoint or the opposite edge. The stop goes just outside the band, and a candle that closes and
holds outside it means the range is over: cut and stand down until a new band forms. This is the
inverse regime of a breakout strategy, and it must be switched off when breakouts are working.

**When it works:** while the range holds, which is most of the time. Win rate is high and trades are
frequent.

**When it fails:** the payoff is badly negatively skewed — many small wins, then one expansion out of
the range gives it all back. Without the hard regime exit this strategy is a slow fuse; widening the
stop to "give it room" is how the account dies.

**Evidence:** the research describes high win rate with classic negative skew and says it needs a
hard regime exit. No independent test in the source research.
