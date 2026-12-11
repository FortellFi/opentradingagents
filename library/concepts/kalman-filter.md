# Kalman Filter

A Statistics concept (Regression & filtering) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Kalman Filter?

A Kalman filter is a recursive estimator, introduced by Rudolf Kálmán in 1960 for control engineering, that tracks the hidden state of a noisy system one observation at a time. Applied to markets, the usual assumption is that each print is an unobserved 'true' level plus noise. Every bar the filter predicts where that level should be from a simple motion model, then blends the prediction with the new price. The blending weight, called the Kalman gain, is recomputed each step from two variances: how much the true state is allowed to wander (process noise) and how noisy observations are (measurement noise).

Traders use it as an adaptive smoother: when the settings imply prices are informative, the gain rises and the filter hugs price; when they imply noise, it flattens and rides out chop. The same recursion can estimate an evolving hedge ratio between two instruments in [pairs trading](https://www.luxalgo.com/library/concept/pairs-trading-stack/), an example of [adaptive parameterization](https://www.luxalgo.com/library/concept/adaptive-parameterization/) done with explicit statistics. The caveat is that the output is only as good as the assumed model: the filter still lags at genuine turning points, and badly chosen noise settings produce smooth, confident-looking lines that are simply wrong.

## How a Kalman filter works

The filter is a two-step loop, predict then update, run once per bar.

1. Specify the model: choose the state to track (a smoothed price level, often paired with its velocity) and set the two noise variances, process and measurement. Their ratio is the filter's real tuning knob.
2. Predict: project the state one bar forward with the motion model (unchanged level, or level plus velocity) and widen its uncertainty by the process noise.
3. Update: when the bar arrives, compute the Kalman gain from the predicted uncertainty relative to measurement noise, then pull the prediction toward the observed price by that fraction and shrink the uncertainty.
4. Repeat every bar. The output plots like a moving average whose responsiveness follows the noise settings; two-state versions also emit a velocity estimate that reads as trend slope.

## How it's calculated

A recursively updated price estimate that blends each bar's prediction with the newly observed price, weighted by their relative uncertainties.

```
Prior_t = Est_(t-1)
PriorVar_t = Var_(t-1) + Q
K_t = PriorVar_t / (PriorVar_t + R)
Est_t = Prior_t + K_t × (P_t - Prior_t)
Var_t = (1 - K_t) × PriorVar_t

  P_t: observed price at bar t (the measurement), typically the close
  Est_t: filtered price estimate after the bar t update
  Prior_t: predicted estimate carried forward from bar t-1
  PriorVar_t: predicted error variance before the update
  Var_t: error variance after the update
  K_t: Kalman gain, the weight from 0 to 1 given to the new observation
  Q: process noise variance, how much the true level is assumed to move per bar (no universal default)
  R: measurement noise variance, how noisy prices are around the true level (no universal default)
  t: bar index
```

This is the scalar random-walk form (state transition and observation both equal to 1) used by chart implementations; the general filter runs the same predict and update cycle with state vectors and covariance matrices.

Only the ratio Q / R matters in steady state: raise it for a faster, noisier estimate, lower it for a smoother, laggier one.

Initialize Est_0 to the first price and Var_0 to any positive value; the gain converges to its steady state regardless.

## How traders use it

- As an adaptive baseline: the filtered level serves the familiar moving-average roles (slope color, crossovers, a trailing reference) with responsiveness governed by the noise model rather than a fixed length setting.
- As a dynamic hedge ratio: modeling the regression slope between two assets as the state lets the ratio update bar by bar, replacing a fixed-window [linear regression](https://www.luxalgo.com/library/concept/linear-regression/) in spread construction.
- As a velocity gauge: constant-velocity variants expose the estimated rate of change directly, which some systems use as a trend/chop classifier or a momentum input.
- As pre-processing: filtering a noisy series before it feeds another indicator trades a little delay for fewer whipsaw flips downstream.

## Kalman Filter vs related concepts

- **EMA** (https://www.luxalgo.com/library/concept/ema/): An EMA is effectively a Kalman filter frozen solid: constant gain, no uncertainty tracking. The Kalman recursion recomputes its gain every bar from the modeled variances, so its effective speed floats; in the steady state on a simple level-plus-noise model, the two converge to the same line.
- **KAMA** (https://www.luxalgo.com/library/concept/kama/): Both adapt their speed, but KAMA drives it from an efficiency ratio computed on recent price action, a heuristic. The Kalman gain comes from an explicit noise model. The difference is philosophy and tunability rather than one being reliably better.
- **Hodrick-Prescott Filter** (https://www.luxalgo.com/library/concept/hodrick-prescott-filter/): The HP filter fits the whole sample at once and uses future data, so its historical values change as new bars arrive. A standard Kalman filter is causal: each estimate uses only information available at that bar, which makes it usable for live signals, not just description.

## FAQ

### Is a Kalman filter better than a moving average?

Different rather than better. With constant settings it collapses to an exponential average; its advantage appears when the adaptive gain genuinely reflects changing noise, which depends on how well the variances are chosen. A mis-specified filter can lag or overshoot more than a plain moving average, and no filter eliminates lag at real turning points.

### Does a Kalman filter repaint?

The standard filter does not: it is causal, using only current and past observations, so printed values stay put. The related Kalman smoother runs a second, backward pass over the sample and does revise history, so tools built on smoothing rather than filtering will redraw. Check which variant an implementation uses (repaint-safe engineering).

### What do process noise and measurement noise control?

Their ratio sets responsiveness. Raising process noise, or lowering measurement noise, tells the filter the true level moves a lot relative to observation noise, so the gain rises and the line tracks price closely. The opposite produces heavier smoothing and more lag. Many charting implementations fold the two into one 'smoothness' input for exactly this reason.

## Implementations in the Library

- Kalman Filter (LuxAlgo): https://www.luxalgo.com/library/indicator/kalman-filter/

## Related concepts

- Linear Regression: https://www.luxalgo.com/library/concept/linear-regression/
- Polynomial Regression: https://www.luxalgo.com/library/concept/polynomial-regression/
- Quantile Regression: https://www.luxalgo.com/library/concept/quantile-regression/
- Hodrick-Prescott Filter: https://www.luxalgo.com/library/concept/hodrick-prescott-filter/
- Wavelet Decomposition: https://www.luxalgo.com/library/concept/wavelet-decomposition/
- FFT/spectral Analysis: https://www.luxalgo.com/library/concept/fft-spectral-analysis/
- Maximum-entropy Spectrum: https://www.luxalgo.com/library/concept/maximum-entropy-spectrum/
- Hilbert Transform: https://www.luxalgo.com/library/concept/hilbert-transform/
- Exponential Smoothing Forecasts: https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/
- LOESS Smoothing: https://www.luxalgo.com/library/concept/loess-smoothing/

---

Source: https://www.luxalgo.com/library/concept/kalman-filter/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/