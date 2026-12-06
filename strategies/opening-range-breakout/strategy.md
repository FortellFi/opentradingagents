---
name: opening-range-breakout
timeframe: 15m
markets: [AAPL, MSFT, NVDA]
data: fortell
params: {range_bars: 2, atr_period: 14, atr_stop: 1.0, reward_risk: 2.0}
tags: [stocks, intraday, breakout, idea]
---

# Opening range breakout

A classic stock-market intraday idea. Take the high and low of the first N bars after the
open as the day's opening range. Go long when price closes above the range high, short
below the range low, once per day. Target 2R, stop below the range. Flat by the close.

**When it works:** days with a real catalyst, where the open sets the direction.

**When it fails:** quiet days. Price crosses the range in both directions and stops you
out twice. Needs the market's trading hours, so it only makes sense on a venue that has
them - this is why `data: fortell`, which carries US stocks.
