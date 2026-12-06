---
name: fair-value-gap-fill
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 50
tags: [levels, idea]
---

# Fair value gap

A fair value gap is a three-candle sequence where the first and third candles do not overlap, leaving
a band of price that was skipped during an impulse. The idea, taught widely as smart money concepts,
is that price returns to rebalance that band: so in an uptrend place a limit at the upper edge of a
bullish gap, target the swing high the impulse made, and put the stop just below the lower edge of
the gap. Read the evidence below before trading it.

**When it works:** mechanically it is the cleanest primitive in this family — pure candle geometry,
no levels to draw, no parameters to fit. Entries sit deep inside a pullback, so stops are tight.

**When it fails:** the premise does not hold up. Gaps get filled at almost exactly the rate any
random price level gets filled, so "price must rebalance the gap" carries no information, and a
strategy built on it is paying spread and slippage for a coin flip.

**Evidence:** the source research tested this directly and found it does not work: **fair value gaps
fill at 83.4% versus 83.5% for random price levels** — the claim is statistically empty. A
counter-preprint claiming 78% win rate and +265R over 473 trades has no out-of-sample test, no random
baseline and no costs. No peer-reviewed test of smart money concepts as taught exists at all.
