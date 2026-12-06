---
name: round-number-levels
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 20
tags: [levels, idea]
---

# Round number levels

Humans place orders at round prices, so order density really does pile up at them. Pick the round
increment for the symbol (1,000 on BTC, 100 on ETH), and when price touches an untouched round level
for the first time in a while, fade it: short the first touch from above with the stop a fixed
fraction of the increment beyond the level, targeting the midpoint back to the previous round level.
If a candle closes clearly through the level instead, stand aside or trade the break in that
direction.

**When it works:** in quiet, ranging conditions, where the extra resting liquidity at the level is
enough to absorb a drift into it and push price back.

**When it fails:** in trends and after news, the clustered orders are fuel rather than a wall —
sweeping them accelerates the move, and fading a level in a trend is the worst version of this trade.
The level itself is also where other people's stops sit, which cuts both ways.

**Evidence:** this is the only idea in the levels family with peer-reviewed support for the
underlying fact — integer prices trade roughly three times as often as expected, and stops cluster
just beyond round numbers at 14.4% versus 7.4%. But the same literature finds **little evidence of
actual psychological barriers**: the density is real, the predictable reaction largely is not.
