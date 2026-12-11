# Relative Volume

Also known as: volume MA baseline.
A Volume & Order Flow concept (Volume behavior) in the LuxAlgo Library, with 5 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Relative Volume?

Relative volume (RVOL) expresses current volume as a multiple of what is normal for that symbol at that time. The simplest form divides the latest bar's or day's volume by an average baseline, such as the mean of the prior 20 sessions: a reading of 1 is ordinary, 3 means three times usual participation. Because it is a ratio, RVOL is comparable across symbols whose raw volumes differ by orders of magnitude.

Intraday, the honest version adjusts for time of day. Volume follows a U-shaped curve, heavy at the open and close and thin through lunch, so comparing a mid-morning bar against a flat all-day average misleads. Proper intraday RVOL compares cumulative volume up to this minute against the average cumulative volume at the same minute over prior sessions, a correction covered under [time-of-day effects](https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/).

RVOL matters because volume only means something against its own baseline. Ten million shares is a quiet day in one name and a historic session in another. Normalizing lets scanners rank an entire watchlist by unusual participation, which is how day traders find 'in play' symbols, and it grades how much of a crowd is behind a move. What it does not do is give direction: high RVOL signals attention, not intent.

## How to calculate Relative Volume

RVOL is a ratio; the design decision is what baseline sits in the denominator.

1. Pick a baseline. On daily charts, an average of the prior N sessions' volume (a plain volume moving average) is the standard choice; the lookback defines what 'normal' means.
2. Divide current volume by that baseline: RVOL = current volume / average volume, so 1.0 is normal by construction and 2.0 is double the usual participation.
3. For intraday use, swap in a time-of-day baseline: compare today's cumulative volume at this time against the average cumulative volume at the same time across prior sessions, so the open's natural surge does not register as a signal every morning.
4. Read the ratio against your own cutoffs. There is no universal threshold; what counts as elevated depends on the symbol, the session, and what the reading is being used to do.

## How it's calculated

Current volume expressed as a multiple of its normal level, where 1.0 is average and 2.0 is twice average.

```
RVOL_t = V_t / BaseV_t
Moving-average baseline: BaseV_t = (1/n) × Σ V_(t-i), summed over i = 1 to n
Time-of-day baseline (intraday): BaseV_t = (1/n) × Σ SlotV_j, summed over j = 1 to n
Cumulative session form: RVOL_t = CumV_t / AvgCumV_t

  t: bar index (or intraday time slot)
  V_t: volume of bar t
  BaseV_t: baseline (normal) volume for bar t
  n: baseline length (commonly 20 bars, or 10 to 20 sessions intraday)
  i: summation index over the n prior bars
  j: summation index over the n prior sessions
  SlotV_j: volume of the same time-of-day slot j sessions back
  RVOL_t: relative volume at bar t (1 = average, 2 = twice average)
  CumV_t: cumulative volume from the session open through bar t
  AvgCumV_t: average of the prior n sessions' cumulative volume at the same elapsed time
```

Many implementations include the developing bar in its own moving-average baseline (i = 0 to n - 1), which dilutes the reading; line 2 excludes it.

Intraday, prefer the time-of-day or cumulative forms, since volume follows a U-shaped session curve that a flat average misreads at the open and midday.

A developing bar's RVOL rises as the bar fills and is only final at the close.

## How traders use it

- For screening: ranking a universe by RVOL surfaces the symbols where something unusual is happening today, and premarket RVOL is a staple of [gap-and-go](https://www.luxalgo.com/library/concept/gap-and-go/) scans. A volume spike is the single-bar version of the same anomaly.
- For breakout validation: a [breakout](https://www.luxalgo.com/library/concept/breakout/) attempted on elevated RVOL has, by definition, more participation behind it than one on quiet tape, which is why many systems require [volume at the breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) to exceed some multiple of baseline.
- For regime context: persistently sub-1 readings mark volume dry-up, the quiet contraction that consolidation-based setups deliberately look for, while rising RVOL inside a base warns that resolution may be approaching.
- For event handling: earnings and [macro event days](https://www.luxalgo.com/library/concept/macro-event-days/) produce sessions of elevated RVOL, so some strategies stand down (mean reversion behaves differently in abnormal tape) while others activate only when RVOL confirms a crowd has arrived.

## Relative Volume vs neighboring volume measures

- **Volume Spike** (https://www.luxalgo.com/library/concept/volume-spike/): A spike is a discrete event: one bar far above baseline. RVOL is the continuous measuring stick that defines the spike in the first place, and it also captures milder, sustained elevation that a single-bar test misses.
- **Volume Dry-up** (https://www.luxalgo.com/library/concept/volume-dry-up/): Dry-up is the opposite tail: participation shrinking well below baseline, often inside consolidations. It is a state RVOL detects (readings persistently under 1) rather than a different calculation.
- **Volume Oscillator** (https://www.luxalgo.com/library/concept/volume-oscillator/): The volume oscillator measures the spread between a fast and a slow volume average, so it tracks whether volume is accelerating or fading. RVOL compares volume to a baseline level; the oscillator compares two smoothed versions of volume to each other.
- **Z-score** (https://www.luxalgo.com/library/concept/z-score/): A volume z-score subtracts the mean and divides by standard deviation, so it accounts for how variable a symbol's volume normally is. RVOL's plain ratio is easier to read but treats a jumpy symbol and a steady one identically at the same multiple.

## FAQ

### What counts as high relative volume?

There is no universal number. By construction 1.0 is average, so anything meaningfully above it is elevated for that symbol, and traders set cutoffs to fit their strategy and universe: a threshold that surfaces a handful of names in a quiet market floods the screen during index-wide events. Calibrate to your own watchlist rather than borrowing a magic number.

### Why does intraday relative volume need a time-of-day adjustment?

Because volume is not evenly distributed across the session. Opens and closes are structurally heavy and midday is thin, so dividing a mid-morning bar by a flat all-day average flags the open as unusual every single day. Comparing against the average for the same minute of prior sessions removes that curve and leaves genuine anomalies.

### Does high RVOL tell you which way price will go?

No. RVOL measures participation, not direction: it says an unusual crowd is trading the symbol, which often accompanies range expansion, but the move can resolve either way. It works as a filter that concentrates attention and is usually paired with structure, levels, or a directional signal that supplies the actual bias.

### Is RVOL just the volume moving average?

The moving average is only the denominator. Plotting average volume shows the baseline; RVOL divides current volume by that baseline to produce a normalized ratio, which is what makes readings comparable across symbols and screenable at scale. Same ingredients, but the ratio, not the average, is the indicator.

### Can relative volume be used on crypto and forex?

Yes on centralized crypto exchanges, where per-venue volume is real, though each exchange has its own baseline and there is no consolidated tape. Spot forex reports tick volume rather than true traded size, so RVOL there measures activity frequency, a workable but weaker proxy. Futures volume is centralized and clean for both asset classes.

## Implementations in the Library

- Volume Surprise (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-surprise/
- Volume Forecasting (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-forecasting/
- Periodic Activity Tracker (LuxAlgo): https://www.luxalgo.com/library/indicator/periodic-activity-tracker/
- Volume by Time (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-by-time/
- Session Volume Moving Average (LuxAlgo): https://www.luxalgo.com/library/indicator/session-volume-moving-average/

## Related concepts

- Volume Spike: https://www.luxalgo.com/library/concept/volume-spike/
- Volume at Breakout: https://www.luxalgo.com/library/concept/volume-at-breakout/
- Volume Dry-up: https://www.luxalgo.com/library/concept/volume-dry-up/
- Volume Oscillator: https://www.luxalgo.com/library/concept/volume-oscillator/
- PVO: https://www.luxalgo.com/library/concept/pvo/
- Up/down Volume Ratio: https://www.luxalgo.com/library/concept/up-down-volume-ratio/
- Pocket Pivot: https://www.luxalgo.com/library/concept/pocket-pivot/
- Volume Divergence: https://www.luxalgo.com/library/concept/volume-divergence/
- Bill Williams Market Facilitation Index: https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/
- Better Volume Classifications: https://www.luxalgo.com/library/concept/better-volume-classifications/

---

Source: https://www.luxalgo.com/library/concept/relative-volume/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/