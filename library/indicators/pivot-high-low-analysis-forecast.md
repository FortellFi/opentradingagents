**Pivot High/Low Analysis & Forecast** puts numbers on market swings. Every confirmed pivot high and low is measured for Δ%, the percentage change from the previous pivot of the same type, and Δt, the bars elapsed since that pivot, with a dashboard tracking the cumulative mean of each metric across every pivot on the chart. From those means it projects the time position of upcoming pivots, drawing vertical dashed lines where the next high or low is statistically due.

## How to Trade the Pivot High/Low Analysis & Forecast?

- **Δ% against its mean**: swings larger than the cumulative average stand out as significant; smaller ones can be filtered as noise.
- **Δt readings**: the spacing between same-type pivots reveals how regular the market's swing cadence is.
- **Forecast lines**: watch behavior as a dashed projection approaches: a pivot forming on schedule, as in the original release's example, validates the cadence read.
- **Dashboard means**: typical swing size and spacing summarized at a glance for the symbol and timeframe at hand.

The projection itself is transparent: the most recent pivot high's position plus the average distance between pivot highs, and likewise for lows. It reads swing structure descriptively, an analysis and planning layer rather than an execution signal.

## Pivot High/Low Analysis & Forecast Settings

- **Length**: window size for pivot detection; larger values qualify only broader swings.
- **Show Forecasted Pivots**: toggles the dashed projection line for the next pivot high; the pivot-low projection is drawn regardless of this setting.
- Dashboard options set its location, size, and text/frame colors.

## Frequently Asked Questions

### Can I trade its signals in real time?
That isn't the design: pivots confirm with a lag, and the outputs are descriptive statistics rather than entries. Use it to frame expectations for swing size and timing, and pair it with other tools for execution.

### How does it compare with a ZigZag?
A [ZigZag](/library/indicator/zigzag/) connects alternating swing points to draw the legs between them; this tool leaves the pivots in place and quantifies them (magnitude, spacing, and a forecast of the next occurrence) so the two complement rather than overlap.

### How do I access it?
Free of charge in the LuxAlgo Library. Load it into Quant, our coding agent, right here on the page for a closer look. You can also copy the source code from this page and run it anywhere Pine Script® runs.