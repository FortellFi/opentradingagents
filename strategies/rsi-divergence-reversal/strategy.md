---
name: rsi-divergence-reversal
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  rsi_period: 14
  pivot_lookback: 5
  atr_period: 14
  atr_stop: 2.0
tags: [idea, divergence, mean-reversion]
---

# RSI divergence reversal

A bullish divergence is when price makes a lower low but RSI makes a higher low — the market
reached a new price extreme with less selling force behind it. This strategy identifies two
confirmed swing lows, checks that price fell but RSI rose between them, and only enters once
price breaks above the pivot high that sat between those two lows, which is what turns an
observation into a trade. The target is the previous swing high and the stop goes below the
second low, at 2 x ATR, because divergences can repeat three or four times before price
cares.

**When it works:** by hand, at major turns, where a skilled reader gets 55-65%. The required
break of the intervening pivot is what stops it being a pure guess.

**When it fails:** mechanically, it collapses — the honest summary is that automating this
has not been shown to work. Worse, it **repaints**: a swing low is only a swing low once
later bars confirm it, so a divergence that is visible in historical data was not visible
when you would have had to trade it. Any backtest of this is optimistic by construction, and
in a trend it hands you one counter-trend entry after another.

**Evidence:** discretionary readers report 55-65%, but mechanically it collapses: MACD
divergence across 22 stocks gave 186 trades with an edge too small to act on, and S&P bullish
divergence won 61.4% against bearish 54.8%. The source flags the repainting directly, and
notes that the most popular TradingView "RSI Divergence" script with 20,140 boosts is
literally `rsi(close,5) - rsi(close,14)` — an RSI spread that never compares price at all.
