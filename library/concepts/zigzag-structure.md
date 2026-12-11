# Zigzag Structure

Also known as: wave proxy parameterization, Gann swing charts.
A Market Structure concept (Swing grammar) in the LuxAlgo Library, with 9 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Zigzag Structure?

A zigzag reduces price action to a sequence of alternating up and down legs. The rule is a reversal threshold: while an up leg is running, the algorithm tracks the highest high, and only when price retreats from that extreme by more than the threshold (a percentage, a fixed amount, or an [ATR](https://www.luxalgo.com/library/concept/atr/) multiple) does it confirm the high as a pivot and begin a down leg. Every move smaller than the threshold is discarded as noise.

The connected pivots are [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/), so a zigzag is best understood as a swing detector plus a magnitude filter, a close relative of Gann's swing charts, which applied the same idea with bar-count rules. It is rarely a signal by itself. Its job is data reduction: once price is simplified into legs, downstream logic can label higher highs and lower lows through a [swing structure grammar](https://www.luxalgo.com/library/concept/swing-structure-grammar/), count waves, measure retracement ratios, or match patterns on the reduced series. The threshold sets the scale: small values expose minor swings, large values keep only major ones.

It matters because nearly every structural tool needs an answer to "what counts as a swing," and the zigzag is the most common answer. Its defining limitation is that the newest leg is provisional by construction: a pivot only confirms after price has already reversed by the full threshold, so the final segment can extend, move, or vanish as new bars arrive. Confirmed pivots are stable; anything built on the live leg inherits that lag.

## How to calculate a zigzag

The zigzag is fully mechanical, so the clearest way to understand it is to walk the algorithm.

1. Choose a reversal rule: a percentage of price, a fixed point amount, an ATR multiple, or a bar-count pivot (a high with N lower highs on each side). Percentage and ATR rules adapt across price levels and volatility regimes; fixed points do not.
2. Track the running extreme of the current leg. In an up leg, record the highest high since the last confirmed low; in a down leg, record the lowest low since the last confirmed high.
3. Confirm a pivot when price reverses from that extreme by more than the threshold, then start the opposite leg from the confirmed pivot. Enforce alternation: one high, then one low, never two pivots of the same kind in a row.
4. Read the output as legs: compare pivot levels to label structure, measure each leg's length and duration, and treat the final, unconfirmed leg as provisional until the next reversal locks it in.

## How it's calculated

A polyline connecting alternating swing highs and lows, keeping only reversals larger than a chosen threshold.

```
1. Choose a reversal threshold T: a percent of price (T = (d/100) × E), a fixed amount (T = x), or a volatility multiple (T = k × ATR_t).
2. From the last confirmed pivot low, track the up leg's running extreme bar by bar: E = max(E, H_t).
3. Confirm E as a pivot high once the countermove reaches the threshold: E - L_t >= T.
4. Flip to a down leg: track E = min(E, L_t) and confirm a pivot low when H_t - E >= T.
5. Repeat so confirmed pivots alternate high, low, high, low; connect successive pivots with straight segments.
6. Treat the newest segment as provisional: its endpoint repaints to each new extreme until the next reversal confirms it.

  t: bar index
  H_t: high of bar t
  L_t: low of bar t
  E: running extreme of the active leg (highest high in an up leg, lowest low in a down leg)
  T: reversal threshold in price units
  d: minimum reversal in percent (commonly 5 on daily charts)
  x: fixed reversal amount in points or ticks
  k: ATR multiple in the volatility variant (commonly 2 to 3)
  ATR_t: Average True Range at bar t (commonly 14-period)
```

Platform parameter sets differ (TradingView uses deviation percent plus pivot depth, MetaTrader uses Depth, Deviation, Backstep) but all implement this extreme-plus-threshold recipe.

Gann swing charts replace the size filter with a bar count: the swing turns up after a set count of consecutive higher highs and down after the same count of consecutive lower lows (commonly 2 or 3).

Confirmed pivots never move, but the newest leg repaints until its reversal confirms, so zigzag describes past structure rather than signaling in real time.

## How traders use it

- As the swing engine underneath structure logic: [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) and change-of-character labels are typically computed by comparing zigzag pivots rather than raw bars, so the zigzag's threshold quietly decides what "structure" means on the chart.
- As a wave proxy: Elliott-style counts and harmonic measurements need discrete legs to work with, so zigzag pivots are the usual anchors for [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/) and extension ratios between swings.
- As pre-processing for pattern recognition: detecting [double tops](https://www.luxalgo.com/library/concept/double-top-bottom/), head and shoulders, or triangles is far more tractable on a polyline of a few pivots than on raw candles, which is how many algorithmic pattern scanners are built.
- As a multi-scale lens: running several thresholds at once separates minor structure from major structure, the same idea formalized by [swing magnitude filters](https://www.luxalgo.com/library/concept/swing-magnitude-filters/) and nested swing analysis across timeframes.

## Zigzag Structure vs related concepts

- **Swing High/low** (https://www.luxalgo.com/library/concept/swing-high-low/): A swing high or low is the individual pivot event. The zigzag is the pipeline built on top: it detects pivots, filters them by magnitude, enforces alternation, and connects them into legs. Any pivot definition can feed a zigzag.
- **Williams Fractal** (https://www.luxalgo.com/library/concept/williams-fractal/): A fractal confirms a pivot from a fixed five-bar shape regardless of the move's size, so fractals can cluster and print consecutive same-side pivots. A zigzag filters by move size and forces strict high-low alternation.
- **Renko** (https://www.luxalgo.com/library/concept/renko/): Both suppress moves below a threshold, but Renko rebuilds price into fixed-size bricks and abandons the time axis, while a zigzag preserves the true extreme prices and timestamps of each swing on the original chart.
- **Corrective Wave** (https://www.luxalgo.com/library/concept/corrective-wave/): In Elliott vocabulary a "zigzag" is a specific 5-3-5 corrective pattern. Zigzag structure in the indicator sense is the generic swing-simplification tool wave analysts draw their counts on; the shared name describes the shape, not the same concept.

## FAQ

### Does the zigzag indicator repaint?

Yes, by design. The latest pivot is only confirmed once price reverses by the full threshold, so the last leg extends or relocates as new bars arrive. Confirmed pivots earlier in the series do not change. Any strategy or alert consuming zigzag output should use confirmed pivots only, a standard concern of repaint-safe engineering.

### What is the best zigzag percentage setting?

There is no universally correct value. Many charting platforms default to around 5% deviation, but a fixed percentage behaves very differently on a calm large-cap than on a volatile crypto pair. ATR-based thresholds adapt to current volatility, and the practical approach is to match the threshold to the swing scale you actually trade, then keep it consistent.

### Can you backtest signals taken from a zigzag?

Only with care. Using pivots where the indicator draws them, rather than at the later bar where they were confirmed, injects lookahead bias and produces unrealistically good results, because the zigzag retroactively places pivots at exact extremes. Shift every pivot forward to its confirmation bar before testing anything built on it.

### Why do two zigzag settings show different market structure?

Because structure is scale-dependent. A 2% threshold registers minor swings inside what a 10% threshold treats as a single leg, so one setting can print lower highs while the other still shows an unbroken uptrend. Neither is wrong; they describe different scales, which is why analysts often read a small and a large setting together.

### Is the zigzag a trading signal by itself?

Generally no. It describes what already happened, and its final leg is unconfirmed, so entering on a fresh zigzag turn means acting on a provisional pivot. Its value is as an input: a consistent, parameterized definition of swings that structure labels, wave counts, pattern scans, and level placement can all be computed from.

## Implementations in the Library

- Delta ZigZag (LuxAlgo): https://www.luxalgo.com/library/indicator/delta-zigzag/
- Price Simplification (LuxAlgo): https://www.luxalgo.com/library/indicator/price-simplification/
- Elliott Wave (LuxAlgo): https://www.luxalgo.com/library/indicator/elliott-wave/
- Wave Consolidation (LuxAlgo): https://www.luxalgo.com/library/indicator/wave-consolidation/
- Donchian Zig-Zag (LuxAlgo): https://www.luxalgo.com/library/indicator/donchian-zig-zag/
- Zig Zag Channels (LuxAlgo): https://www.luxalgo.com/library/indicator/zig-zag-channels/
- Structural Leg Profiler (LuxAlgo): https://www.luxalgo.com/library/indicator/structural-leg-profiler/
- Wolfe Wave Detector (LuxAlgo): https://www.luxalgo.com/library/indicator/wolfe-wave-detector/
- ZigZag (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/zigzag/

## Related concepts

- Swing High/low: https://www.luxalgo.com/library/concept/swing-high-low/
- Swing Structure Grammar: https://www.luxalgo.com/library/concept/swing-structure-grammar/
- Williams Fractal: https://www.luxalgo.com/library/concept/williams-fractal/
- Multi-timeframe Structure Alignment: https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/
- Pivot Strength: https://www.luxalgo.com/library/concept/pivot-strength/
- Swing Magnitude Filters: https://www.luxalgo.com/library/concept/swing-magnitude-filters/
- Fractal Nesting: https://www.luxalgo.com/library/concept/fractal-nesting/

---

Source: https://www.luxalgo.com/library/concept/zigzag-structure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/