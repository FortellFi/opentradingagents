---
name: awesome-oscillator-saucer
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  fast: 5
  slow: 34
  atr_period: 14
  atr_stop: 2.0
tags: [idea, momentum, pattern]
---

# Awesome Oscillator saucer

The Awesome Oscillator is simply the difference between a fast and a slow average of candle
midpoints, drawn as a histogram of green and red bars. The saucer setup ignores the level
and reads the sequence of colours instead: with the oscillator above zero, two red bars
followed by a green one means a small dip inside an up move has just finished, and that
green bar is the entry. The position is closed when the oscillator crosses zero against you,
and the stop goes 2 x ATR below entry.

**When it works:** clean trending phases, because it is really a buy-the-dip rule that only
operates while momentum is still positive. Its rules are unusually precise for a chart
pattern — including an explicit invalidation (a zero cross between the two peaks kills the
twin-peaks variant) — which makes it mechanisable rather than a matter of opinion.

**When it fails:** sideways markets. Underneath the colour-reading it is still just a
fast-minus-slow moving-average difference, so it inherits every whipsaw problem of a moving
average crossover: in chop the colours alternate and you get a stream of entries that are
stopped out.

**Evidence:** the catalog praises the precision and codeability of the rules, including the
explicit invalidation, but gives no performance numbers and notes it inherits moving-average
whipsaw. No independent test in the source research.
