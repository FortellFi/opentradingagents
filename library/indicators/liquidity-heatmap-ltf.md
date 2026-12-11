**Liquidity Heatmap LTF** highlights, on your working chart, the candle bodies that carried the most volume on a lower timeframe of your choosing, a chart-built cousin of the resting-liquidity heatmap that estimates areas of concentrated interest from traded volume rather than order-book feeds. Every lower-timeframe body prints in a volume-shaded column heatmap with the heaviest highlighted, an immediate picture of where the real business was done.

## How to Trade the Liquidity Heatmap LTF?

- **Highlighted bodies (yellow by default)**: the lower-timeframe candle bodies with peak trading activity, candidate support and resistance where positioning concentrated.
- **Interval lines**: each highlighted body comes framed by two lines, keeping the zone easy to track as price returns to it.
- **Range and direction lines**: additional lines trace each candle's full range and color its direction, green for bullish and red for bearish; their colors are set in the Lines style inputs.
- **Volume shading**: every lower-timeframe body inside the chart bar is drawn and shaded by its volume, and only the highest-volume body takes the highlight.

For the cleanest read, consider hiding regular candles or switching to a more discreet presentation of price so the heat zones stand out.

## Liquidity Heatmap LTF Settings

- **LTF Timeframe**: the lower timeframe supplying opening/closing prices and volume. Keep it below your chart's timeframe for the calculation to make sense.
- Style inputs let you change the highlight color and tune the other graphical elements.

## Frequently Asked Questions

### Why isn't every high-volume area highlighted?

Only the single highest-volume lower-timeframe body in each chart bar gets the highlight color. Every other body is still drawn and shaded by its volume, so other busy areas show as warmer shades rather than the highlight.

### How does this differ from a volume profile?

A profile aggregates volume by price across a whole range, while this heatmap works candle by candle, spotlighting the individual lower-timeframe bodies where volume peaked. For swing-anchored aggregation, [Swing Volume Profiles](/library/indicator/swing-volume-profiles/) is the natural companion.

### How do I access the Liquidity Heatmap LTF?

Free through the LuxAlgo Library. You can load it into Quant, our coding agent, straight from this page for testing. You can also copy the source code from this page and run it anywhere Pine Script® runs.