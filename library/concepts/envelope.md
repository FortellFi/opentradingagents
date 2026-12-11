# Envelope

A Volatility concept (Band & channel systems) in the LuxAlgo Library, with 3 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an Envelope?

An envelope is a pair of boundary lines offset symmetrically above and below a baseline, most commonly a moving average shifted up and down by a fixed percentage: upper = baseline × (1 + p), lower = baseline × (1 - p). Unlike [Bollinger Bands](https://www.luxalgo.com/library/concept/bollinger-bands/) or [Keltner Channels](https://www.luxalgo.com/library/concept/keltner-channels/), whose width breathes with measured volatility, a percentage envelope holds its relative width constant until the trader changes it. The classic case, a simple or exponential average with percent offsets, is often labeled an MA Envelope; the broader envelope idea also covers fixed offsets around other baselines such as regression fits or kernel smoothers.

Envelopes are among the older band constructions in technical analysis. Percentage bands around moving averages circulated in trading literature by the 1960s, and J.M. Hurst's 1970 book The Profit Magic of Stock Transaction Timing built a cycle methodology on constant-width envelopes around smoothed price. John Bollinger's standard-deviation bands came decades later; the fixed envelope is the ancestor of the adaptive band family.

The fixed offset is both the appeal and the burden. It gives a stable, easily interpreted definition of stretched: price beyond the band is further from the baseline than the chosen tolerance, full stop. But the right tolerance is instrument- and timeframe-specific, since a 2% band that contains nearly every daily close on a quiet large-cap stock would be crossed constantly on a volatile crypto pair. Envelopes therefore need periodic recalibration, and the percent distance they threshold is the same quantity the Disparity Index plots as an oscillator.

Modern envelope work varies the baseline more than the offset rule: kernel and penalized smoothers, as in Nadaraya-Watson or Whittaker envelopes, follow price more faithfully than a plain average, with bands offset by a fixed amount or a smoothed error term. Traders who want volatility-aware sizing calibrate the offset against [ATR](https://www.luxalgo.com/library/concept/atr/) or [realized volatility](https://www.luxalgo.com/library/concept/realized-volatility/) at review time, or track price's position between the bands in the spirit of [%B](https://www.luxalgo.com/library/concept/percent-b/). One thing the construction never does is signal compression: a fixed envelope cannot narrow, so squeeze reads belong to [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) and its relatives.

## How to Identify an Envelope on a Chart

Envelopes look like any band overlay at first glance; the fixed width is the giveaway:

1. Find the baseline: a moving average or smoother running through the middle of the two bands.
2. Check symmetry: the upper and lower lines should sit at equal proportional distances from that baseline.
3. Watch the width through a volatility shift: an envelope keeps its relative width through quiet and wild stretches, while adaptive bands visibly breathe.
4. Inspect the settings: an envelope exposes a length plus an offset percent, not a standard-deviation or ATR multiplier.
5. Judge calibration: if ordinary bars tag the bands constantly the offset is too tight; if price never gets close, it is too wide.

## How it's calculated

A pair of bands offset a fixed percentage above and below a moving average of price.

```
Basis_t = SMA_n,t = (1/n) × Σ C_(t-i) for i = 0..n-1
Upper_t = Basis_t × (1 + k/100)
Lower_t = Basis_t × (1 - k/100)

  t: bar index
  C_t: close of bar t
  i: summation index
  n: basis length in bars (commonly 20)
  SMA_n,t: simple moving average of the last n closes
  Basis_t: envelope midline
  k: band offset in percent of the basis (defaults vary by platform)
  Upper_t: upper envelope band
  Lower_t: lower envelope band
```

An EMA basis is a common variant, and some platforms offer a fixed point offset (Upper_t = Basis_t + d) instead of a percent.

Platform defaults for k differ widely (for example 10 on TradingView, 2.5 on StockCharts, 0.1 on MetaTrader), so k is tuned per market and timeframe.

Band width is constant in percent terms; unlike Bollinger Bands or Keltner Channels it does not adapt to volatility.

## How traders use it

- As an overextension gauge: price reaching or exceeding a band flags an unusually large displacement from the baseline, which range traders fade back toward the average, accepting that strong trends can hold price outside the band for extended stretches.
- As a whipsaw filter: requiring a close beyond the envelope, rather than a mere baseline cross, adds a dead zone around the average that suppresses many false moving-average crossover signals at the cost of later entries.
- As a trend channel: in steady trends the baseline plus one band can contain most of the swing, so pullbacks to the baseline or the near band become continuation entries while the far band frames profit-taking.
- As a scaling grid: mean-reversion traders add in steps as price pushes deeper beyond the band and exit toward the baseline, a ladder rather than a single trigger.
- As a recalibration routine: the offset is reset on a schedule so the bands contain a chosen share of recent closes, or re-anchored to a [volatility percentile](https://www.luxalgo.com/library/concept/volatility-percentile-rank/), keeping the fixed geometry honest as conditions drift.

## Envelope vs related concepts

- **Bollinger Bands** (https://www.luxalgo.com/library/concept/bollinger-bands/): Width is a multiple of the standard deviation of recent closes, so the bands expand and contract automatically with volatility; an envelope's width only changes when you change the setting.
- **Keltner Channels** (https://www.luxalgo.com/library/concept/keltner-channels/): Offset by a multiple of ATR rather than a fixed percent, so the channel adapts to average bar range and gaps; a percentage envelope treats a quiet week and a wild week identically.
- **Donchian Channels** (https://www.luxalgo.com/library/concept/donchian-channels/): Built from rolling highest highs and lowest lows rather than offsets around an average; the channel hugs recent extremes and serves breakout logic instead of overextension fades.

## FAQ

### What percentage should a moving average envelope use?

There is no standard number. The offset should reflect the instrument's typical noise on your timeframe: wide enough that ordinary fluctuation stays inside, tight enough that a band touch still means something. Textbook illustrations often use low single-digit percentages on daily equity charts, but volatility drifts over time, so any fixed setting needs periodic review.

### What is the difference between an envelope and Bollinger Bands?

Both wrap bands around a baseline; the difference is how width is set. An envelope uses a fixed offset (usually a percentage) that stays constant until you change it, while Bollinger Bands scale with the standard deviation of recent prices and widen or tighten on their own. Fixed width is simpler and more stable; adaptive width tracks changing volatility.

### Can an envelope be built around something other than a moving average?

Yes. The envelope construction is just a baseline plus symmetric offsets, so any smoother can serve as the center: linear regression fits, kernel-regression curves, or adaptive averages. The percent-offset moving average version is simply the oldest and most common form, which is why envelope and MA envelope are often used interchangeably.

### Do envelopes work better on logarithmic or linear charts?

Percentage offsets are proportional, so on a logarithmic scale the bands sit at a constant vertical distance from the baseline and keep their meaning across large price changes. On a linear chart of a long history, the same percent band looks thin at low prices and thick at high ones, so log scaling matches the construction better.

### How do envelopes behave in strong trends?

Price can ride the far band for long stretches, the same band-walking behavior adaptive channels show. Fading every touch there loses repeatedly, so trend-aware users either demand reversal confirmation before fading or flip the playbook, treating baseline pullbacks as continuation entries.

### Can an envelope show a volatility squeeze?

No. A squeeze is defined by band width contracting, and a fixed envelope's width never changes on its own. Compression reads need adaptive constructions and their derivatives, such as the [TTM Squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/), or a direct read of [range expansion and contraction](https://www.luxalgo.com/library/concept/range-expansion-contraction/).

## Implementations in the Library

- Whittaker Envelope (LuxAlgo): https://www.luxalgo.com/library/indicator/whittaker-envelope/
- Nadaraya-Watson Envelope (LuxAlgo): https://www.luxalgo.com/library/indicator/nadaraya-watson-envelope/
- Proximal Range Filter (LuxAlgo): https://www.luxalgo.com/library/indicator/proximal-range-filter/

## Related concepts

- Donchian Channels: https://www.luxalgo.com/library/concept/donchian-channels/
- Bollinger Bands: https://www.luxalgo.com/library/concept/bollinger-bands/
- %B: https://www.luxalgo.com/library/concept/percent-b/
- BandWidth: https://www.luxalgo.com/library/concept/bandwidth/
- Bollinger Squeeze: https://www.luxalgo.com/library/concept/bollinger-squeeze/
- Band Walk: https://www.luxalgo.com/library/concept/band-walk/
- Bollinger Band Tag Reversion: https://www.luxalgo.com/library/concept/bollinger-band-tag-reversion/
- Double Bollinger Zones: https://www.luxalgo.com/library/concept/double-bollinger-zones/
- Fibonacci Bollinger Bands: https://www.luxalgo.com/library/concept/fibonacci-bollinger-bands/
- Keltner Channels: https://www.luxalgo.com/library/concept/keltner-channels/

---

Source: https://www.luxalgo.com/library/concept/envelope/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/