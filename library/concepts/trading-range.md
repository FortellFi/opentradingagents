# Trading Range

Also known as: range high/low, equilibrium, midpoint reversion.
A Market Structure concept (Range anatomy) in the LuxAlgo Library, with 9 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Trading Range?

A trading range is a sideways stretch of price contained between a defined high and a defined low: repeated tests of a ceiling that sells and a floor that buys, with neither side able to force a lasting escape. In auction terms the market is in balance, rotating around a price both buyers and sellers currently accept. The range high, the range low, and the midpoint (often called equilibrium) become well-defined [support and resistance](https://www.luxalgo.com/library/concept/s-r-zone/) references for as long as the balance lasts.

Behavior inside the box has a recognizable texture. The edges reject while the middle churns, participation often fades during rotations and expands at the boundaries, and attempted escapes frequently fail, which is why the [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) is treated as a native feature of ranges rather than an anomaly. Wyckoff read ranges as the footprint of campaigns, accumulation or distribution, while Smart Money Concepts traders split the same box into [premium and discount](https://www.luxalgo.com/library/concept/premium-and-discount/) halves around equilibrium.

Ranges matter because markets spend much of their time in balance, and the range playbook inverts the trend playbook: fading the edges can keep working until the one [breakout](https://www.luxalgo.com/library/concept/breakout/) that ends the range, while trend entries taken inside the box tend to whipsaw. Classifying the regime correctly is often worth more than any individual signal, and a completed range's extremes remain reference levels long after price leaves. None of this is guaranteed; ranges end without notice.

## How to identify a trading range

A range is defined by rejection at both extremes, so identification comes down to finding those extremes and confirming the sideways character between them.

1. Locate at least two swing highs stopping in one horizontal zone and two swing lows stopping in another. Touches rarely land to the tick, so treat both boundaries as zones rather than exact lines.
2. Mark the range high, the range low, and the midpoint at 50% of the height. A usable range should be wide enough on your timeframe to trade after spreads and costs.
3. Confirm the sideways character: heavily overlapping candles, alternating failures at both edges, flattening moving averages, and low trend-strength readings all point the same way.
4. Track how price leaves the extremes. A quick rejection back inside keeps the range alive; closes beyond an edge, followed by a [retest](https://www.luxalgo.com/library/concept/retest/) that holds outside, mark acceptance and a likely transition to trend.

## How it's calculated

A horizontal zone bounded by a confirmed high and low that price rotates inside until a breakout ends it.

```
1. Scan a detection window of the last n bars.
2. Set the range high RH = max(H) and the range low RL = min(L) over the window.
3. Confirm the range with a compression filter, e.g. RH - RL <= k × ATR, or at least p of the n bars closing between RH and RL.
4. Set the equilibrium at Mid = (RH + RL) / 2.
5. Extend RH, RL, and Mid to the right while new bars keep closing inside the range.
6. End the range when a bar closes above RH (upside breakout) or below RL (downside breakout).

  n: detection window length in bars (commonly around 20)
  H: bar highs inside the window
  L: bar lows inside the window
  RH: range high
  RL: range low
  Mid: range midpoint, also called equilibrium
  ATR: average true range over the same n bars, used as a volatility yardstick
  k: maximum range width as a multiple of ATR (implementation choice)
  p: minimum number of window bars required to close inside the range (implementation choice)
```

Detection details vary; pivot-based tools set RH and RL from swing highs and lows instead of a window extreme, and some use volatility compression alone.

Midpoint reversion describes trades that fade RH or RL back toward Mid while the range holds.

There is no single published parameterization, so n, k, and p are implementation choices.

## How traders use it

- Edge fading: selling tests of the range high and buying tests of the range low, targeting the midpoint or the opposite edge, with invalidation on acceptance beyond the boundary. This mean-reversion approach can win repeatedly inside the box but loses on the eventual break, so stop discipline carries the strategy.
- Breakout trading: waiting for the range to resolve, then trading the escape or its pullback, often projecting the range height beyond the broken edge as an initial objective under the classical [measure rule](https://www.luxalgo.com/library/concept/measure-rule/).
- Liquidity framing: stops accumulate beyond range extremes and equal highs or lows, so a [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) through the boundary that fails to hold outside is read by many traders as evidence the range will rotate back toward the other side.
- Regime filtering: [trend/range classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/) gate systems on and off, disabling trend entries while a range is detected and enabling reversion logic, on the reasoning that getting the regime call right matters more than tuning either strategy in isolation.

## Trading Range vs related concepts

- **Rectangle** (https://www.luxalgo.com/library/concept/rectangle/): The rectangle is the classical chart-pattern name for the same sideways box, usually catalogued as a continuation pattern with a measured objective. "Trading range" is the broader regime term and builds in no assumption about which way it resolves.
- **Value Area** (https://www.luxalgo.com/library/concept/value-area/): The value area is derived from volume (commonly the region holding about 70% of a profile's volume), while a trading range is drawn from price extremes. In a balanced market they often overlap, but they are constructed from different data.
- **Accumulation vs Distribution Ranges** (https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/): Wyckoff's sub-classification of what a range means: quiet absorption before markup, or quiet unloading before markdown. The trading range is the container; accumulation and distribution are competing hypotheses about what is happening inside it.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): The opening range is bounded by time, the first minutes of a session, so it exists every day whether or not price is balanced. A trading range is bounded by structure: repeated rejection at both extremes, however long that takes.

## FAQ

### How many touches make a valid trading range?

The common minimum is two touches per side, since a single touch is just a swing point. More touches make the boundaries better defined and more widely watched, but they also mean the range is aging, and every range eventually breaks. There is no magic count; consistent rejection at both extremes matters more than the number itself.

### Do trading ranges break out in the direction of the prior trend?

That is the classical continuation assumption behind the rectangle pattern, and it is a tendency, not a rule. The Wyckoff view is more honest about the ambiguity: a range can be accumulation or distribution, and its character often becomes clear only near the end. Treat the direction as unknown until price actually accepts outside an edge.

### What is equilibrium in a trading range?

The midpoint, 50% of the way between the range low and the range high. Smart Money Concepts vocabulary calls the upper half premium and the lower half discount, preferring longs below equilibrium and shorts above it. Mean-reversion traders use the same level as a first target when fading an edge, since rotations frequently stall there.

### How do you know when a trading range has ended?

Look for acceptance rather than a single excursion: closes beyond the boundary, a retest that holds outside, and expansion in volatility or volume. A wick through the edge that snaps straight back inside is a deviation, and it more often marks a failed attempt than a genuine escape. Even clear acceptance is evidence, not certainty.

### Why do trend indicators perform poorly inside a trading range?

Trend tools need sustained directional movement to overcome their lag. Inside a range, moving averages flatten and price crosses them repeatedly, so crossover systems end up buying near the ceiling and selling near the floor, the opposite of what the regime rewards. That whipsaw cost is why many systems add a range filter before taking trend signals.

## Implementations in the Library

- Range Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/range-detector/
- Wave Consolidation (LuxAlgo): https://www.luxalgo.com/library/indicator/wave-consolidation/
- Bart Pattern (LuxAlgo): https://www.luxalgo.com/library/indicator/bart-pattern/
- Range Sentiment Profile (LuxAlgo): https://www.luxalgo.com/library/indicator/range-sentiment-profile/
- Range Intelligence Suite (LuxAlgo): https://www.luxalgo.com/library/indicator/range-intelligence-suite/
- Range Average Retest Model (LuxAlgo): https://www.luxalgo.com/library/indicator/range-average-retest-model/
- Range Breakout Signals (Intrabar) (LuxAlgo): https://www.luxalgo.com/library/indicator/range-breakout-signals-intrabar/
- Fibonacci Ranges (Real-Time) (LuxAlgo): https://www.luxalgo.com/library/indicator/fibonacci-ranges-real-time/
- EQH/EQL FVG Breakouts (LuxAlgo): https://www.luxalgo.com/library/indicator/eqh-eql-fvg-breakouts/

## Related concepts

- False Breakout: https://www.luxalgo.com/library/concept/false-breakout/
- Breakout-pullback-continuation: https://www.luxalgo.com/library/concept/breakout-pullback-continuation/
- Accumulation vs Distribution Ranges: https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/
- Re-accumulation: https://www.luxalgo.com/library/concept/re-accumulation/
- Re-distribution: https://www.luxalgo.com/library/concept/re-distribution/
- Parabolic Phase: https://www.luxalgo.com/library/concept/parabolic-phase/
- Deviation Above/below Range: https://www.luxalgo.com/library/concept/deviation-above-below-range/

---

Source: https://www.luxalgo.com/library/concept/trading-range/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/