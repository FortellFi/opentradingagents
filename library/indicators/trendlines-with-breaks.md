**Trendlines with Breaks** anchors a support line and a resistance line to recent pivot points, extends them at a slope you control, and flags the moment price breaks through either one. It is the house baseline for automated trendline analysis: three slope engines to choose from, integrated alerts on every break, and backpainting that can be switched off to show lines as they became known when signal precision matters more than aesthetics.

## How to Trade the Trendlines with Breaks?

- **Break of the upper trendline**: a bullish breakout cue, marked in real time and usable with any standard trendline methodology to project potential price direction.
- **Break of the lower trendline**: the bearish mirror, useful for breakdown entries or as an exit trigger.
- **Slope method shapes behavior**: ATR (the default) gives a consistent slope across lines; Stdev varies it with statistical variance; Linreg follows the regression slope.
- **Backpaint disabled**: aligns the lines with current prices instead of offsetting them into the past, the stricter view for live evaluation.

By default the trendlines are backpainted, offset back by the length specified in the settings, which reads cleanly on historical charts. Signals themselves arrive without backpainting issues, so timely decision-making stays intact.

## Trendlines with Breaks Settings

- **Swing Detection Lookback** (default 14): the pivot detection period the trendlines are built from.
- **Slope**: steepness control; values above 1 create steeper angles, while 0 turns the lines into horizontal levels.
- **Slope Calculation Method**: Average True Range, Standard Deviation, or Linear Regression.
- **Backpaint**: keep the historical offset or align lines with current data.

## Frequently Asked Questions

### Do the trendlines repaint?

The plotted values do not change once drawn, but with Backpaint on (the default) each line only appears once its pivot is confirmed, Swing Detection Lookback bars later, and is then drawn back from the pivot itself, so on history a line starts earlier than it could have been known live. The B break labels print on the bar of the break and are not shifted. Disabling Backpaint plots each line from the bar it became known, the view that matches live trading.

### Is there a bigger trendline tool in the library?

Yes. The [Trendline Breakout Navigator](/library/indicator/trendline-breakout-navigator/) runs long, medium, and short-term lines simultaneously and grades bars against all three. This build stays deliberately lean: one pair of lines, clear breaks, instant alerts.

### Is Trendlines with Breaks really free?

It is. The indicator sits in the free LuxAlgo Library. You can also feed it to Quant, our coding agent, from this page and backtest its breakout signals before committing them to a live plan. You can also copy the source code from this page and run it anywhere Pine Script® runs.