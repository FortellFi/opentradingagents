# Fib Extension

A Support/Resistance & Levels concept (Fibonacci suite) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Fib Extension?

A fib extension projects Fibonacci-ratio levels beyond the end of a measured swing. Anchored to a swing low and a swing high, the tool treats that distance as 100% and marks levels past it, most commonly 1.272, 1.618, 2, and 2.618. Where a [fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/) asks how far a pullback might travel inside the swing, an extension asks where price might reach once it breaks beyond the swing's extreme.

The ratios come from the Fibonacci sequence, where the ratio between successive terms converges on the golden ratio of about 1.618; 1.272 is the golden ratio's square root and 2.618 its square. Terminology varies by platform: some reserve 'extension' for the two-point tool that reads ratios beyond 100% of one swing and call the three-point construction a trend-based extension or [fib projection](https://www.luxalgo.com/library/concept/fib-projection/), so it is worth checking how many anchors your tool expects. Extensions earn their keep where history offers nothing overhead: in price discovery past an old high there are no prior levels to lean on, and ratio projections are one of the few ways to place targets at all. They are reference points, not stopping guarantees.

## How to draw a Fib Extension

Most platforms draw the two-point version from the same anchors as a retracement; the difference is which levels you read.

1. Anchor the tool to a clear swing: low to high for upside targets, high to low for downside ones. Choose meaningful [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/), not minor wiggles, because every level scales off this distance.
2. Read the levels beyond 100% of the swing. Common choices are 1.272, 1.618, 2, and 2.618; some tools add 1.414 or deeper ratios such as 3.618 and 4.236.
3. Wait for the swing extreme to actually break. Extension levels are dormant until the 100% point gives way; before that, retracement levels inside the swing are the relevant map.
4. Judge each level by the reaction it gets: stalls, long wicks, or fading momentum into the level carry more information than the touch itself.

## How it's calculated

Levels beyond the end of a completed swing, at Fibonacci multiples of that swing's height, used as continuation targets.

```
1. Anchor the swing to extend: price A at the swing start and B at the swing end (low to high for an upswing, high to low for a downswing).
2. Compute the swing height: Range = B - A, keeping its sign so the same formulas work in both directions.
3. Plot extension levels beyond the swing end: E_e = A + e × Range for each ratio e in {1.272, 1.618, 2.0, 2.618}.
4. Equivalently E_e = B + (e - 1) × Range, so the 1.618 level sits 0.618 of the swing height past B.
5. Treat the levels as potential targets once price trades beyond B, past 100% of the original swing.

  A: swing start price (the 0% anchor)
  B: swing end price (the 100% anchor)
  Range: B - A, the swing height, signed
  e: extension ratio above 1 (common set 1.272, 1.618, 2.0, 2.618; also 1.414, 3.618, 4.236)
  E_e: extension level for ratio e
```

The ratios derive from the golden ratio 1.618: 1.272 = sqrt(1.618) and 2.618 = 1.618 × 1.618.

A second convention measures extensions past the swing origin as retracements deeper than 100%, for example B - 1.272 × (B - A).

Three point tools labeled trend based Fib extension on some platforms are the projection covered under Fib Projection.

## How traders use it

- As breakout targets: once price clears the anchored swing's extreme, 1.272 and 1.618 are common first and second objectives for taking profit in stages.
- In price discovery: at [all-time highs](https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/) there is no overhead structure left, so extensions of the last major swing supply candidate resistance where nothing else exists.
- For confluence: an extension that lands on a prior level, a round number, or another tool's projection forms a [fib cluster](https://www.luxalgo.com/library/concept/fib-clusters/), and clustered levels are generally treated as stronger than isolated ones.
- As exhaustion flags: deep extensions such as 2.618 and beyond are commonly read as stretched territory, where trend chasers turn cautious and reversal watchers start paying attention.

## Fib Extension vs other Fibonacci tools

- **Fib Retracement** (https://www.luxalgo.com/library/concept/fib-retracement/): A retracement reads levels inside the anchored swing, 23.6% to 78.6%, to locate pullback support or resistance. An extension reads levels beyond 100% to locate targets once the swing extreme breaks.
- **Fib Projection** (https://www.luxalgo.com/library/concept/fib-projection/): A projection is the three-point tool: it measures swing A to B and transfers ratios of that distance from a separate anchor C. The two-point extension scales one swing past its own extreme. Platforms blur the names, so check the anchor count.
- **Fib Clusters** (https://www.luxalgo.com/library/concept/fib-clusters/): A cluster is the confluence zone that forms when several Fibonacci measurements land near the same price. An extension is a single tool's output and one possible input into such a zone.

## FAQ

### What are the most common Fibonacci extension levels?

The most widely used are 1.272, 1.618, 2, 2.618, and 4.236. 1.618 is the golden ratio; 1.272 is its square root, 2.618 its square, and 4.236 its cube. Many platforms also include convenience levels such as 1.414 or 1.5 that are not Fibonacci-derived. There is no official list, and defaults vary by tool; applying one consistent set matters more than which set you pick.

### Do Fibonacci extensions work as price targets?

They are widely watched reference levels, not forecasts. Price sometimes stalls near popular extensions, partly because many participants place targets there, but nothing obliges it to. The practical use is pre-planning: an extension gives you a decision point for scaling out or tightening a stop before the move happens, and the reaction at the level decides what you actually do.

### What is the difference between two-point and three-point Fibonacci extensions?

The two-point version scales a single swing beyond its own extreme, so the 1.618 level sits 61.8% of the swing's height past its end. The three-point version measures one swing and projects it from a separate pullback point. Many platforms label the three-point tool a trend-based fib extension, which behaves like a projection, so the same name can describe two different constructions.

## Implementations in the Library

- Fibonacci Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/fibonacci-toolkit/
- Fibonacci Grid (LuxAlgo): https://www.luxalgo.com/library/indicator/fibonacci-grid/
- 9:30 AM 15m Fib Breakout (LuxAlgo): https://www.luxalgo.com/library/indicator/9-30-am-15m-fib-breakout/

## Related concepts

- Fib Retracement: https://www.luxalgo.com/library/concept/fib-retracement/
- Fib Geometry Tools: https://www.luxalgo.com/library/concept/fib-geometry-tools/
- Fib Projection: https://www.luxalgo.com/library/concept/fib-projection/
- Fib Time Tools: https://www.luxalgo.com/library/concept/fib-time-tools/
- Fib Clusters: https://www.luxalgo.com/library/concept/fib-clusters/
- Golden Pocket: https://www.luxalgo.com/library/concept/golden-pocket/

---

Source: https://www.luxalgo.com/library/concept/fib-extension/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/