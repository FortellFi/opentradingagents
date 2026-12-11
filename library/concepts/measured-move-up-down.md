# Measured-move Up/down

A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Measured-Move Up/Down?

The measured-move up and its bearish mirror, the measured-move down, are three-part chart patterns: an initial trending leg, a corrective phase, and a second leg expected to roughly equal the first in length. In the bullish version price advances, retraces part of the gain in an orderly correction, then advances again by about the size of the first leg; the bearish version inverts every element. The pattern is formalized in Thomas Bulkowski's chart-pattern catalog, where it is defined, measured, and given failure statistics, though the underlying idea of symmetric legs is much older charting lore.

The premise is proportionality. Trends frequently unfold in two impulses of comparable magnitude separated by a rest, so once the first leg and the correction are in place, the first leg's length projected from the correction's end supplies a price objective. The same symmetry logic drives the broader [measured move](https://www.luxalgo.com/library/concept/measured-move/) projection technique and the [ABCD](https://www.luxalgo.com/library/concept/abcd/) harmonic structure.

Bulkowski's samples give the honest calibration: the second leg approximates the first often enough to make the projection useful as a guide, but full-target completion is far from certain, and his own guidance treats fractions of the projection as more dependable than the full extension. The pattern is therefore best understood as an expectation-setting framework, most valuable for knowing where a trend has done what it typically does and may be finished.

## How to identify a measured move on a chart

The pattern is only fully confirmed in hindsight; in real time you identify the first two parts and project the third.

1. Find a clean first leg: a persistent, roughly straight trend segment with well-defined start and end swing points.
2. Wait for the corrective phase: a countertrend retracement, commonly in the vicinity of a third to two-thirds of the first leg, that is orderly rather than a full collapse.
3. Mark the correction's end: the swing low (bullish) or swing high (bearish) where price turns back in the trend direction.
4. Project the first leg's length from that turning point to obtain the objective, optionally cross-checking with a [fib extension](https://www.luxalgo.com/library/concept/fib-extension/) near 100 percent.
5. Treat a correction that retraces most of the first leg as disqualifying; symmetry projections from a failed trend mean little.
6. Track the second leg against the projection, remembering that partial completion is the more common outcome.

## How traders use it

- Target setting: traders long from the correction's end use the projected leg equality as a profit objective, often scaling out ahead of the full target given the completion statistics.
- Entry framing: the corrective phase itself is the entry zone, with the turn back in the trend direction as the trigger and the correction's extreme as the stop, so the pattern doubles as a [pullback](https://www.luxalgo.com/library/concept/pullback/) playbook with a built-in objective.
- Exhaustion warning: when a trend has completed a full measured move, continuation is statistically less generous, so trend followers tighten stops or stop adding near the projection.
- Limitations: leg symmetry is a tendency, not a mechanism, and volatile markets routinely overshoot or undershoot; the projection should adjust position management, not override it.

## Measured moves vs. related projections

- **Measured Move** (https://www.luxalgo.com/library/concept/measured-move/): The market-structure measured move is the general leg-projection technique applied anywhere; this page covers the specific catalogued chart pattern with defined legs, correction, and published statistics.
- **ABCD** (https://www.luxalgo.com/library/concept/abcd/): The ABCD is the harmonic-trading formalization of the same shape, adding Fibonacci ratio requirements between the legs; the measured move only asks for approximate equality.
- **Measure Rule** (https://www.luxalgo.com/library/concept/measure-rule/): The measure rule projects a pattern's height from its breakout point; the measured move projects a prior trend leg from a correction's end, a projection of motion rather than of a pattern's size.

## FAQ

### How accurate is the leg-equality projection?

It is a useful approximation, not a precise forecast. In Bulkowski's samples many patterns fall short of the full projection, which is why partial targets are commonly used.

### How deep should the corrective phase be?

Orderly corrections in the broad one-third to two-thirds region are typical. A retracement that swallows most of the first leg suggests the trend itself is in doubt.

### Is this the same as an ABCD pattern?

They share the geometry. The ABCD adds specific Fibonacci relationships between legs and correction, while the measured move works with rough equality and chart context.

### Can measured moves nest across timeframes?

Yes. A daily measured move's legs often decompose into smaller measured moves intraday, and traders use the higher-timeframe projection as context for the lower-timeframe pattern.

## Implementations in the Library

- Measured-move Up/down (LuxAlgo): https://www.luxalgo.com/library/indicator/measured-move-up-down/

## Related concepts

- Rising/falling Wedge: https://www.luxalgo.com/library/concept/rising-falling-wedge/
- Bull/bear Flag: https://www.luxalgo.com/library/concept/bull-bear-flag/
- Pennant: https://www.luxalgo.com/library/concept/pennant/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- High Tight Flag: https://www.luxalgo.com/library/concept/high-tight-flag/
- Broadening Formation: https://www.luxalgo.com/library/concept/broadening-formation/

---

Source: https://www.luxalgo.com/library/concept/measured-move-up-down/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/