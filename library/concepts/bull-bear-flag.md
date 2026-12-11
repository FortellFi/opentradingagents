# Bull/bear Flag

A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Bull or Bear Flag?

A flag is a brief continuation pattern: a sharp, near-vertical impulse leg (the pole), then a shallow countertrend drift inside a narrow parallel channel (the flag), then a break back in the pole's direction. A bull flag has an up pole with a downward or sideways flag; a bear flag mirrors it. The drift is the mechanism: profit-taking gets absorbed without price giving back much ground, which implies the other side never regained initiative.

The classic volume signature is expansion on the pole, contraction through the flag, and expansion again on the break, and the measure rule projects the pole's height from the breakout point for a first objective. The premise is trend continuation, so flags drawn against a higher-timeframe trend, or after a move has already run far, fail routinely; the shape alone is not the edge.

Flags are among the oldest named patterns in American charting. Richard Schabacker described flags and pennants in the early 1930s, and Edwards and Magee carried them into Technical Analysis of Stock Trends with the observation that a flag tends to fly at half-mast, appearing partway through a move and resolving quickly on contracting volume. William O'Neil later popularized the high, tight flag, a variant following an exceptionally steep advance, and Thomas Bulkowski's pattern research catalogues flags and pennants as their own short-consolidation family.

The bar-level texture backs the story. Poles print consecutive [wide-range bars](https://www.luxalgo.com/library/concept/wide-range-bar/) closing near their extremes; healthy flags print small, overlapping bars, often [inside bars](https://www.luxalgo.com/library/concept/inside-bar/) and [doji](https://www.luxalgo.com/library/concept/doji/)-like candles, evidence that countertrend pressure is passive profit-taking rather than aggressive positioning. The pattern matters because it gives trend traders what a vertical move otherwise denies them: a nearby, defined risk point, with the stop beyond the flag rather than beyond the whole trend.

## How to identify a bull or bear flag on a chart

The pole qualifies the pattern; the flag merely needs to avoid disqualifying it.

1. Find the pole first: a near-vertical sequence of strong closes that stands out from the surrounding action; without an impulsive pole there is no flag.
2. Look for the pause: a handful of overlapping bars contained by two roughly parallel lines, tilting against the pole or sideways.
3. Check the depth: the drift should hold well under half of the pole, ideally staying in the pole's upper third for bull flags (lower third for bear flags).
4. Check the tilt: a steep drift continuing in the pole's direction is not a flag; after an up pole that shape reads closer to a [rising wedge](https://www.luxalgo.com/library/concept/rising-falling-wedge/).
5. Watch volume if available: contraction through the flag and expansion at the break is the classical signature.
6. Define the trigger: a decisive close through the flag boundary in the pole's direction, sometimes reinforced by a [bullish or bearish engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/) bar, with the far flag edge as the stop reference.

## How traders use it

- As a continuation entry: buy (or sell) the break of the flag channel in the pole's direction, stop beyond the flag's far edge, first target from the measured move.
- As a trend-strength read: shallow, low-volume flags holding the upper part of the pole suggest one-sided conditions, while deep, sloppy flags retracing half the pole or more read as ordinary pullbacks with weaker continuation logic.
- As a timing tool inside a mapped trend: many traders only take flags forming above support or a rising average, treating the flag as the entry mechanic rather than the reason for the trade.
- As a scan target: poles and contracting drifts are mechanical enough to screen for; the human work is rejecting candidates that fight the higher-timeframe context.
- As an add-on point: trend traders pyramid existing positions on flag breaks rather than initiating fresh risk late, because the flag supplies a defined stop that keeps the added size accountable.

## Flags vs neighboring pause patterns

- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): A pennant, the flag's sibling, is a small converging triangle after a pole; a full triangle is a larger standalone structure that needs no pole. Post-pole pauses trade off the pole's measurement, while larger triangles carry their own height-based objectives.
- **Inside Bar** (https://www.luxalgo.com/library/concept/inside-bar/): An inside bar is a one-bar pause; a flag is the multi-bar version of the same absorption logic. Both trade the same way, a break of the pause in the trend's direction, and a daily inside bar often contains an intraday flag.
- **Rising/falling Wedge** (https://www.luxalgo.com/library/concept/rising-falling-wedge/): A flag's boundaries are parallel; a wedge's boundaries converge while sloping the same way. The distinction matters after strong rallies: a downward-sloping flag is the continuation-friendly shape, while a steep rising wedge into highs is conventionally read toward exhaustion instead.

## FAQ

### How much can a flag retrace before it is no longer a flag?

There is no official cutoff. Common guidance keeps a flag shallow, retracing well under half of its pole, and brief, a handful of bars rather than a full swing. The deeper and longer the drift, the more it behaves like an ordinary pullback or a developing range, and the weaker the claim that sellers were merely being absorbed.

### What is the difference between a flag and a pennant?

Both follow a sharp pole and both are continuation pauses. A flag drifts inside roughly parallel boundaries, while a pennant compresses inside a small converging [triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/). The trading treatment is essentially identical: break in the pole's direction, measured target from the pole. The distinction is descriptive rather than tactical, and many scanners group the two together.

### How do you calculate a bull flag price target?

The classical measure rule adds the pole's height to the breakout point, and subtracts it for bear flags. Some use prior structure as interim objectives. Measured moves are planning devices rather than promises, so most pair them with a trailing method.

### How long can a flag last before it stops being a flag?

Classical guidance keeps flags brief, days to a few weeks on daily charts; prolonged or spreading consolidation is a different structure. On intraday charts the equivalent is a handful of bars.

### What is a high tight flag?

A rare variant popularized by William O'Neil: an advance of roughly one hundred percent in a couple of months, followed by a shallow pause commonly cited as correcting no more than ten to twenty-five percent. Definitions vary slightly across references, and its rarity makes statistics on it thin.

### Is a flag pattern bullish or bearish?

The pole decides. A bull flag continues an advance and the flag itself drifts down or sideways; a bear flag continues a decline and drifts up or sideways. The countertrend tilt of the pause is normal and is not, by itself, a reversal signal.

## Implementations in the Library

- Bull/bear Flag (LuxAlgo): https://www.luxalgo.com/library/indicator/bull-bear-flag/

## Related concepts

- Rising/falling Wedge: https://www.luxalgo.com/library/concept/rising-falling-wedge/
- Pennant: https://www.luxalgo.com/library/concept/pennant/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Measured-move Up/down: https://www.luxalgo.com/library/concept/measured-move-up-down/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- High Tight Flag: https://www.luxalgo.com/library/concept/high-tight-flag/
- Broadening Formation: https://www.luxalgo.com/library/concept/broadening-formation/

---

Source: https://www.luxalgo.com/library/concept/bull-bear-flag/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/