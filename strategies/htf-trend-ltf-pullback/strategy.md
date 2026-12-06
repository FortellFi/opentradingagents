---
name: htf-trend-ltf-pullback
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 500
params:
  htf_bars: 6
  htf_ma: 50
  rsi_period: 14
  rsi_oversold: 35
  atr_period: 14
  atr_stop: 1.5
tags: [trend, pullback, idea, multi-timeframe]
---

# Higher Timeframe Trend, Lower Timeframe Pullback

Build a slower chart out of the same candles — group six 4-hour bars into one daily bar — and use that slower chart for direction only: trade long only while its 50-period average is rising. Then drop back to the 4-hour chart and wait for the opposite condition, an oversold RSI, meaning the market has dipped against a trend that is still intact. Enter on a stop order just above the prior bar's high so the dip has to resolve upward before you are filled, and exit when the slower trend turns down. The stop sits 1.5x ATR(14) below entry and sets the position size.

**When it works:** the framework, not the indicators. Only buying weakness in the direction of the bigger trend recurs in nearly every profitable trend system, and the buy-stop entry means a dip that keeps falling never fills.

**When it fails:** when the higher timeframe trend is stale — the slow average is still rising while the market has already topped, so you are buying dips into a new downtrend. The deliberate sign inversion between timeframes also means every signal is ambiguous by design, and the mechanical version performs no better than mediocre.

**Evidence:** The research calls the mechanical version mediocre but the framework durable, recurring in nearly every profitable trend system. No independent test in the source research.
