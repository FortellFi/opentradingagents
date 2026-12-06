---
name: connors-double-seven
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  hl_window: 7
  trend_sma: 200
  atr_period: 14
  atr_stop: 2.5
tags: [mean-reversion, idea]
---

# Connors Double 7

A long-only dip buy that only operates in an uptrend. Require the close to be above the 200-day SMA,
then buy when the close is the lowest of the last 7 days, and exit when the close is the highest of
the last 7 days. The published rule has no stop at all; this version adds one 2.5 x ATR below entry,
both to bound the loss and because the stop distance is what sizes the position.

**When it works:** shallow pullbacks inside an established uptrend. The 200-day filter keeps the
strategy out of bear markets, which is where unstopped dip buying does its damage, and the
symmetric 7-day exit gets you out quickly when the bounce comes.

**When it fails:** the original exit is the documented structural weakness — a position opened early
in a decline keeps making new 7-day lows and never makes a 7-day high, so it stays open all the way
down. The added ATR stop fixes the ruin case but costs expectancy, because this family of
mean-reversion systems is built to take its losses in drawdown rather than at a stop.

**Evidence:** no independent out-of-sample test of Double 7 itself in the source research. The
closest evidence is on the sibling RSI(2) system: 88,750 trades on Russell-3000 stocks show average
P/L per trade decaying from 0.52% over the full period to 0.33% in the last two years, win rate
stable near 65%, and average win 1.22% against average loss 2.10% — meaning a 1 to 2 percentage
point drop in win rate flips the strategy negative. The same research notes that adding a stop
empirically hurt average returns for these systems, and that its author only trades them above the
200-day MA.
