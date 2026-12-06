---
name: rsi-midline-regime
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  rsi_period: 14
  upper_band: 55
  lower_band: 45
  atr_period: 14
  atr_stop: 2.5
tags: [idea, momentum, regime, rsi]
---

# RSI midline regime

The same RSI that most people use to spot extremes can be read a completely different way:
above 50 means buyers are in control, below 50 means sellers are. This strategy ignores the
30 and 70 lines entirely and goes long when RSI closes above 55, staying in until it closes
below 45. The gap between 45 and 55 is a dead zone that stops the position flipping every
time RSI brushes the midline. The stop goes 2.5 x ATR below entry, which also caps the loss
when the signal is simply wrong.

**When it works:** trending markets. It produces far fewer and much longer trades than any
extreme-reading system, which means commission and spread eat a much smaller share of each
win.

**When it fails:** sideways chop, where RSI crosses the band repeatedly and you pay the
spread each time. Note the bigger hazard: this rule is the exact opposite of buying oversold
RSI on the same indicator, so running it alongside an RSI reversion strategy means two parts
of the same book fighting each other.

**Evidence:** the catalog reports qualitatively that it gives fewer, longer trades that
survive trading costs better, and flags directly that it contradicts oscillator-extreme
reversion on the same indicator. No independent test in the source research.
