# Rising/falling Three Methods

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are the Rising and Falling Three Methods?

The rising three methods is a five-candle continuation pattern from the Japanese candlestick catalog. A long white candle in an uptrend is followed by three small-bodied candles that drift lower while staying inside the first candle's high-low range, and the fifth candle is another long white body closing above the first candle's close. The falling three methods is the exact mirror in a downtrend: long dark candle, three small rising candles contained within its range, then a long dark candle closing at a new low. The name comes from the traditional Japanese description of markets needing rest within a campaign.

The mechanism is containment. The three middle candles represent a counter-trend attempt that never escapes the range set by the initial impulse: profit-taking and countertrend positioning show up, but they cannot even revisit the far end of the big candle. When the fifth candle resumes the trend and closes beyond the first candle's close, the pause reads as consolidation rather than reversal. It is candlestick language for the same behavior Western charting calls a flag, compressed into a fixed five-bar template.

Traders care because the pattern packages a with-trend entry, a nearby invalidation (the far extreme of the containment range), and an explicit confirmation bar into one structure. The caveats are the usual ones: the strict form, with exactly three contained candles, is uncommon, so most practical implementations allow two to five middle candles and minor range violations; and like every [continuation](https://www.luxalgo.com/library/concept/continuation/) pattern it fails often enough that trend context and position sizing matter more than the pattern itself.

## How to identify the three methods on a chart

The essence is a big trend candle whose range contains the entire pause.

1. Confirm the trend and the impulse: the first candle should be a long body in the trend direction, ideally one of the larger recent candles.
2. Check containment: the small middle candles (classically three, practically two to five) hold within the first candle's high-low range, drifting against the trend.
3. Prefer small bodies in the pause: [spinning tops](https://www.luxalgo.com/library/concept/spinning-top/) and modest bodies fit the resting logic; large opposing bodies argue for a real fight instead.
4. Require the resolution candle: a long body in the trend direction closing beyond the first candle's close (above it for rising, below for falling).
5. Set invalidation at the far end of the first candle's range; a close through it means containment failed and the pattern is void.

## How traders use it

- As a with-trend entry: traders enter on the fifth candle's close or on a break of its extreme, with the stop beyond the containment range, treating the pattern as a completed rest within an ongoing move.
- As a trend-health read: clean containment says countertrend pressure is weak; a pause that repeatedly pokes out of the range warns that the trend candle's authority is being challenged even if the pattern eventually completes.
- As a volume check, by convention: many practitioners want volume to contract during the three middle candles and expand on the resolution candle, mirroring the flag-trading convention, though the classical definition is price-only.
- As a scanner family with relaxed rules: strict five-bar instances are rare, so implementations typically parameterize the number of middle candles and the containment tolerance, and hit rates change materially with those settings.

## Three methods vs related patterns

- **Mat hold** (https://www.luxalgo.com/library/concept/mat-hold/): The mat hold opens its pause with a gap up and tolerates a slightly deeper dip; the three methods keeps the pause fully inside the first candle's range with no gap. The mat hold is traditionally graded a touch stronger.
- **Inside bar** (https://www.luxalgo.com/library/concept/inside-bar/): A stack of inside bars after an impulse is the bar-by-bar version of the same containment logic; the three methods adds the requirement of a confirmed resolution candle before the pattern is complete.
- **Bull/bear flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): The flag is the Western equivalent: impulse, shallow counter-drift, breakout. Flags have no fixed bar count and are drawn with trendlines, while the three methods is defined by candle ranges and counts.

## FAQ

### Do the middle candles have to be exactly three?

In the classical description yes, but most modern references and scanners accept two to five small counter-trend candles. The containment and the strong resolution candle carry the logic; the exact count is convention.

### Must the middle candles stay inside the first candle's body?

The standard requirement is containment within the first candle's high-low range, not its body. Some strict readings prefer body containment, which makes the pattern rarer and arguably cleaner.

### Is the falling three methods as reliable as the rising version?

Published pattern statistics differ by market and era, and neither version is dependable in isolation. Both are best treated as trend-continuation setups whose edge, where it exists, comes from the surrounding trend rather than the candle arrangement alone.

### What invalidates the pattern before completion?

A close outside the first candle's range in the counter-trend direction during the pause. At that point the market has rejected containment and the setup should be abandoned rather than stretched.

## Implementations in the Library

- Rising/falling Three Methods (LuxAlgo): https://www.luxalgo.com/library/indicator/rising-falling-three-methods/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/

---

Source: https://www.luxalgo.com/library/concept/rising-falling-three-methods/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/