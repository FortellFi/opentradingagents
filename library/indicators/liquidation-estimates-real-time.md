**Liquidation Estimates (Real-Time)** puts a number on the market's forced exits as they happen, estimating long and short liquidations on every bar and every timeframe. Exchange liquidation records are not part of standard chart data, so the indicator infers them from traded volume and the underlying price movement, a chart-native approximation of who is being flushed out, and when.

## How to Trade the Liquidation Estimates (Real-Time)?

- **Green bars — long liquidations**: printed when a sudden drop in price forces leveraged bulls out of their positions.
- **Red bars — short liquidations**: printed when a sharp rally squeezes leveraged bears into forced closes.
- **Dominance view**: plots the difference between long and short liquidations, showing which side the market is currently punishing.
- **Total and cumulative views**: the total sums both sides into one consolidated activity reading, while the cumulative view accumulates the short-minus-long difference, rising while short liquidations dominate, to help confirm trend strength and direction.

Waves of one-sided liquidations often accompany sentiment extremes, which is why traders watch them when mapping potential support and resistance, spotting trend reversals, and timing entries and exits.

## Liquidation Estimates (Real-Time) Settings

- **Mode**: selects how the liquidations chart is displayed: separate long and short columns (the default), or the dominance, total, and cumulative representations described above.
- **Longs Reference Price**: the base price used to calculate long liquidations.
- **Shorts Reference Price**: the base price used to calculate short liquidations.

## Frequently Asked Questions

### Is this actual exchange liquidation data?

No. Direct liquidation feeds are not available in chart data, so the indicator estimates them by analyzing trading volume together with the price move behind it. Treat the output as an approximation of liquidation pressure rather than an exchange ledger.

### How is this different from Liquidation Levels?

This tool estimates liquidations as they occur, bar by bar. The [Liquidation Levels indicator](/library/indicator/liquidation-levels/) works ahead of price instead, projecting the zones where leveraged positions would be forced out if the market gets there. The two pair naturally: one draws the map, the other times the event.

### How do I get access to Liquidation Estimates (Real-Time)?

It is free on the LuxAlgo Library. From this page you can also send it straight into Quant, our coding agent, to run it against your market. You can also copy the source code from this page and run it anywhere Pine Script® runs.