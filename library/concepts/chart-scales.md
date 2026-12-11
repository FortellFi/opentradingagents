# Chart Scales

Also known as: log vs linear, percent.
A Meta & Composition concept (Chart transforms) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Chart Scales?

A chart scale is the rule that maps price to vertical distance on a chart. On a linear (arithmetic) scale, equal distances represent equal price increments: the move from 10 to 20 occupies the same height as the move from 90 to 100, even though the first doubles the asset and the second adds about 11%. On a logarithmic scale (strictly semi-log, since the time axis stays linear), equal distances represent equal ratios: 10 to 20 spans the same height as 50 to 100, and any constant percentage growth rate plots as a straight line. A percent scale rebases the axis to a reference point (often the first visible bar) and shows change from that anchor, so overlaid symbols become directly comparable.

The scale is not cosmetic; it changes the geometry of everything drawn in chart space. A straight [trendline](https://www.luxalgo.com/library/concept/trendline/) or [parallel channel](https://www.luxalgo.com/library/concept/parallel-channel/) drawn on a linear chart becomes a curve in log space (horizontal levels excepted), and patterns that look clean on one scale can look broken on the other. The common convention is log for long histories, wide price ranges, and high-growth assets, so early data stays readable and every doubling gets equal weight; over short windows where price varies by a few percent, the two scales are nearly indistinguishable. Indicator values do not change with the scale, because they are computed from the price series, not from screen geometry.

## How to read and choose a chart scale

Before trusting any drawn object, establish which scale the chart is on and whether it fits the data's range.

1. Check the axis spacing: if the gridlines for 10, 20, 40, 80 are evenly spaced, the scale is logarithmic (equal ratios); if 10, 20, 30, 40 are evenly spaced, it is linear (equal increments).
2. Match the scale to the range: for multi-year histories or assets that have moved by large multiples, log keeps percentage moves comparable across the whole chart; for short intraday windows, linear is standard and the difference is negligible.
3. Re-validate geometry after switching: trendlines, channels, and pattern boundaries drawn on one scale do not carry over as straight lines on the other, so redraw and reassess before acting on them.

## How traders use it

- As the workspace for long-horizon trend analysis: on a log scale, constant-percentage growth plots as a straight line, which is why multi-year trendlines and growth channels on high-growth assets are drawn in log space; [power-law growth curves](https://www.luxalgo.com/library/concept/power-law-growth-curves/) fit to assets like Bitcoin also work on log prices, though they plot straight only when the time axis is log-scaled as well.
- As a drawing convention: pick one scale per instrument and horizon and keep it, because a channel respected for years on a log chart generally does not exist as a straight line on the linear version of the same data.
- As a calculation choice for retracement tools: [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/) levels can be interpolated arithmetically or in log space, and on wide ranges the two produce visibly different levels, so the tool's setting should match the scale you analyze on.
- As a comparison device: percent scale rebases every overlaid symbol to a common anchor, turning the chart into a [relative performance](https://www.luxalgo.com/library/concept/relative-strength-comparative/) view rather than an absolute price view.

## Chart Scales vs other chart transforms

- **Renko** (https://www.luxalgo.com/library/concept/renko/): Renko rebuilds the bars themselves from fixed-size price bricks and discards the uniform time axis; a chart scale changes only how the vertical axis spaces prices and leaves every bar's data untouched.
- **Heikin Ashi** (https://www.luxalgo.com/library/concept/heikin-ashi/): Heikin Ashi keeps one candle per period but recomputes it from averaged values, so its opens and closes are synthetic prices rather than traded ones; switching scale never alters a single plotted value, only the spacing between them.
- **Ratio/spread Charts** (https://www.luxalgo.com/library/concept/ratio-spread-charts/): A ratio chart divides one instrument by another to create a new relative-performance series; a percent scale merely rebases the display of each series, and the underlying data remains each instrument's own price.

## FAQ

### Should I use a log or a linear chart?

Convention, not law: log for long histories, wide price ranges, and high-growth assets, because equal vertical distance means equal percentage change; linear is fine for short windows where the range is a few percent and the two look nearly identical. What matters most is consistency, since trendlines and patterns drawn on one scale do not transfer to the other.

### Why did my trendline stop working when I switched to log scale?

Because straightness is scale-dependent. A sloped line on a linear chart maps to a curve on a log chart, and vice versa; only horizontal lines, which mark a single price, survive the switch unchanged. The trendline did not fail, it was drawn in a different geometry. Redraw it on the scale you actually analyze in and judge its touches there.

### Do indicators like RSI change on a logarithmic chart?

No. Indicators are computed from the underlying price series, so their values are identical on log and linear charts; only the visual spacing of prices changes. The exceptions are tools that work in chart space or offer an explicit log mode, such as Fibonacci retracements interpolated logarithmically or regressions fit on log prices, where the setting genuinely changes the output.

## Implementations in the Library

- Bitcoin Power Law (LuxAlgo): https://www.luxalgo.com/library/indicator/bitcoin-power-law/

## Related concepts

- Renko: https://www.luxalgo.com/library/concept/renko/
- Kagi: https://www.luxalgo.com/library/concept/kagi/
- Point & Figure: https://www.luxalgo.com/library/concept/point-and-figure/
- Line Break: https://www.luxalgo.com/library/concept/line-break/
- Alternative Bar Types: https://www.luxalgo.com/library/concept/alternative-bar-types/
- Custom Indices/baskets: https://www.luxalgo.com/library/concept/custom-indices-baskets/
- Volume-adjusted Time: https://www.luxalgo.com/library/concept/volume-adjusted-time/
- EquiVolume: https://www.luxalgo.com/library/concept/equivolume/
- Heikin Ashi: https://www.luxalgo.com/library/concept/heikin-ashi/
- Ratio/spread Charts: https://www.luxalgo.com/library/concept/ratio-spread-charts/

---

Source: https://www.luxalgo.com/library/concept/chart-scales/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/