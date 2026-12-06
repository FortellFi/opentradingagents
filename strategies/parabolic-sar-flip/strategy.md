---
name: parabolic-sar-flip
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  af_start: 0.02
  af_step: 0.02
  af_max: 0.2
tags: [trend, idea, trailing-stop]
---

# Parabolic SAR Flip

Parabolic SAR plots a dot that creeps toward price from below in an uptrend and from above in a downtrend, speeding up every time price makes a new extreme. When price closes through the dot, the dot jumps to the other side and the position flips: long becomes short and short becomes long, so you are always in the market. The dot itself is the stop, which means no separate stop is needed and position size comes straight from the distance between entry price and the dot.

**When it works:** as a trailing exit on a position you entered some other way, in a steady trend where the accelerating dot banks most of the move before the trend ends.

**When it fails:** as an entry signal, and in sideways markets generally. The acceleration is driven by time and new extremes rather than volatility, so after a fast run the dot sits so close to price that a single normal pullback flips you out and straight into a losing reverse trade.

**Evidence:** The research calls it poor as an entry; the consensus it reports is to enter on something else and keep Parabolic SAR only as the trailing exit, where one test improved a system from 4% to 7% monthly. A roughly 63% win rate on daily Heikin-Ashi bars is also cited, with no independent verification.
