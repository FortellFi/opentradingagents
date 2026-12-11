# Displaced MA

A Trend concept (MA applications) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Displaced MA?

A displaced moving average is an ordinary moving average shifted horizontally by a fixed number of bars. The calculation is untouched; only the plot moves. Positive displacement pushes the line rightward, so today's price is compared against an average computed several bars ago; negative displacement centers the line over the data it summarizes. Joe DiNapoli popularized forward-displaced simple averages (his 3x3, 7x5 and 25x5 lines) as trend and pullback references, a form of [dynamic S/R](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/).

Displacement is one of charting's older tricks. Centered averages have always been standard in time-series work, where an average belongs over the middle of its window, and traders have slid plots forward for decades to steady their signals; DiNapoli's books from the 1990s gave the forward version its best-known trading form, and the [Ichimoku system](https://www.luxalgo.com/library/concept/ichimoku-system/), designed in mid-century Japan, builds both forward and backward displacement into its architecture natively.

Displacement changes timing, not information. Pushing the line forward delays crossovers, trading whipsaws for lateness, and plotting a series backward is the same trick in reverse: the Ichimoku lagging span displaces price itself 26 bars back. What displacement cannot do is reduce lag. The value under today's bar was computed from older data, and centered lines near the right edge cannot be known in real time.

The honest framing matters because a forward-displaced line invites an illusion: it extends under bars that had not printed when its values were computed, which can look like a forecast. It is not one. The line is a deliberately stale reference, useful exactly because it does not bend to the newest bars, holding still while price pulls back to it in a trend. Whether that staleness helps or hurts is strategy-specific, which keeps displacement a tool you test rather than a free improvement.

## How to read a displaced MA on a chart

Displacement is a plotting offset, so reading one is about knowing where the information actually comes from.

1. Plot the average with its displacement setting (a 7-period [SMA](https://www.luxalgo.com/library/concept/sma/) shifted 5 bars forward is DiNapoli's 7x5) and confirm which direction your platform shifts for positive values.
2. Compare it against the undisplaced version once: the shapes are identical, only slid along the time axis, which makes the timing change obvious.
3. In trends, read pullbacks into the forward-displaced line as the reference test, the same way any [dynamic S/R via MA](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) read works.
4. Treat closes through the line as early warnings that the leg is maturing rather than reversal proof, and require structure to agree.
5. For negative (backward) displacement, remember the right-edge rule: the centered line has no final value for the most recent half-window, so it is a research view, not a live signal.

## How it's calculated

A standard moving average whose plot is shifted forward or backward on the time axis by a fixed number of bars.

```
SMA_n(t) = (1 / n) × Σ C_(t-i), i = 0 to n - 1
DMA(t) = SMA_n(t - d)

  SMA_n: simple moving average of close over n bars (any moving average type can be displaced the same way)
  DMA: displaced moving average value plotted at bar t
  C: close price
  n: moving average length (commonly 20)
  d: displacement in bars, positive shifts the plot forward in time (commonly 3 to 10)
  t: current bar index
  i: summation index over the lookback
```

Displacement moves only where the line is drawn, not its values; with d > 0 the last d bars of the average extend beyond the latest price.

A negative d shifts the average onto earlier bars, which leaks future data into the past if used in backtests.

The 3-period SMA displaced 3 bars forward, popularized by Joe DiNapoli, is a well-known preset.

## How traders use it

- As DiNapoli-style dynamic support and resistance: in a trending market, pullbacks toward a forward-displaced average are watched as continuation entries, and a close through it is an early warning that the leg is maturing, not proof of reversal.
- To damp whipsaws in crossover logic: displacing the slower line forward makes price and [MA crossovers](https://www.luxalgo.com/library/concept/moving-average-crossovers/) fire later and less often; whether the lateness costs more than the skipped whipsaws save is an empirical question per market.
- For centered smoothing in research: back-displacing aligns the average with the prices it summarizes, useful for offline cycle and detrending work, with the caveat that the most recent half-window has no final value yet.
- As a channel: plotting a displaced average of highs and one of lows forms a displaced MA channel, an [envelope](https://www.luxalgo.com/library/concept/ma-envelope/)-style band whose edges price must overcome with conviction rather than merely touch.
- As a stable regime baseline: because the forward-displaced line ignores the newest bars, some traders use price's side of it as a slow [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/) that flips less often than one built on a live average.

## Displaced MA vs look-alikes

- **DEMA** (https://www.luxalgo.com/library/concept/dema/): The shared initials invite confusion, but DEMA is a different formula: a double-EMA combination designed to reduce lag inside the calculation. A displaced MA is any ordinary average with its plot slid sideways; the underlying values never change.
- **ZLEMA** (https://www.luxalgo.com/library/concept/zlema/): Zero-lag averages modify the input, adding a momentum correction term to offset lag in the math. Displacement leaves the math alone and just moves the drawing, so it cannot make an average track price sooner.
- **Anchored MA** (https://www.luxalgo.com/library/concept/anchored-ma/): An anchored MA changes the window itself, expanding from a fixed starting event. A displaced MA keeps its rolling window and merely repositions where the result is drawn on the time axis.

## FAQ

### Does displacing a moving average forward reduce its lag?

No. Forward displacement compares current price with an older average value, which filters some whipsaws precisely because it reacts later. Only formula changes (zero-lag corrections, shorter or front-weighted windows) alter responsiveness. Back-displacement can make the line sit on time over its data, but those centered values are unknowable at the right edge until future bars print.

### What are the DiNapoli displaced moving average settings?

Three simple moving averages displaced forward: a 3-period displaced 3 bars (the 3x3), a 7-period displaced 5 (7x5), and a 25-period displaced 5 (25x5). DiNapoli used the 3x3 to track the short-term thrust and the larger pairs for trend context. They are references within his broader method, not standalone signals.

### Is a displaced MA the same as an offset or shifted MA?

Yes. Platforms name the same setting differently: displacement, offset, shift, or horizontal offset all mean sliding the plot by a bar count. The only detail to verify is sign convention, since a few tools treat positive values as backward shifts. The calculation itself, and therefore the information content, is identical under every name.

### What is negative displacement used for?

Centering. Shifting an average back by half its window aligns each value with the middle of the data it summarizes, which is the statistically natural position and the standard in cycle analysis and smoothing research. The cost is real-time usability: the centered line's most recent half-window keeps changing until enough future bars print, so it cannot drive live signals.

### Does forward displacement improve trading results?

Sometimes, on some markets, for some rules: it reduces whipsaw trades at the price of later entries and exits, and which side of that exchange wins is an empirical matter. Published results are mixed, and a displaced average adds one more parameter to overfit. Test the displaced and undisplaced versions of the same rule side by side before believing either.

### How does Ichimoku use displacement?

Structurally. The cloud's two spans are plotted 26 bars forward, projecting equilibrium ahead of price, while the lagging span plots the close 26 bars back for an at-a-glance comparison with past price. It is the most prominent system with displacement built into its design rather than added as an option, which is why displaced-MA discussions cite it so often.

## Implementations in the Library

- Displaced MA (LuxAlgo): https://www.luxalgo.com/library/indicator/displaced-ma/

## Related concepts

- Moving Average Crossovers: https://www.luxalgo.com/library/concept/moving-average-crossovers/
- MA Slope Filter: https://www.luxalgo.com/library/concept/ma-slope-filter/
- Dynamic S/R Via MA: https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/
- MA Ribbon: https://www.luxalgo.com/library/concept/ma-ribbon/
- Golden Cross: https://www.luxalgo.com/library/concept/golden-cross/
- Death Cross: https://www.luxalgo.com/library/concept/death-cross/
- Guppy GMMA: https://www.luxalgo.com/library/concept/guppy-gmma/
- Anchored MA: https://www.luxalgo.com/library/concept/anchored-ma/
- MA of MA: https://www.luxalgo.com/library/concept/ma-of-ma/

---

Source: https://www.luxalgo.com/library/concept/displaced-ma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/