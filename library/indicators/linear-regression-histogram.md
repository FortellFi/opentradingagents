**Linear Regression Histogram** treats a trend the way a statistician treats a dataset. It fits a least-squares regression through recent closes, wraps the fit in a regression channel sized by a multiple of the RMSE, slices that channel into equal-width bins, and counts how many price values land in each one. Each bin's count is drawn as a histogram bar to the right of the latest bar, so the bins collecting the most hits show the longest bars: the zones this trend keeps coming back to.

## How to Trade the Linear Regression Histogram?

- **Longest histogram bars**: prices cluster there more than anywhere else in the channel, marking zones of interest inside the prevailing trend.
- **Revisit behavior**: because these intervals have absorbed price repeatedly, they can act like support or resistance that follows the trend rather than sitting at a fixed level.
- **Granularity control**: more bins carve the channel into finer zones, fewer bins merge activity into broader areas. Match the resolution to how precise your entries need to be.

As the regression rolls forward, the channel and its bins update with it, so the highlighted zones always describe the current fit rather than stale structure.

## Linear Regression Histogram Settings

- **Length**: how many past closing prices feed the regression. Longer settings describe the broader trend, shorter ones hug recent action.
- **Bins Number**: the number of channel lines drawn; the channel is divided into one fewer interval than this (9 at the default of 10), controlling how granular the frequency map is.
- **Mult**: multiplies the RMSE to set channel width. Raise it to capture more of the price action, lower it to focus on the trend's core.
- **Src**: the price source used for the analysis.

## Frequently Asked Questions

### What do the longest histogram bars represent?

They are the channel intervals where price has appeared most often over the analysis window. That clustering points to areas of market interest within the trend: prices where activity concentrated before and may concentrate again, sometimes behaving as support or resistance.

### What does it add over a plain regression channel?

A standard channel shows the fit and its outer bands; this build adds a frequency count inside the channel, revealing where along the slope price actually spent its time. If you would rather have fresh fits drawn period by period, [Periodic Linear Regressions](/library/indicator/periodic-linear-regressions/) covers that angle.

### Is the Linear Regression Histogram free to use?

Yes. It is available free through the LuxAlgo Library. You can also run and backtest it in Quant, our coding agent, straight from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.