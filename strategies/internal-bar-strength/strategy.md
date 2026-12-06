---
name: internal-bar-strength
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 500
params:
  ibs_entry: 0.2
  ibs_exit: 0.8
  trend_sma: 300
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, candle-structure]
---

# Internal Bar Strength reversion

Internal Bar Strength asks one simple question about a candle: where did it close inside its
own high-low range? Divide (close - low) by (high - low) and you get a number between 0 and
1. A reading under 0.2 means the day closed near its very bottom — sellers had the last word
— and this strategy buys that. It exits when a later candle closes in the top fifth of its
range (IBS above 0.8), usually within a few days, and it only takes trades while price is
above its 300-day average. The stop sits 2 x ATR below entry, added here because the
published rules carry no stop and a weak close can be followed by many more.

**When it works:** liquid indices and large caps in ordinary conditions, where a weak close
is noise rather than news. It is the most reliably reproduced short-term reversion signal in
the research, and it has nothing to tune — IBS is just arithmetic on one candle.

**When it fails:** a sustained decline. Every day of a crash closes near its low, so this
fires again and again into the fall, and the ATR stop is the whole defence. It also holds
positions only 12-15% of the time, so its headline numbers are not comparable with a
fully-invested benchmark.

**Evidence:** SPY 1993-2026, 12.67% CAGR at Sharpe 0.97; Nasdaq 2000-2026, 629 trades with
410 wins. A QQQ variant (lower band = 10-day high minus 2.5 x the 25-day mean range, long
when the close is below the band and IBS under 0.3) claims Sharpe 2.11 and 13.0% CAGR versus
9.2% buy-and-hold with -20.3% drawdown. Both caveats are load-bearing: that test used **no
transaction costs**, and only 12-15% time in market, so the Sharpe is not comparable to a
fully invested strategy.
