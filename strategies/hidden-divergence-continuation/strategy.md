---
name: hidden-divergence-continuation
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  rsi_period: 14
  pivot_lookback: 5
  trend_ema: 50
  atr_period: 14
  atr_stop: 2.0
tags: [idea, divergence, trend-continuation]
---

# Hidden divergence continuation

Hidden divergence is the mirror image of the usual kind: price makes a *higher* low while the
oscillator makes a *lower* low. That shape says the dip was shallow in price but deep in
momentum — a hard flush that did not actually break the uptrend. This strategy only looks for
it while price is above its 50-period average, enters at the confirmed higher low, targets
the previous trend high, and stops out 2 x ATR below entry, under the higher low.

**When it works:** inside an established uptrend. It scores better than ordinary divergence
precisely because it trades with the trend rather than against it, so it is not fighting the
dominant force in the market.

**When it fails:** when the trend you are continuing has quietly ended, at which point the
"higher low" becomes the first lower high of a new downtrend. It also shares the fatal
testing problem of all divergence work: swing points are only identifiable after later bars
confirm them, so the pattern **repaints** and any backtest sees signals that were not
available in real time.

**Evidence:** reported 65-75% win rate, higher than ordinary divergence because it trades
with the trend — but the catalog states plainly that it is far less tested and that these
numbers should be treated as unaudited. The repainting problem applies here as much as to
regular divergence.
