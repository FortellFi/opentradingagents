---
name: ma-ribbon-compression
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  fast_group: [3, 5, 8, 10, 12, 15]
  slow_group: [30, 35, 40, 45, 50, 60]
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, moving-average]
---

# Moving Average Ribbon Compression

Draw twelve moving averages of different lengths, six short and six long. When they all bunch tightly together the market has no direction; when they fan apart in order, short ones above long ones, the market is trending up. Enter long when the standard deviation of the twelve averages expands out of a compressed state with the short group above the long group, and exit when they compress again or the groups cross back. The pattern carries no stop of its own, so a 2x ATR(14) stop is added below entry to set position size.

**When it works:** right after a quiet consolidation resolves into a real move, which is exactly the compress-then-expand shape it is built to catch.

**When it fails:** when compression resolves in the wrong direction, or when it expands and immediately re-compresses. Twelve correlated lines also give you a lot of knobs and no new information, so it tends to look better in a backtest than in practice.

**Evidence:** Weak. The source research calls the ribbon discretionary and the mechanical version unimpressive, testable only as the standard deviation of the moving averages. This is mostly published folklore with no independent test in the source research.
