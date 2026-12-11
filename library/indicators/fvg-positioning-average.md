The **FVG Positioning Average** estimates where significant participants are positioned by averaging the initiation prices of recent fair value gaps, the last levels traded before each imbalance opened. Because forceful buying or selling is what creates a gap, those averages act as a footprint of that activity, plotted as a Bull Average and a Bear Average.

## How to Trade the FVG Positioning Average?

- **Bull Average**: visible while price holds above it, a level buyers are expected to defend for the uptrend to stay intact.
- **Bear Average**: visible while price holds below it, the mirror-image ceiling in downtrends.
- **One average alone**: marks a clear dynamic support or resistance line for the prevailing trend, a reference for entries, exits, and stop placement.
- **Both averages visible**: buyers and sellers are competing for control. Watch for continuation after weak counter-attempts, a reversal if a new level gets established, or consolidation while price oscillates between the two lines.

Initiation levels are precise by design: a bullish gap's initiation is its lowest point (the base), a bearish gap's is its highest (the peak). Every gap feeding the current averages can be displayed on the chart for reference and hidden through the "Show FVGs on Chart" toggle.

## FVG Positioning Average Settings

- **FVG Lookback**: how much history feeds the averages, counted in bars or in gaps depending on the lookback type.
- **Lookback Type**: "Bar Count" keeps the averages tied to the recent chart window (lines hide when no qualifying gap falls inside it), while "FVG Count" always uses a set number of gaps for a continuous, longer-term view.
- **ATR Multiplier**: a gap must be wider than ATR times this value to count, focusing the calculation on meaningful imbalances.

## Frequently Asked Questions

### What exactly is an initiation level?

It is the price where a fair value gap began: the last traded level before the imbalance opened. Bullish gaps record their base, bearish gaps their peak, and those points are what the two averages are built from.

### How is this different from the FVG Channel?

The [FVG Channel](/library/indicator/fvg-channel/) averages the mitigation levels of unmitigated gaps into a five-band structure, whereas the Positioning Average tracks initiation prices to approximate where participants entered. One frames structure around price; the other frames positioning behind it.

### How do I access the FVG Positioning Average?

It is available free of charge in the LuxAlgo Library. Add it to your chart from this page, then match the lookback to the horizon you trade. You can also copy the source code from this page and run it anywhere Pine Script® runs.