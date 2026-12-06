---
name: three-bar-reversal
timeframe: 1h
markets: [BTCUSDT, ETHUSDT]
lookback: 300
params:
  lookback_bars: 20
tags: [levels, idea]
---

# Three bar reversal

The cheapest objective way to say "that was a swing low": bar one closes down, bar two makes a lower
low, and bar three closes above bar two's high. Enter long on that third close, target the most
recent confirmed swing high, and put the stop below bar two's low. There are no parameters at all,
and nothing is known only in hindsight — the signal is complete at the third candle's close.

**When it works:** as a precise trigger on top of a level you already care about, such as a prior-day
low or a round number. It turns a zone into one bar with a defined entry and a defined stop.

**When it fails:** on its own it fires constantly and most of the signals are noise, so win rate and
expectancy are poor without a level or trend filter. In a strong downtrend every small bounce prints
one.

**Evidence:** the research describes it as the cheapest objective swing-low detector with zero
parameters, but very common and therefore low-selectivity, and says it needs a level filter. No
independent test in the source research.
