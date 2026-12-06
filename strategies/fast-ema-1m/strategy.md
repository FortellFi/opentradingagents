---
name: fast-ema-1m
timeframe: 1m
markets: [BTCUSDT, ETHUSDT]
lookback: 100
params:
  fast: 5
  slow: 13
  atr_period: 14
  atr_stop: 1.5
  reward_risk: 1.5
risk:
  risk_per_trade_pct: 0.5
tags: [test, scalping, ema]
version: 0.1.0
author: opentradingagents
license: Apache-2.0
---

# fast-ema-1m (for testing)

A fast EMA 5/13 crossover on 1-minute candles. Long when the 5 EMA crosses above the 13,
short on the opposite cross, with an ATR stop and a 1.5R target. It signals every few
minutes, which makes it useful for watching the live dashboard, alerts and the trading
flow work end to end.

It is **not** a strategy to trade: backtests exclude fees, and on 1-minute candles real
exchange fees (about 0.1% per side on Binance spot) are larger than most of its moves.
