---
name: example-ma-cross
author: opentradingagents
version: 0.1.0
license: Apache-2.0
example: true
mode: algo
family: trend
markets: [BTCUSDT]
timeframe: 4h
lookback: 120
params:
  fast: 20
  slow: 50
  stop_pct: 5
risk:
  risk_per_trade_pct: 1.0
  max_leverage: 1.0
  allow_short: false
tags: [example, trend, moving-average]
built_from: [moving-average]
---

An example to watch on paper, not a find and not a recommendation. It buys when the 20 candle average crosses above the
50 candle average, and sells when it crosses back below.

It came with the app, so you can see what a strategy on paper looks like while your agent looks for ideas of your own.
Nobody chose or tested it for your goal or your account.

- **Buy** when the average of the last 20 closes crosses above the average of the last 50.
- **Sell** when it crosses back below, or at the stop, 5% under the price at the signal.
- Only buys, never sells short.

**When it does well:** a long, steady rise. **When it does badly:** a market that goes sideways, where the two averages
cross again and again and each cross costs a little.
