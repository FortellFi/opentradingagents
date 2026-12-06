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

**When it works:** nowhere reliably. It is here to make the dashboard move: on 1-minute
candles it signals every few minutes, which is what you want when you are checking that
alerts, fills and the trading flow all work end to end.

**When it fails:** with costs on. Its own backtest is -0.81% ignoring fees and -46.80%
with them, over 235 trades - the fees decide the result before the market does.

**Evidence:** the catalog calls the MA crossover family "the most-published, most-failing
idea in retail", and a 14.3-million-test sweep found no economic edge. Treat this as a
test fixture, not a strategy.
