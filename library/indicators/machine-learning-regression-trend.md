**Machine Learning Regression Trend** fits a linear regression channel the robust way: a RANSAC routine repeatedly samples the data, fits candidate lines, and keeps the model with the most inliers, so volatile spikes cannot drag the trend around. You get the familiar channel (support and resistance plus a forward projection) centered on a line fitted only to the observations that genuinely agree on a trend.

RANSAC works iteratively: select two random samples, fit a line, count how many points fall within the allowed error, save the model if inliers beat the threshold, and repeat until the iteration budget is spent. That inlier-first logic makes it deliberately conservative next to a plain least-squares fit that weighs every bar equally.

## How to Trade the Machine Learning Regression Trend?

- **Channel rails**: use the fitted channel as support and resistance, exactly as with a conventional regression channel, but with outliers excluded from the fit.
- **Red dots**: detected outliers; the more that appear, the noisier the tracked trend, so treat channel touches with extra caution.
- **Blue margin**: visualizes the allowed error band used to separate inliers from outliers.
- **Projection**: the extended fit sketches where the robust trend points next.

## Machine Learning Regression Trend Settings

- **Length**: the linear regression's calculation window.
- **Channel Width**: a multiplier on the fit's error (RMSE) that sets how wide the channel is drawn.
- **Source**: the input series used for the fit.
- **Minimum Inliers**: how many inliers a candidate model needs to be considered valid.
- **Allowed Error**: the tolerance for classifying inliers. "Auto" multiplies the average candle body size by your value, "Fixed" uses your value directly as the price tolerance.
- **Maximum Iterations Steps**: caps the RANSAC iteration count.

## Frequently Asked Questions

### What does RANSAC add over ordinary linear regression?

A standard fit, like the library's [Linear Regression tool](/library/indicator/linear-regression/), treats every bar in the window identically, so one violent move can tilt the whole channel. RANSAC detects and discards those outliers, which matters most in volatile markets.

### What do the red dots tell me?

Each dot is a bar the model rejected as an outlier. A cluster of them means the trend is being tracked through heavy noise, a useful warning before leaning on the channel's levels.

### How is the Machine Learning Regression Trend accessed?

Free through the LuxAlgo Library: get it on this page. It also runs inside Quant, our coding agent, if you want to push the idea further.