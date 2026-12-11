**Internal Candle Strength** opens up the anatomy of a candlestick, slicing each bar into stacked rows and scoring every row from 0% (strongest bearish) to 100% (strongest bullish) using trend behavior read from a lower timeframe. One close and one color can hide an entire fight; this view shows where inside the bar the balance of power actually tipped.

## How to Trade the Internal Candle Strength?

- **Rows near 100%**: the lower-timeframe trend through that slice of the bar was firmly bullish.
- **Rows near 0%**: bearish control across that section of the range.
- **Sharp shifts at the extremes**: sudden strength changes in the top or bottom rows of a bar can flag exhaustion or an approaching reversal.
- **Confirmation before entry**: check whether a signal candle's internal rows agree with the trade you are about to take.

Feed it intrabar data such as 5-minute rows on a 30-minute chart. The selected timeframe must be lower than the chart's (that is what makes the internal mapping meaningful) and both scalpers and swing traders can tune the resolution to their horizon.

## Internal Candle Strength Settings

- **Timeframe**: the lower timeframe supplying intrabar trend data; always choose one below the chart timeframe.
- **Row Size**: the target price height of each row, so a candle's range splits into roughly range ÷ Row Size equal rows. With **Auto** on (the default), the height is set to one tenth of the 200-bar ATR instead. Smaller values mean more rows and finer resolution, larger values mean fewer, broader zones.

## Frequently Asked Questions

### Why must the data timeframe be lower than the chart's?

The rows are built from trend readings inside the current bar, and only a lower timeframe contains that intrabar detail. A higher or equal timeframe has nothing internal to offer, so the lower selection is required for the strength data to stay accurate.

### What if I want intrabar volume rather than trend?

That is a different lens on the same idea. [Volume Delta Candles](/library/indicator/volume-delta-candles/) breaks bars down by buying and selling volume, and the two can be read side by side for a fuller intrabar picture.

### How do I access Internal Candle Strength?

Free, through the LuxAlgo Library. From this page you can launch it in Quant, our coding agent, and test row sizes against your usual charts. You can also copy the source code from this page and run it anywhere Pine Script® runs.