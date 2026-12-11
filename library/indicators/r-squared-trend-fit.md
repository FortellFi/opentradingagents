**R-squared Trend Fit** scores how much of the lookback's price action a straight line explains, then refuses to call it a trend until the score beats luck, the first library build of the R-squared trend fit. Price is regressed against time over the lookback and the variance-explained reading plots between 0 and 1, colored by regime. In Statistical mode the gate's critical value comes from the significance test for the window length and confidence level, so short windows, which score high by chance, must clear a higher bar.

## How to Trade the R-squared Trend Fit?

- **Significant fit with a rising slope**: the regime turns Trending Up and the Clean Uptrend Qualified alert fires; the mirrored condition qualifies downtrends.
- **Reading below the critical value**: the window is statistically indistinguishable from noise, range conditions; both gate crossings are alerted.
- **Trend maturity warning**: consecutive falling readings after an extended significant stretch flag an aging trend, a decay symptom, explicitly not a reversal signal.

## R-squared Trend Fit Settings

- **Length** (default 20): the regression window.
- **Source** (default close).
- **Use Log Price** (default off): fits the logarithm for comparability across large moves.
- **Threshold Mode** (default Statistical) with **Confidence Level** (default 95%): the two-tailed t-test with n - 2 degrees of freedom sets the critical value.
- **Fixed Level** (default 0.25): the manual cutoff in Fixed mode.
- **Maturity: Bars In Trend** (default 10) and **Maturity: Falling Bars** (default 3): the warning's two streaks.
- Display: **Show Dashboard** (on), **Regime Background** (off), **Gradient Fill** (on).

## Frequently Asked Questions

### R-squared or ADX for trend strength?

The [Average Directional Index](/library/indicator/average-directional-index/) accumulates smoothed directional movement, reading strength with deliberate lag and no natural significance level. R-squared is a bounded goodness-of-fit statistic with an explicit cutoff for randomness: more testable, and less forgiving when a trend curves.

### Why did a strong-looking trend read as No Trend?

Usually curvature: R-squared rewards straight-line progress, so a parabolic acceleration or a deep mid-window pullback explains less variance linearly and can fall below the critical value while direction persists. Direction comes from the slope, which the squaring discards.

### What does the critical value actually represent?

The R-squared level random data would exceed at the chosen confidence for that window length. The build maps the t-test cutoff for a correlation onto R-squared, matching the published tables. Readings below it are unremarkable however trendy the chart looks.