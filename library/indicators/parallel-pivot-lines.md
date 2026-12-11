**Parallel Pivot Lines** connects past pivot highs and lows with families of parallel lines, every line adopting a slope derived from linear regression. The result behaves less like a live indicator and more like an automated drawing tool: stacked parallel channels laid through the swings that actually anchored price, ready to serve as sloped or horizontal support and resistance.

## How to Trade the Parallel Pivot Lines?

- **Slope = 1**: lines reproduce the slope of a regression fitted from the outermost displayed pivot to the current bar, a fast way to project with-trend support and resistance.
- **Slope = 0**: horizontal lines anchored at pivots, classic fixed shelves across the chart.
- **Negative Slope**: lines cut against the prevailing trend for counter-trend mapping.
- **Repeated touches**: a line price keeps respecting earns the same standing as a carefully drawn trendline.

The lines are drawn once the script reaches the last bar, through the most recent pivots, and a line does not move once drawn. On a live chart, each new bar adds another set built from the updated pivots and slope, stacked over the earlier sets until the indicator's line limit removes the oldest. For a clean drawing aligned with the latest swings, hide and unhide the indicator or nudge any setting; with very high *Length* or *Lookback* values, pivots can fall outside the 5,000-bar rendering buffer and no lines will appear.

## Parallel Pivot Lines Settings

- **Length**: pivot detection length; higher values connect only the more significant pivots.
- **Lookback**: how many lines to draw per pivot type. The total displayed is Lookback × 2.
- **Slope** (default 1): a multiplier from -1 to 1 applied to the linear regression slope that every line shares; 0 gives horizontal lines and negative values reverse the regression slope.

## Frequently Asked Questions

### Why don't the lines update as new bars form?
Each line stays where it was drawn, and the drawing is not re-fitted in place: on a live chart, every new bar stacks a fresh set from the latest pivots and slope over the earlier sets. Toggle its visibility or adjust a setting whenever you want it re-fitted to recent structure.

### What if I want lines that signal breaks automatically?
Reach for [Trendlines with Breaks](/library/indicator/trendlines-with-breaks/), which maintains its own trendlines and flags price breaking through them. Parallel Pivot Lines is deliberately static, better suited to mapping stable reference levels than to generating signals.

### How can I start using Parallel Pivot Lines?
It's a free indicator in the LuxAlgo Library. You can also send it into Quant, our coding agent, from this page and experiment with slopes and lookbacks there. You can also copy the source code from this page and run it anywhere Pine Script® runs.