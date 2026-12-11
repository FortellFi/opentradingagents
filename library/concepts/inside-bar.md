# Inside Bar

Also known as: ID/NR4.
A Chart & Candlestick Patterns concept (Single/multi-bar (western)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Inside Bar?

An inside bar is a bar whose entire range sits within the range of the bar before it: a lower high and a higher low than the preceding 'mother bar'. It records contraction. For one full period the market failed to test either extreme of the previous bar, so the auction is coiling rather than traveling. Consecutive inside bars deepen the compression, each new bar nesting inside the last, and the structure only resolves when price finally breaks one side of the mother bar's range.

The pattern itself is direction-neutral; the [breakout](https://www.luxalgo.com/library/concept/breakout/) supplies the direction. Two standard readings follow from context. Inside a trend, an inside bar is a pause, a one-bar flag that often precedes continuation. At major levels, a cluster of inside bars is pre-breakout compression, the bar-level cousin of a [volatility contraction pattern](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/). The alias ID/NR4 comes from Toby Crabel's day-trading research: an inside day that is also the narrowest-range day of the last four, a compression screen for next-day breakout plays. The honest caveat is that inside-bar breaks fail routinely; the [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) of the pattern is common enough to have its own named counter-pattern.

## How to identify an Inside Bar

Detection is a strict range comparison; the judgment is in the context.

1. Compare extremes with the prior bar: the high must be below the mother bar's high and the low above its low. Strict definitions exclude equal highs or lows; some coded versions allow them, so pick one rule and keep it.
2. Count the compression: note whether it is a single inside bar or a nested series, and whether the mother bar itself was unusually wide, which makes the containment less meaningful.
3. Read the context: an inside bar after an impulse leg in a trend leans continuation, while one sitting on a major level is a coiled breakout candidate in either direction.
4. Mark the triggers: the mother bar's high and low are the conventional breakout levels for entries, stops, or both.

## How traders use it

- As a breakout trigger: stop orders beyond the mother bar's extremes, sometimes bracketing both sides, with the market's break choosing the direction and the opposite extreme serving as the invalidation.
- As a with-trend continuation entry: in an established trend, traders take only the break in the trend's direction, often adding a [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) so counter-trend breaks are ignored.
- As a volatility screen: ID/NR4 and NR7 style scans use inside bars and narrow ranges to shortlist symbols primed for range expansion, in the spirit of Crabel's [opening range breakout](https://www.luxalgo.com/library/concept/opening-range-and-orb/) work.
- As the seed of failure plays: because early breaks of the coil often trap, the hikkake pattern explicitly fades a failed break of the inside bar's range within the next few bars.

## Inside Bar vs similar patterns

- **Harami** (https://www.luxalgo.com/library/concept/harami/): The harami compares real bodies (the second body inside the first), while the inside bar compares full ranges including wicks. Neither strictly implies the other: an inside bar's body can sit outside the prior candle's body, and a harami's shadows can poke beyond the prior candle's range.
- **NR4/NR7 Narrow-range Bars** (https://www.luxalgo.com/library/concept/nr4-nr7-narrow-range-bars/): NR bars measure relative narrowness, the smallest range of the last four or seven bars, without requiring containment; the inside bar requires containment without requiring narrowness. Crabel's ID/NR4 is the deliberate intersection: contained and unusually narrow.
- **Hikkake** (https://www.luxalgo.com/library/concept/hikkake/): The hikkake starts from an inside bar: price breaks one side of the inside bar's range, fails within a few bars, and comes back through the other side. It is the inside bar's false-break sequel rather than a competing pattern.

## FAQ

### Which direction do you trade an inside bar?

The pattern does not say; the break does. Common approaches are bracketing the mother bar with stop orders on both sides and letting the market choose, or filtering to trade only breaks aligned with the prevailing trend or higher-timeframe bias. Either way the break can fail, so the opposite side of the range is the usual invalidation.

### What is ID/NR4?

It is Toby Crabel's label for an inside day that is also the narrowest-range day of the last four sessions: containment plus unusual narrowness. The idea is that compressed days tend to precede range expansion, so ID/NR4 serves as a screen for next-session breakout setups. It identifies compression, not direction, and the expansion is not guaranteed.

### Do multiple inside bars in a row mean anything?

They deepen the compression: each bar nesting inside the last narrows the traded range, similar in spirit to a small triangle. Multi-bar coils give a cleaner mother-bar reference and a more defined breakout level, but they also tend to attract more breakout traders, so the first break is not automatically the true one.

## Implementations in the Library

- The Strat (LuxAlgo): https://www.luxalgo.com/library/indicator/the-strat/

## Related concepts

- Two-bar Reversal: https://www.luxalgo.com/library/concept/two-bar-reversal/
- Three-bar Reversal: https://www.luxalgo.com/library/concept/three-bar-reversal/
- Pin Bar: https://www.luxalgo.com/library/concept/pin-bar/
- Engulfing Bar: https://www.luxalgo.com/library/concept/engulfing-bar/
- Exhaustion Bar: https://www.luxalgo.com/library/concept/exhaustion-bar/
- Hikkake: https://www.luxalgo.com/library/concept/hikkake/
- Classic Bar Setups: https://www.luxalgo.com/library/concept/classic-bar-setups/
- Wide-range Bar: https://www.luxalgo.com/library/concept/wide-range-bar/
- The Strat: https://www.luxalgo.com/library/concept/the-strat/
- Outside Bar: https://www.luxalgo.com/library/concept/outside-bar/

---

Source: https://www.luxalgo.com/library/concept/inside-bar/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/