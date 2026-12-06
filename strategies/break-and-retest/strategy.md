---
name: break-and-retest
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 50
tags: [levels, idea]
---

# Break and retest

A level that breaks is supposed to flip polarity: old resistance becomes support. Wait for a close
above the highest high of the last 50 bars, then do not chase it — place a limit back at the broken
level and enter only if price returns there while still above it. Target is the height of the range
that was broken, projected up from the level. The stop sits below the broken level, so a retest that
fails is cheap.

**When it works:** when the break is real and the pullback is shallow. Entering at the level rather
than at the break means a much tighter stop for the same target, which is the entire appeal.

**When it fails:** the strongest breakouts never come back, so the trades you get are
disproportionately the weak ones — every tidy textbook example is selection bias. And a "retest that
holds" is easy to see afterwards and hard to define in advance.

**Evidence:** this was the one chart-breakout variant that survived a 14-setup sweep on daily crypto.
Against that, the research flags that **no credible systematic backtest of break-retest exists** —
every backtested claim traced back to SEO content farms, and the rejection candle at the retest is
inherently discretionary, so it resists mechanization.
