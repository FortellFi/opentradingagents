**AI SuperTrend Clustering Oscillator** compresses an entire family of SuperTrend calculations into three readable lines. It sweeps the Factor Range, measures the difference between the closing price and every variant, and lets a k-means routine sort those differences into three clusters on every bar within the Historical Bars Calculation window. The centroids plot as the bullish output (the strongest upward group), the bearish output (the weakest), and a consensus output between them: one pane showing how much the whole SuperTrend spectrum agrees.

## How to Trade the AI SuperTrend Clustering Oscillator?

- **Consensus above zero**: the balance of the sweep reads uptrend; below zero, downtrend.
- **Bearish output above zero**: even the most bearish cluster is positive, strong confirmation of a bull trend. The mirror, a bullish output below zero, corroborates the bear case.
- **Outputs in conflict**: when the consensus direction is contradicted by the bullish or bearish output, treat the tension as an early warning of a reversal or retracement.
- **Biasing the sweep**: the minimum and maximum factors tilt the whole read toward short-term or long-term trends.

A Smooth input steadies all three outputs, and the performance inputs let you trade calculation depth for load time when the factor sweep gets dense.

## AI SuperTrend Clustering Oscillator Settings

- **ATR Length**: period of the ATR inside every SuperTrend in the sweep.
- **Factor Range**: the minimum and maximum factor values covered.
- **Step**: increment between factors. Finer steps mean a denser sweep.
- **Smooth**: smoothing applied to the indicator outputs.
- **Maximum Iteration Steps**: iteration cap for centroid calculation.
- **Historical Bars Calculation**: bars over which everything is computed.

## Frequently Asked Questions

### What does it mean when the outputs contradict each other?

Disagreement means the extremes of the sweep are pulling away from the average read, a tension that can precede a reversal or retracement. Many traders pull risk down at that point, or stand aside until the outputs realign.

### How does it relate to SuperTrend AI?

It extends the same research line. [SuperTrend AI](/library/indicator/supertrend-ai-clustering/) works on the price chart itself, while this oscillator clusters the full factor sweep into bullish, bearish, and consensus lines in a separate pane: trend agreement as a reading rather than a level.

### How do I access the AI SuperTrend Clustering Oscillator?

Access is free on the LuxAlgo Library. This page can push it straight into Quant, our coding agent, for hands-on testing before it earns a slot on your layout. You can also copy the source code from this page and run it anywhere Pine Script® runs.