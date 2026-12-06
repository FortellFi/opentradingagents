---
name: ichimoku-cloud
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  tenkan: 9
  kijun: 26
  senkou_b: 52
  displacement: 26
tags: [trend, idea, ichimoku]
---

# Ichimoku Cloud Breakout

Ichimoku builds a shaded band (the cloud) from the midpoints of recent highs and lows and shifts it forward in time, so the chart shows a band of support and resistance ahead of price. Go long when price closes above the cloud with the fast line above the slow line and the lagging confirmation line above the price of 26 bars ago; all three must agree. Exit when price closes back inside the cloud. The far edge of the cloud is the stop, which is where position size comes from.

**When it works:** sustained trends with shallow pullbacks, where price stays clear of the cloud for long stretches and the band acts as a visible floor.

**When it fails:** ranges, where price slices in and out of a flat cloud. A particular trap the research names: do not buy a break above a cloud that is itself bearish, because the band ahead is still falling.

**Evidence:** The research reports it cuts drawdown but rarely beats buy-and-hold, and warns that five correlated lines give a large overfitting surface. No independent test in the source research.
