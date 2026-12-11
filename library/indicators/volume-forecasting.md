**Volume Forecasting** extrapolates the periodic behavior of trading volume to project activity several bars into the future: seasonality tooling pointed at participation instead of price. The chart is segmented into equidistant intervals, and each forecast reads the median of the bars occupying the same slot across the last N intervals, bracketed by the first and third quartiles. Comparing those historical forecasts against realized volume shows at a glance how faithfully a symbol follows its own rhythm.

## How to Trade the Volume Forecasting?

- **Rising forecast**: slots where the projection climbs mark windows where activity has historically escalated, a cue to time entries and exits around the extra liquidity.
- **Forecast vs. realized volume**: a live print far above or below its projection flags a session behaving out of character.
- **Interquartile range**: the band frames the statistical expectation for where volume should settle; it spans the middle half of recent values for that slot, so prints far outside it stand out from the symbol's usual rhythm.

Forecast quality tracks periodicity: the more pronounced a security's volume cycle, the more precise the projection. Alongside the rest of the [time-and-seasonality tools](/library/family/time-seasonality/), it answers when the market is likely to get busy, never which direction it will move.

## Volume Forecasting Settings

- **Median Memory**: the number of days feeding the median and quartile calculations. More memory steadies the forecast, less lets it adapt to recent cycles.
- **Forecast Window**: how many bars ahead the projection extends.
- **Auto Forecast Window**: sizes the window automatically so the forecast completes the current interval.

## Frequently Asked Questions

### Why doesn't Volume Forecasting work on some symbols?

It needs volume data to operate. On tickers whose feed reports no volume there is nothing to decompose, so no forecast can be drawn.

### How does it differ from Volume Surprise?

Volume Forecasting projects the expected volume path forward, while [Volume Surprise](/library/indicator/volume-surprise/) scores how far already-printed volume deviates from its expectation. Many traders run them as a pair: one for planning, one for reacting.

### Is Volume Forecasting free?

Yes. It belongs to the free collection on the LuxAlgo Library. You can also load it into Quant, our coding agent, straight from this page and experiment with it on your own markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.