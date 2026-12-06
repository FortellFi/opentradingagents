---
name: down-close-streak
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 400
params:
  streak: 3
  trend_sma: 200
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, price-action]
---

# Three down closes

The simplest mean-reversion rule there is: count how many days in a row closed lower than
the day before, and buy after the third one. The size of each drop does not matter, only
that it happened, so there is literally nothing to tune and nothing to overfit. The position
is closed on the first up close (or the next open, if you prefer the stricter version), and
only taken while price is above its 200-day average. A stop goes 2 x ATR below entry,
because three down days can very easily become ten.

**When it works:** choppy markets where short runs of selling are just noise. Its real job
is as a benchmark: any oscillator system you build should beat "buy three down days", and if
it doesn't, the oscillator is adding nothing but complexity.

**When it fails:** a trend down. A streak counter cannot tell a three-day wobble from the
start of a bear market, so in a real decline it buys the third day, then the sixth, then the
ninth. Only the stop separates this from averaging into a crash.

**Evidence:** 714 SPY trades, 62% win rate, +0.26% average per trade, profit factor 1.7,
5.5% CAGR at 8% exposure, -17% maximum drawdown. Modest but honest — and the research
explicitly names this as the null hypothesis the fancier oscillators must beat.
