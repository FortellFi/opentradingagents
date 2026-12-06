---
name: ma-pullback-continuation
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  trend_ma: 200
  pullback_ma: 50
  touch_atr: 0.5
  atr_period: 14
  reward_risk: 2.5
tags: [trend, pullback, idea]
---

# Pullback to the Moving Average

Two moving averages do two different jobs. The slow one, 200 periods, only says whether you are allowed to be long: price must be above it. The fast one, 50 periods, is where you buy — wait for price to dip back within half an ATR of it and then close back above it. Exit at the prior swing high or at 2.5 times the risk taken. The stop goes just under the 50-period average, which is both the tightest sensible level and what sets position size.

**When it works:** established trends that breathe. Buying the dip instead of the breakout gives a higher win rate and a much tighter stop than a moving average cross, because the stop sits right under a level the market just respected.

**When it fails:** the first pullback that becomes a reversal, where the average breaks and the tight stop means you are out immediately but the trend filter still says long, so you re-enter into the same decline. "Touch" must be defined exactly — wick, close, or an ATR band — or the backtest means nothing, since the loosest definition finds a trade in every dip.

**Evidence:** The research reports a higher win rate and tighter stop than a plain moving-average cross, with the stop sitting under the average, and warns that an imprecise definition of the touch makes the backtest meaningless. No independent test in the source research.
