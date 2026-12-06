---
name: heikin-ashi-flip
timeframe: 1d
markets: [BTCUSDT, ETHUSDT]
lookback: 250
params:
  atr_period: 14
  atr_stop: 2.0
tags: [trend, idea, heikin-ashi]
---

# Heikin-Ashi Colour Flip

Heikin-Ashi redraws each candle from a blend of the current and previous bar's open, high, low and close. The smoothing makes trends show up as long unbroken runs of one colour. Go long on the first green Heikin-Ashi candle after a run of red ones, and exit on the first red candle after the green run. Orders are priced off the real candle, never the Heikin-Ashi one. The stop sits 2x ATR(14) below the real entry price, added here because a colour change is not a price level.

**When it works:** trending markets with noisy individual bars, where the smoothing stops you being shaken out by single-bar reversals that do not break the trend.

**When it fails:** the critical trap is that the Heikin-Ashi close is an average, a price that never traded, so filling at it is impossible. A large share of the published edge for this idea is exactly that bug. The smoothing also delays every turn, so the exit always gives back more than the chart suggests.

**Evidence:** A study across 30 stocks and 360 combined years reports it beat 66% of the underlyings, and monthly S&P 1960-2025 drawdown of 29.9% versus 52.6% buy-and-hold. The research flags the never-traded-price trap in the same breath: signal on Heikin-Ashi, fill on real bars.
