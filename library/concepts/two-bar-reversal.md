# Two-bar Reversal

A Chart & Candlestick Patterns concept (Single/multi-bar (western)) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Two-bar Reversal?

A two-bar reversal is a pair of consecutive, comparably strong bars that close at opposite ends of their ranges. At a low, a wide bear bar closing near its bottom is followed immediately by a wide bull bar closing near its top, retracing most or all of the first bar's ground; the bearish version mirrors this at highs. Together the two bars paint a V at the extreme: full commitment one way, then full commitment the other.

The formation is one of the one- and two-bar setups of classic bar-chart analysis, with Martin Pring's treatment among the better known. Pring lists what separates a meaningful print from routine chop: a preceding trend worth reversing, two bars noticeably wider than their neighbors, each approaching a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/), and closes near each bar's opposite extreme, ideally with expanding activity on the second. Al Brooks's price-action writing treats the same structure as a standard reversal unit at swing extremes.

The pattern's information is the trap. Anyone who sold the first bar's strong close is underwater within one bar, and their exits help fuel the reversal. Merged into a single candle on double the timeframe, the pair typically collapses into a [pin bar](https://www.luxalgo.com/library/concept/pin-bar/) or [hammer](https://www.luxalgo.com/library/concept/hammer/), a useful cross-check that the two readings agree.

In candlestick vocabulary the same two bars often answer to other names. Depending on how far the second close carries, a bullish two-bar reversal can match the piercing line (a close above the midpoint of the first candle's body) or a bullish engulfing (a close beyond that body entirely), and the [morning star](https://www.luxalgo.com/library/concept/morning-star/) is the same idea with a pause candle between the two committed ones. What the two-bar reversal adds to the broader catalogue of [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/) is symmetry: both bars must be genuinely strong, so the print reads as an outright failure of one side rather than a hesitation.

## How to Identify a Two-bar Reversal on a Chart

Steps describe the bullish version at a low; invert them for a high.

1. Establish location first: an extended down leg, a test of a prior low, or a stop-run through an obvious level; without something to reverse, the shape is two-way traffic.
2. Find a wide bear bar that closes in the bottom quarter of its range and is clearly larger than the bars around it.
3. The next bar should open near the first bar's close, trade comparably wide, and finish in its top quarter, recovering most or all of the first bar's decline.
4. Downgrade the signal if either bar is small, if the second closes mid-range, or if it is merely an [inside bar](https://www.luxalgo.com/library/concept/inside-bar/) never threatening the first bar's open.
5. Set the trigger and invalidation: enter on a break of the second bar's high, with the stop beyond the lower of the two lows.

## How traders use it

- As a reversal trigger at extremes: the pattern is traded at swing highs and lows, tested levels, or after a stop-run through a prior extreme; the common trigger is a break of the second bar's high (bullish case) with the stop beyond the pattern's opposite end.
- As a climax read after extended moves: a two-bar reversal at the end of a stretched, accelerating leg suggests the last sellers were absorbed at the low, while mid-range prints of the same shape carry far less information.
- As a strength gauge: the more of the first bar the second bar retraces, and the closer both closes sit to their opposite extremes, the cleaner the read; a second bar that closes mid-range downgrades the pattern.
- As a scanner cross-reference: many two-bar reversals also register as engulfing or [outside bar](https://www.luxalgo.com/library/concept/outside-bar/) signals, so scanners may flag one event under several names; quality still comes down to genuine range and committed opposite closes.
- As the rejection leg inside larger traps: the sequence powers failure patterns such as the [hikkake](https://www.luxalgo.com/library/concept/hikkake/), where the break of a small consolidation immediately reverses, turning trapped breakout traders into fuel.

## Two-bar Reversal vs Similar Patterns

- **Engulfing Bar** (https://www.luxalgo.com/library/concept/engulfing-bar/): An engulfing bar must wrap the prior bar's entire range and close beyond it. A two-bar reversal only demands two comparably strong bars with opposite committed closes, so each pattern catches prints the other misses.
- **Pin Bar** (https://www.luxalgo.com/library/concept/pin-bar/): A pin bar compresses the rejection into one candle: long tail, small body. The two-bar reversal spreads the same auction event across two full-bodied bars and collapses into a pin-bar shape when merged on a doubled timeframe.
- **Morning Star** (https://www.luxalgo.com/library/concept/morning-star/): The morning star inserts a small pause candle, often a doji, between the committed down and up candles. It describes a gentler three-step turn, while the two-bar reversal is the abrupt, no-hesitation version.

## FAQ

### How is a two-bar reversal different from an engulfing bar?

An [engulfing bar](https://www.luxalgo.com/library/concept/engulfing-bar/) must exceed the prior bar's range on both sides and close beyond it: one bar swallowing another. A two-bar reversal only requires two comparably strong bars closing in opposite directions; the second need not engulf the first. Many two-bar reversals also qualify as engulfing bars, but the categories are not identical.

### Do two-bar reversals need to appear at a specific location?

Nothing forbids one mid-range, but the pattern's logic, trapped one-bar entrants forced to exit, is most meaningful at swing extremes, tested support or resistance, or after an extended leg. In the middle of a rotation the same shape is routine two-way traffic, so most traders filter the pattern by location before acting on it.

### What does a two-bar reversal look like on a higher timeframe?

Merged into one candle at double the timeframe, a bullish example becomes a hammer or pin-bar shape: long lower tail, close near the top. The collapse doubles as a consistency check; a merged candle without a rejection tail says one bar was weaker than it looked.

### Does volume matter for a two-bar reversal?

Classic treatments prefer expanding activity on the second bar, since a reversal absorbing real supply should print turnover. It strengthens the read rather than defining it, and in thin or 24-hour markets many traders rely on range and close location alone.

### How do traders enter and place stops on a two-bar reversal?

The standard plan buys a break of the second bar's high with a stop beyond the pattern's low, accepting the full V as risk. Patient variants wait for a pullback toward the midpoint, knowing the strongest examples may leave without them.

### Can a two-bar reversal act as a continuation signal?

Yes, in the sense that it reverses the smaller move: at the bottom of a pullback inside an uptrend, it ends the counter-trend leg and resumes the larger trend. Many consider that alignment its best use.

## Implementations in the Library

- Candle 2 Closure (LuxAlgo): https://www.luxalgo.com/library/indicator/candle-2-closure/
- CBC Flip with Targets and Filters (LuxAlgo): https://www.luxalgo.com/library/indicator/cbc-flip-with-targets-and-filters/

## Related concepts

- Three-bar Reversal: https://www.luxalgo.com/library/concept/three-bar-reversal/
- Pin Bar: https://www.luxalgo.com/library/concept/pin-bar/
- Inside Bar: https://www.luxalgo.com/library/concept/inside-bar/
- Engulfing Bar: https://www.luxalgo.com/library/concept/engulfing-bar/
- Exhaustion Bar: https://www.luxalgo.com/library/concept/exhaustion-bar/
- Hikkake: https://www.luxalgo.com/library/concept/hikkake/
- Classic Bar Setups: https://www.luxalgo.com/library/concept/classic-bar-setups/
- Wide-range Bar: https://www.luxalgo.com/library/concept/wide-range-bar/
- The Strat: https://www.luxalgo.com/library/concept/the-strat/
- Outside Bar: https://www.luxalgo.com/library/concept/outside-bar/

---

Source: https://www.luxalgo.com/library/concept/two-bar-reversal/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/