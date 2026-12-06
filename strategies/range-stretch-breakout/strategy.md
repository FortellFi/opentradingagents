---
name: range-stretch-breakout
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  range_period: 10
  stretch_k: 0.5
  atr_period: 14
tags: [volatility, breakout, idea]
---

# Range stretch breakout

The entry price is computed before the bar starts, not read off the chart after the fact.
Take the reference open of the period and the average true range of the last 10 periods,
then place a buy stop at open + k x range and a sell stop at open - k x range, with k around
0.5. Whichever side triggers is the trade; the untriggered order is cancelled. Exit at the
next period's open or on an ATR trail. The stop is the opposite stretch level, which is a
known distance away at order time, so size is fixed before any price moves.

**When it works:** best after a quiet period. A narrow recent range with low ATR is the
precondition that turns this from a coin flip into an edge.

**When it fails:** reversal days, where both stops fill and you pay for the whipsaw twice.
The multiplier k is market-specific and has to be refitted, which is exactly where
overfitting creeps in.

**Evidence:** Crabel's century-long test found narrow opening ranges precede large trending
days roughly 68% of the time, and the catalog calls this one of the most durable documented
day-trade edges when paired with a low-ATR precondition. The stated caveats are both-sides
whipsaw on reversal days and that k must be re-fit per market.
