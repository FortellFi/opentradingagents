---
name: tsmom-absolute-momentum
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 400
params:
  momentum_days: 252
  skip_days: 21
  atr_period: 14
  atr_stop: 3.0
tags: [trend, momentum, idea]
---

# Time Series Momentum (12-1)

Ask one question of a single market: is its own return over the past twelve months positive, ignoring the most recent month? If yes, hold it long; if no, go flat. Nothing is compared to anything else, which is why it is called absolute momentum — the market competes only against its own past. The rule is checked once a month. It carries no stop of its own, so one is added at 3x ATR(14) below entry to set position size; the monthly check is the normal exit.

**When it works:** long trends of either sign, across almost every liquid asset ever tested. Skipping the most recent month avoids the short-term reversal that tends to follow a sharp move.

**When it fails:** sharp V-shaped reversals, where a twelve-month lookback checked monthly can be a quarter late getting out and late getting back in. It is also a portfolio idea run here on one symbol, where the smoothing from many uncorrelated markets is gone, so the single-asset equity curve is far bumpier than the published research implies.

**Evidence:** Over 100 years of out-of-sample replication (Moskowitz, Ooi and Pedersen), low overfitting risk, robust across lookback lengths, and the research confirms it works on BTC and ETH. The caveat it names: Sharpe fell after 2009 on QE and crowding, and the documented return lives in the multi-market portfolio version rather than one instrument.
