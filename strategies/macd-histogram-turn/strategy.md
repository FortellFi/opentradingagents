---
name: macd-histogram-turn
timeframe: 1d
markets: [AAPL, MSFT, NVDA]
data: fortell
lookback: 300
params:
  fast: 12
  slow: 26
  signal: 9
  atr_period: 14
  atr_stop: 2.0
tags: [idea, momentum, macd]
---

# MACD histogram trough turn

The MACD histogram is the gap between the MACD line and its signal line. Because it measures
the change in a change, it starts shrinking while price is still falling — so it flags that
selling is slowing a few bars before the lines themselves cross. This strategy buys the first
bar where the histogram ticks up from a trough while still below zero, and exits when the
histogram turns back down. The stop goes 2 x ATR below entry, since deceleration is not the
same thing as a reversal.

**When it works:** at turning points in liquid, well-behaved markets, where it gets you in
three to five bars earlier than a crossover system. Of the whole MACD family this variant has
the best measured win rate.

**When it fails:** choppy markets, where the histogram ticks up and down constantly and
produces a stream of entries that go nowhere. Entering before the crossover also means
entering before confirmation, so a fair share of trades are stopped out for nothing.

**Evidence:** highest win rate of the MACD family in an academic comparison; 10.2% CAGR and
0.98 Sharpe on Russell 1000 stocks 2010-2025. For contrast, plain MACD crossovers managed
972 trades with only 41.1% profitable after costs and beat buy-and-hold on just 3 of 22
assets — the histogram variant is the good one, and the zero-cross variant is the weakest.
