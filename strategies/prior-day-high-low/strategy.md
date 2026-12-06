---
name: prior-day-high-low
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  day_bars: 24
tags: [levels, idea]
---

# Prior day high and low

Yesterday's high and low are the two levels almost every trader can see, and they are fixed by the
calendar rather than chosen by you, so there is nothing to tune. Enter long when an hourly candle
closes above the prior day's high and the next candle holds above it; enter short on the mirror case
below the prior day's low. Exit at the opposite prior-day level or at the end of the following day.
The stop sits just back inside the range, below the prior day's high for a long, above the prior
day's low for a short.

**When it works:** on days that trend out of yesterday's range, where the break is the start of the
move and the opposite level is a real magnet for the target.

**When it fails:** on balance days price pokes through both levels and closes back inside, so you get
stopped on both sides of the same range. The calendar day boundary in a 24-hour market is an
arbitrary choice and moving it changes every result.

**Evidence:** the source research says these levels have **no standalone edge** — they are a
coordinate system, and their best use is as the *target* set for other setups. What they do have is
zero fitting freedom and zero parameters.
