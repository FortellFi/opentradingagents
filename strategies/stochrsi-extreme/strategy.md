---
name: stochrsi-extreme
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  rsi_period: 14
  stoch_period: 14
  entry_level: 20
  exit_level: 80
  atr_period: 14
  atr_stop: 2.0
tags: [idea, mean-reversion, oscillator]
---

# StochRSI extreme exit

StochRSI applies the Stochastic formula to RSI values instead of to price: it asks where
today's RSI sits within its own recent range. The effect is that extremes appear even in
markets where raw RSI never gets near 30 or 70, so a market that merely drifts lower still
generates readings. This buys when StochRSI crosses back up out of the 20 zone and sells
when it reaches 80, with the stop 2 x ATR below entry because an oscillator leaving oversold
does not oblige price to follow.

**When it works:** quiet markets whose moves are too small to saturate ordinary RSI. It
produces high-accuracy, short-duration trades and spends most of its time flat.

**When it fails:** trends, and it is noisier than the thing it is built on — running a
Stochastic over an already-smoothed series amplifies small wiggles into full-scale signals,
so false crosses are common. Capital efficiency is poor: roughly 10% time invested means
most of your money is idle, and the annual return reflects that.

**Evidence:** one tested variant: 78% win rate, 15% maximum drawdown, about 10% time
invested, 4.85% annual return — high accuracy, low capital efficiency. Single-variant
result, so treat it as indicative rather than established.
