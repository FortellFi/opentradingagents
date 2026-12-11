**Intermarket Swing Projection** redraws the swing structure of any external symbol directly on your chart, rescaled so both markets share one price axis: intermarket analysis without leaving the active symbol. Each swing from the second market becomes a z-score, then is re-expressed through the average and standard deviation of your own chart's swings, so an index, metal, currency, or crypto series plots in levels your symbol understands.

## How to Trade the Intermarket Swing Projection?

- **ZigZag mode**: follow the external market's swing highs and lows alongside your own to compare trend phase, timing, and volatility.
- **Horizontal Levels mode**: projected swing extremes extend forward, and the active symbol often treats them as support or resistance, confluence sourced entirely from another market.
- **Average color mode**: levels below the mean print bullish, above it bearish; **Pivot mode** colors swing lows bullish and swing highs bearish.
- **Structural divergence**: when the two structures stop confirming each other, look for leading or lagging behavior between the markets.

Pivot Length tunes how significant a swing must be, Show Last bounds how much structure stays visible, and Spread pushes the projected levels further from, or closer to, the average of your chart's swings (the zigzag is unaffected). Backpaint plots swings at their true historical location, which keeps past studies honest.

## Intermarket Swing Projection Settings

- **Ticker** and **Timeframe**: the external market and the timeframe its swings are detected on.
- **Show Last**: number of swing points displayed.
- **Pivot Length**: swing sensitivity. Higher values keep only broader pivots.
- **Spread**: expands or contracts the projected levels without touching swing detection.
- **Backpaint**: anchors swings at their historical bars rather than at detection.
- **Style**: zigzag and level visibility, color mode, and colors.

## Frequently Asked Questions

### Which market pairs are worth projecting?

Anything with a suspected relationship: index futures against each other, a stock against its index, gold or a currency against equities. The rescaling absorbs differences in price range and volatility, so very unlike assets still compare cleanly.

### How do I check the relationship before trusting the levels?

Quantify it first: [Historical Correlation](/library/indicator/historical-correlation/) measures how tightly two symbols have tracked each other over time. Projected structure carries more weight when the underlying correlation is stable.

### How can I access the Intermarket Swing Projection?

It is free to use via the LuxAlgo Library. The page also lets you run it inside Quant, our coding agent, to explore ticker and timeframe combinations. You can also copy the source code from this page and run it anywhere Pine Script® runs.