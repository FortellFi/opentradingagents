# Point & Figure

A Meta & Composition concept (Chart transforms) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Point & Figure?

Point & Figure is a time-independent charting method that records price in alternating columns of X's (rising) and O's (falling). Two settings define the chart. The box size is the minimum move required to add a mark to the current column; the reversal count, classically three boxes, is how far price must retrace before a new column starts in the opposite direction. Moves smaller than a box never print, so a single column can span an hour or a month, and the chart only advances when price actually goes somewhere.

The method is one of the oldest in Western technical analysis, rooted in the figure charts of late-1800s tape readers and codified by Victor de Villiers in the 1930s. Because the reversal filter strips small fluctuations, [support and resistance](https://www.luxalgo.com/library/concept/s-r-zone/) appear as flat rows of column tops and bottoms, and signals are defined mechanically rather than by eye: a double top buy prints when an X column rises one box above the previous X column's high, with mirrored sell logic in O columns. Vertical and horizontal counts project objectives from column length and congestion width, projection logic in the spirit of the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/), and like all measured objectives they are estimates, not promises.

The counting methods deserve their own mention because nothing like them exists on bar charts. A vertical count takes an impulse column's length, multiplies by the box size and reversal count, and projects the product from the column's base as an objective; a horizontal count does the same with the width of a congestion zone, on the logic that the size of the cause scales the effect. Three-box charts also carry a unique trendline convention: bullish support and bearish resistance lines drawn at 45 degrees from lows and highs, possible only because the x-axis counts columns rather than time.

Box sizing is where the old method meets modern practice. Fixed boxes suit tick-denominated futures; percentage boxes keep the chart meaningful across large price ranges, the same motivation as logarithmic [chart scales](https://www.luxalgo.com/library/concept/chart-scales/); and volatility-scaled boxes adapt the filter to conditions. The framework also composes: LonesomeTheBlue's PnF RSI and PnF Moving Average studies recompute familiar indicators on the box series so they update only on filtered progress, and the method's long-standing role in relative-strength work applies the same columns to ratio series for rotation decisions.

## How to read a Point & Figure chart

Everything on the chart follows from two settings and the column logic, so reading it is a short procedure.

1. Fix the two parameters: box size (fixed, percentage, or volatility-scaled) and reversal count, classically three boxes.
2. Check the construction source: close-only charts print less and filter more; high/low charts register intrabar extremes.
3. Read the columns: X's rise, O's fall, and a new column starts only after a reversal-sized retracement from the current column's extreme.
4. Locate the signals: double and triple tops and bottoms, catapults, and the 45-degree bullish support and bearish resistance lines conventional on three-box charts.
5. Project the counts: vertical counts from impulse columns and horizontal counts from congestion width give objectives, treated as scenarios rather than promises.

## How traders use it

- As a trend filter: the current column's direction is a simple regime read, since a column only flips after a reversal-sized retracement; the 45-degree trendlines conventional on three-box charts extend the same idea across columns.
- As a mechanical signal set: double and triple top and bottom [breakouts](https://www.luxalgo.com/library/concept/breakout/) give unambiguous, backtestable entries, because a box either printed or it did not.
- As a noise filter for other tools: familiar oscillators and averages can be recomputed on the box series instead of raw bars, inheriting the reversal filter so they update only when price makes filtered progress.
- For relative strength: running the columns on a ratio of two instruments, an application of [cross-instrument composition](https://www.luxalgo.com/library/concept/cross-instrument-composition/), turns rotation decisions into mechanical column reads, a long-standing institutional practice.
- As an alert framework: because box prints and column flips are discrete events, they map cleanly onto alerts and webhooks, letting a chart that ignores time notify you the moment filtered price actually does something.

## Point & Figure vs related chart transforms

- **Renko** (https://www.luxalgo.com/library/concept/renko/): Both discard time, but Renko prints uniform bricks one move at a time and typically needs a two-brick move to reverse. Point & Figure stacks boxes into columns, separates box size from reversal count, and carries a signal vocabulary (double tops, counts, 45-degree lines) that Renko lacks.
- **Alternative Bar Types** (https://www.luxalgo.com/library/concept/alternative-bar-types/): Tick, volume, and range bars change when a bar closes but still draw ordinary OHLC bars, so standard tools carry over. Point & Figure abandons bar anatomy altogether; only filtered directional movement remains.
- **Heikin Ashi** (https://www.luxalgo.com/library/concept/heikin-ashi/): Heikin Ashi smooths by averaging bar components but keeps the time axis and bar form, so it softens noise while preserving the familiar chart. Point & Figure removes noise by refusing to print it, and removes time entirely; the two denoise by fundamentally different contracts.

## FAQ

### What does the 3-box reversal mean on a Point & Figure chart?

It means price must retrace at least three boxes' worth from the current column's extreme before the chart starts a new column in the opposite direction. Smaller pullbacks are ignored entirely. Raising the reversal count filters more noise and produces slower, longer columns; lowering it makes the chart more sensitive. Three boxes is the common convention, not a law, and the right setting depends on box size and the instrument.

### Can you use Point & Figure charts intraday?

Yes. The method only needs a price stream, so it works on intraday data with appropriately small or volatility-scaled (ATR-based) box sizes. Two details matter: whether boxes are built from closes or from highs and lows, which changes what prints, and the fact that identical settings behave very differently across instruments. Time still never appears on the axis, so session context has to come from elsewhere.

### How should the box size be chosen?

By the horizon and the instrument. Fixed boxes work where tick economics dominate; percentage boxes keep charts comparable across big price ranges and long histories; volatility-scaled boxes, an instance of [adaptive parameterization](https://www.luxalgo.com/library/concept/adaptive-parameterization/), retune the filter as conditions change. The box is the chart's noise threshold, so the honest procedure is choosing what size of move you consider meaningful and letting that decide the setting.

### What is a double top buy signal in Point & Figure?

The elementary buy: the current X column rises one box above the previous X column's high, showing demand exceeded its last ceiling. The triple top version requires clearing two prior column highs, and combinations with trendline breaks form catapults. The sell signals mirror all of this in O columns. Their appeal is that each either printed or did not, leaving nothing to interpretation.

### What are vertical and horizontal counts?

Projection techniques unique to the method. A vertical count multiplies an impulse column's length in boxes by the box size and reversal count, projecting the result from the column's base. A horizontal count uses the width of a congestion pattern instead, sizing the objective by the length of the cause. Both produce scenario objectives to plan around, and both routinely miss; they estimate potential, not obligation.

### Is Point & Figure still used today?

Yes, in specific niches. Relative-strength practitioners run rotation frameworks on Point & Figure ratio charts, long-horizon chartists value its compression of years into readable structure, and systematic traders exploit its unambiguous signal definitions. It has ceded the mainstream to candlesticks, but as a filtered, time-free lens layered onto ordinary analysis, the method solves problems modern charts still have.

## Implementations in the Library

- Point & Figure (LuxAlgo): https://www.luxalgo.com/library/indicator/point-and-figure/

## Related concepts

- Renko: https://www.luxalgo.com/library/concept/renko/
- Kagi: https://www.luxalgo.com/library/concept/kagi/
- Line Break: https://www.luxalgo.com/library/concept/line-break/
- Alternative Bar Types: https://www.luxalgo.com/library/concept/alternative-bar-types/
- Custom Indices/baskets: https://www.luxalgo.com/library/concept/custom-indices-baskets/
- Chart Scales: https://www.luxalgo.com/library/concept/chart-scales/
- Volume-adjusted Time: https://www.luxalgo.com/library/concept/volume-adjusted-time/
- EquiVolume: https://www.luxalgo.com/library/concept/equivolume/
- Heikin Ashi: https://www.luxalgo.com/library/concept/heikin-ashi/
- Ratio/spread Charts: https://www.luxalgo.com/library/concept/ratio-spread-charts/

---

Source: https://www.luxalgo.com/library/concept/point-and-figure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/