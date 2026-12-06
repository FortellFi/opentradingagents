---
name: momentum-crash-filter
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 400
params:
  roc_period: 90
  vol_window: 20
  vol_median_window: 200
  atr_period: 14
  atr_stop: 2.5
tags: [trend, volatility, risk, idea]
---

# Momentum crash filter

Momentum's defining failure is not being wrong slowly, it is the crash — a violent reversal that
gives back months of gains at once, and it arrives when momentum's own volatility is already
elevated. This goes long when the 90-bar rate of change is positive AND the 20-bar realized
volatility of returns is below its 200-bar median, and exits when either condition breaks. The stop
is 2.5 x ATR below entry, so the position shrinks automatically as volatility rises.

**When it works:** steady, low-volatility uptrends, which is where trend following earns most of its
money anyway. The volatility condition stands the strategy down during the churning, high-volatility
phases that precede momentum crashes.

**When it fails:** volatility and returns rise together at the start of a new trend, so the filter
keeps you out of the first leg of the best moves. It also exits on a volatility spike that resolves
upward, turning what would have been a winner into a whipsaw, and a crash fast enough to happen
inside one bar is not filtered at all.

**Evidence:** the source research treats this as addressing momentum's defining failure but is blunt
that vol-scaling is most of the fix, i.e. the edge comes from the volatility sizing rather than from
the crash prediction. Vol-targeted trend with inverse-vol sizing is ranked second-strongest in the
whole catalog, behind only walk-forward testing discipline. No independent test of this specific
on/off gate in the source research.
