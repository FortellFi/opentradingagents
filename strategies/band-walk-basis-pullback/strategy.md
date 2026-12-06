---
name: band-walk-basis-pullback
timeframe: 4h
markets: [BTCUSDT, ETHUSDT]
lookback: 200
params:
  period: 20
  std: 2.0
  walk_bars: 5
  walk_min: 3
tags: [volatility, trend, pullback, idea]
---

# Band walk pullback to the basis

When price is genuinely walking a Bollinger band, the band touch is not a reversal signal -
it is the trend showing itself, and the trade is the dip back to the middle. Require at
least 3 of the last 5 closes outside the upper band, then wait for a pullback that touches
the 20-period basis and closes back above it, and go long there. Exit on a close below the
basis. The stop goes just under the pullback low, which is close to the entry, so the same
risk buys a bigger position than a band-touch entry would.

**When it works:** established, one-directional trends that breathe. Reported win rate is
60-70% because the entry only exists once the trend has already proven itself.

**When it fails:** frequency is very low, and the strongest trends never come back to the
basis at all. A trend that ends exactly at your pullback gives you the worst possible fill.

**Evidence:** The catalog puts the win rate at 60-70% with very low frequency and says the
idea's real value is as a veto on band fading: "selling every upper-band touch in a trend
is the most expensive BB mistake." No independent backtest of the pullback entry itself is
given in the source research.
