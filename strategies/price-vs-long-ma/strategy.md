---
name: price-vs-long-ma
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  ma_period: 200
  atr_period: 14
  atr_stop: 3.0
tags: [trend, idea, long-only]
---

# Price Above Its Own Long Moving Average

Take the average closing price of the last 200 days and compare today's close to it. If the close is above that average, hold a long position; if it closes below, go flat. There is only one line and one comparison, so there is nothing to tune and nothing to argue about. The idea has no stop of its own, so a stop is added at 3x ATR(14) below entry to set position size; in practice the moving-average cross usually exits first.

**When it works:** long, one-directional bull or bear markets, where it keeps you in the whole way up and gets you out before the worst of a prolonged decline.

**When it fails:** choppy markets that oscillate around the average, where it buys and sells repeatedly at a small loss each time. It also gives back a chunk of every top, because the average only crosses well after the high.

**Evidence:** The strongest-documented trend edge in the source research — Faber and its replications report roughly buy-and-hold returns at about half the drawdown, and 200-day versus 252-day is statistically indistinguishable, which means robust rather than curve-fitted. On BTC specifically the correction notes the filter materially reduces max drawdown (roughly -77% to -64%) but barely beats buy-and-hold on total return and whipsaws a lot; precise percentages beyond that come from unverifiable sites.
