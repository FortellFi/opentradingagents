---
name: intraday-seasonality
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  hour_utc: 13
  hold_hours: 3
  atr_period: 14
  atr_stop: 1.5
tags: [seasonality, intraday, idea]
---

# Intraday seasonality

Activity in a 24/7 market is not spread evenly across the day: volume and volatility cluster in the
hours when the big TradFi sessions are awake. This takes a position in the direction of the move
already underway at the start of the chosen hour (13:00 UTC, around the New York open), holds it for
a fixed few hours, and exits on the clock whether it worked or not. The stop sits 1.5 x ATR from
entry, so the hour's own volatility sets the position size.

**When it works:** when the hour really is the active one. Institutional order flow concentrates
around the New York open, so moves started there tend to continue through the window rather than
chop.

**When it fails:** the clock exit cuts the good ones at the same place it cuts the bad ones, and on
quiet days the chosen hour is indistinguishable from any other — you pay the spread for nothing.
Holidays, half-days and low-liquidity weekends break the rhythm the idea rests on.

**Evidence:** the strongest causal identification in the source research: using daylight-saving
transitions as a natural experiment, BTC's volatility peak shifts WITH the 9:30am New York open,
which proves the anchoring rather than assuming it, and the effect is described as strengthening
rather than decaying as institutional share grows. The trap: hour-of-day is a 24-way search, so a
"magic hour" found by scanning all 24 is data-mined — only an hour with a stated mechanism, like a
real session open, carries evidence.
