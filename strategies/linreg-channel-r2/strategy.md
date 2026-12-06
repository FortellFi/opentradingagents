---
name: linreg-channel-r2
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  window: 100
  r2_enter: 0.7
  r2_exit: 0.5
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, regression]
---

# Linear Regression Channel with R-Squared Gate

Fit a straight line through the last 100 closes. The slope says which way the market is going; R-squared, a number between 0 and 1, says how tidily the prices actually hug that line, so it scores trend quality rather than guessing at it. Enter long when the slope is positive and R-squared is above 0.7, buying a pullback to the fitted line, and exit when the slope flips or R-squared drops below 0.5. The stop goes 2x ATR(14) below entry, added here because the channel gives a sloping line rather than a fixed level.

**When it works:** clean, orderly trends. The R-squared gate is a less arbitrary trend-strength test than picking a threshold on an indicator like ADX, and it keeps you out of moves that are directional but ragged.

**When it fails:** the rolling regression window repaints — the fitted line over past bars changes as new bars arrive, so a chart that looks obviously tradable in hindsight was not that shape at the time. Any backtest that reads the current fit over past bars will overstate the edge badly. It is also late by construction, since a trend needs many bars before R-squared rises.

**Evidence:** The research singles out the R-squared gate as the valuable part, less arbitrary than an ADX threshold, and flags the repainting window explicitly. No independent test in the source research.
