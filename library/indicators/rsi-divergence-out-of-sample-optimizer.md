**RSI Divergence: Out-of-Sample Optimizer** turns divergence trading into a controlled experiment: it simulates regular bullish and bearish divergences between price and RSI across an entire range of RSI periods, ranks them by your chosen metric, and tests whether the winner survives on data it never saw. Divergences follow the standard definitions (a lower low in price paired with a higher RSI low, or the bearish mirror), confirmed by pivot lookbacks.

Three chronological phases mirror the in-sample/out-of-sample split: In-Sample optimization scans every period, Out-of-Sample validation locks the best one and replays it on unseen data, and Forward testing carries the validated setting to the current bar.

## How to Trade the RSI Divergence: Out-of-Sample Optimizer?

- **In-Sample winner**: the RSI period topping your Optimization Metric (ten choices, including Net Profit, Profit Factor, Sharpe Ratio, Win Rate, Drawdown, and Z-Score).
- **Out-of-Sample verdict**: whether the edge persisted out of sample or evaporated as curve fit.
- **Sensitivity Table**: a heatmap of every tested period. A broad green cluster suggests robustness, a lone spike is a warning.
- **Simulated trade rules**: entries fill at the close of the bar on which a divergence confirms; exits use ATR-multiplied stops and targets, with optional Exit on Opposite Signal.

## RSI Divergence: Out-of-Sample Optimizer Settings

- **In-Sample Start/End / Out-of-Sample Start/End**: the optimization and validation windows.
- **Min/Max RSI Period**: the range of RSI lengths simulated.
- **Optimization Metric**: the KPI used to rank periods.
- **Pivot Left/Right Bars**: bars required either side to confirm an RSI pivot.
- **Max Divergence Bars**: maximum pivot distance for a valid divergence.
- **Stop Loss/Take Profit ATR Multiplier and Exit on Opposite Signal**: the simulated exit logic.
- **Extra Dashboard Metric 1/2, Dashboard Position/Size**: extra statistics and dashboard placement.

## Frequently Asked Questions

### Does a strong in-sample result mean the setting will keep working?

No, that is why the tool exists. The out-of-sample and forward phases expose settings fitted to historical noise, so read all three phases together before trusting a period.

### Is there a lighter way to avoid committing to one RSI length?

Yes. [RSI Multi Length](/library/indicator/rsi-multi-length/) sidesteps the choice by averaging RSIs across a whole band of lengths and showing how many agree. Optimization picks a period; aggregation hedges across them.

### How do I access the optimizer?

Free, via the LuxAlgo Library. It also runs in Quant, our coding agent, straight from this page, fitting for a tool whose whole point is testing discipline. You can also copy the source code from this page and run it anywhere Pine Script® runs.