---
name: supertrend
timeframe: 1h
markets: [BTCUSDT, ETHUSDT, SOLUSDT]
params: {atr_period: 10, multiplier: 3.0}
tags: [trend, atr, idea]
---

# Supertrend

Follow the trend using an ATR band that only ever moves in the direction of the trend.
Compute a band at `multiplier x ATR(atr_period)` either side of the median price. The band
ratchets: once it has moved up it never moves down while price stays above it, and the
mirror for shorts. Go long when the close crosses above the upper band and the trend flips
up; go short on the opposite flip. The band itself is the stop, so it trails automatically.

**When it works:** sustained directional moves, where the ratchet keeps you in.

**When it fails:** chop. Each flip is a loss, and the band flips often when the range is
narrower than the ATR.
