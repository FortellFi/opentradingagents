---
name: fifty-two-week-high
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 400
params:
  high_window: 252
  proximity_pct: 2.0
  exit_window: 50
  atr_period: 14
  atr_stop: 2.5
tags: [momentum, anchoring, idea]
---

# 52-week high proximity

How close price sits to its own 52-week high is itself the signal, not just a way of sorting a
basket. Go long when the close comes within 2% of the highest high of the last 252 days, hold while
it stays near that ceiling, and exit when the close drops under the lowest close of the last 50 days.
The stop goes 2.5 x ATR below entry, which both caps the loss and sets the size.

**When it works:** near an old high there is no overhang of trapped sellers, and the round-number
anchoring effect means buyers hesitate just below the high and then chase once it goes. That gives
the breakout follow-through the strategy needs.

**When it fails:** choppy markets that poke the high and fall back produce a string of small losses,
and a position opened at a new high is by construction opened at the most expensive price of the
year, so a regime turn hits immediately and at full size.

**Evidence:** the source research names proximity to the 52-week high as one of only three survivors
of a 32-backtest validation study, and credits it with a mechanism (anchoring) rather than a sort,
which is why it is ranked above most factor ideas. Caveat from the same research: it is normally
documented cross-sectionally across many stocks, so the single-symbol form here is the weaker,
untested version.
