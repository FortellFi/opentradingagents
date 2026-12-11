# Pennant

A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Pennant?

A pennant is a brief continuation pattern: a sharp, near-vertical move (the pole) followed by a small consolidation whose boundaries converge, forming a compact triangle that slopes gently against the move or sits flat. A breakout in the pole's direction completes the pattern. Pennants belong to the classical charting canon alongside flags, with the pair described in Edwards and Magee's Technical Analysis of Stock Trends as among the more dependable short-term continuation formations when strictly defined.

The pattern records digestion after urgency. The pole is initiative, one-sided activity; the pennant is the brief argument that follows, with each rotation smaller than the last as countertrend interest fails to gain ground. Converging boundaries distinguish it from the flag, whose boundaries stay parallel, and the small scale distinguishes it from a full [symmetrical triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/), which is a larger structure needing multiple touches per side and no mandatory pole.

Convention cares about proportion and time. A pennant should be small relative to its pole, typically consuming days to about three weeks on daily charts, and should give back only a modest fraction of the pole. Volume conventionally surges on the pole, contracts through the pennant, and expands again on the break; a pennant forming on heavy volume is conventionally suspect, since digestion should be quiet.

## How to identify a pennant on a chart

No pole, no pennant; the converging pause only means something as a rest inside an urgent move.

1. Find the pole: a steep, fast move that stands out from the surrounding price action.
2. Find the consolidation: a small coil with converging upper and lower boundaries, flat or tilted slightly against the pole.
3. Check proportion: the pennant should be brief, typically under about three weeks on dailies, and shallow relative to the pole.
4. Check volume: heavy on the pole, contracting through the pennant, expanding on the breakout.
5. The trigger is a decisive close through the pennant boundary in the pole's direction.
6. Treat a break against the pole, or a consolidation that grows to rival the pole in size, as the pattern failing.

## How traders use it

- Continuation entry: enter on the [breakout](https://www.luxalgo.com/library/concept/breakout/) through the pennant boundary in the pole's direction, with invalidation on acceptance back inside the coil or beyond its far side.
- Targeting by the flagpole method: project the pole's length from the breakout point, the flag-and-pennant version of the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/), with partial targets respected since full completion is a tendency, not a promise.
- Momentum-trading tactics: because pennants mark trend resumption in fast movers, they suit traders adding to winners; the pennant low (in an upmove) provides a natural stop for added size.
- Failure awareness: pennants against the higher-timeframe trend, pennants forming on expanding volume, and pennants that drift too long all fail at elevated rates, and a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) through the coil boundary is the classic trap to plan for.

## Pennant vs. adjacent patterns

- **Bull/bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): Flags and pennants are the same event with different geometry: a flag's consolidation runs between parallel boundaries, a pennant's boundaries converge. Trading treatment is essentially identical.
- **Ascending/descending/symmetrical Triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): A symmetrical triangle is a larger, slower structure requiring multiple touches per side and carrying no pole requirement; a pennant is a small coil defined by the sharp move preceding it.
- **High Tight Flag** (https://www.luxalgo.com/library/concept/high-tight-flag/): The high tight flag is a specific weekly-chart stock pattern demanding a near-doubling before the pause; an ordinary pennant follows an impulse of any size on any timeframe.

## FAQ

### How long can a pennant last before it stops being one?

Classical guidance caps pennants at roughly three weeks on daily charts. Longer consolidations are better classified and traded as triangles or rectangles.

### Are pennants bullish or bearish?

They inherit the pole's direction: bullish after a sharp advance, bearish after a sharp decline. The pattern itself is directionless without the pole.

### What is the price target from a pennant?

The conventional objective projects the flagpole's length from the breakout point. It is a guideline with a meaningful shortfall rate, so many traders scale out before it.

### What does heavy volume inside a pennant mean?

It is conventionally a warning. Digestion should be quiet; sustained heavy volume inside the coil suggests genuine two-sided battle rather than a rest, and such patterns fail more often.

## Implementations in the Library

- Pennant (LuxAlgo): https://www.luxalgo.com/library/indicator/pennant/

## Related concepts

- Rising/falling Wedge: https://www.luxalgo.com/library/concept/rising-falling-wedge/
- Bull/bear Flag: https://www.luxalgo.com/library/concept/bull-bear-flag/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Measured-move Up/down: https://www.luxalgo.com/library/concept/measured-move-up-down/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- High Tight Flag: https://www.luxalgo.com/library/concept/high-tight-flag/
- Broadening Formation: https://www.luxalgo.com/library/concept/broadening-formation/

---

Source: https://www.luxalgo.com/library/concept/pennant/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/