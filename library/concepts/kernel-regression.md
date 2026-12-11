# Kernel Regression

Also known as: Nadaraya-Watson estimator.
A Machine Learning concept (Learned models) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Kernel Regression?

Kernel regression is a nonparametric way to draw a smooth curve through noisy data. Instead of assuming a functional form, it estimates the value at each point as a weighted average of nearby observations, with weights supplied by a kernel: a function that is largest at zero distance and decays as observations sit farther away. The classic form is the Nadaraya-Watson estimator, which divides the kernel-weighted sum of observed values by the sum of the kernel weights. On charts the distance is measured in bars, the kernel is commonly Gaussian or rational quadratic, and a bandwidth parameter sets how fast weight decays: small bandwidth hugs price, large bandwidth smooths and flattens.

Traders read the fitted curve as an estimate of the underlying path of price, often wrapped in an envelope built by adding and subtracting a multiple of a deviation measure such as the mean absolute error of the fit. The decisive implementation detail is causality. The textbook estimator is two-sided: each point is estimated using bars on both sides, so every new bar re-weights the window and redraws recent history, making the historical line look far better than anything achievable live. One-sided variants weight only past bars; they do not repaint, and they behave like a [weighted moving average](https://www.luxalgo.com/library/concept/wma/) with kernel-shaped weights, at the cost of lag.

## How to calculate the Nadaraya-Watson estimator

At each bar where the fit is evaluated, the estimate is a normalized, kernel-weighted average of the window.

1. Choose a kernel (Gaussian and rational quadratic are common) and a bandwidth controlling how quickly weight decays with distance in bars.
2. For the evaluation bar, weight every bar in the window by applying the kernel to the gap between that bar's index and the evaluation index.
3. Multiply each bar's price by its weight, sum the products, and divide by the sum of the weights; that ratio is the estimate.
4. Repeat across the chart. Weighting bars on both sides yields the smooth two-sided fit that repaints; restricting weights to past bars yields the causal, tradable version.

## How it's calculated

Kernel regression (the Nadaraya-Watson estimator) estimates a smooth curve as a locally weighted average, with weights that fall off with distance according to a kernel function.

```
m_hat(x) = Σ K((x - x_i) / h) × y_i / Σ K((x - x_i) / h), both sums over i = 1 to N
Causal form on bars: y_hat_t = Σ K(i / h) × C_(t-i) / Σ K(i / h), both sums over i = 0 to N-1
Gaussian kernel: K(u) = exp(-(u^2) / 2)
Epanechnikov kernel: K(u) = max(0, 0.75 × (1 - u^2))
Rational quadratic kernel: K(u) = (1 + u^2 / (2 × a))^(-a)

  m_hat(x): estimated value at evaluation point x
  x: evaluation point (a bar position on charts)
  x_i: position of observation i
  y_i: value of observation i (price)
  N: number of observations in the lookback window
  y_hat_t: smoothed estimate at bar t
  C_(t-i): source value i bars back (default close)
  i: observation index / bar offset
  K(u): kernel weighting function, largest at u = 0
  u: scaled distance passed to the kernel
  h: bandwidth controlling smoothness (larger is smoother; commonly 8 in charting implementations)
  a: rational quadratic shape parameter (kernel approaches the Gaussian as a grows)
  exp(): the exponential function
  t: bar index
```

The textbook estimator weights observations on both sides of each point, so interior values change as new bars arrive (a repainting form); the causal form uses only past bars and does not repaint.

Bandwidth h drives the result far more than the kernel choice.

Constant factors in the kernel cancel between numerator and denominator, which is why unnormalized kernels are used.

## How traders use it

- As a trend estimate: the curve's slope and slope changes are read as direction and turning signals, with the caveat that two-sided fits only confirm turns at the live edge after the fact.
- As envelopes: the fit plus and minus a multiple of its typical error forms a channel, the kernel analog of an [MA envelope](https://www.luxalgo.com/library/concept/ma-envelope/); band touches are treated as stretched prices for mean-reversion setups.
- As a denoised input: swing detection, crossovers, or divergence checks run on the smoothed series instead of raw price to cut whipsaw, accepting the added lag.
- As a hindsight check: comparing causal and two-sided versions of the same fit shows how much of the visual quality is retrospective; repaint-safe engineering treats only the causal series as tradable.

## Kernel Regression vs other smoothers

- **LOESS Smoothing** (https://www.luxalgo.com/library/concept/loess-smoothing/): LOESS fits a small local polynomial (a line or parabola) inside each window, so it tracks curvature better near turns; Nadaraya-Watson fits a locally constant weighted mean. Both are typically computed two-sided.
- **Gaussian Process Regression** (https://www.luxalgo.com/library/concept/gaussian-process-regression/): GPR is a Bayesian model in which the kernel defines a covariance structure, returning a posterior mean plus an uncertainty band; kernel regression returns a point estimate with no probabilistic error model.
- **Gaussian Filter** (https://www.luxalgo.com/library/concept/gaussian-filter/): A Gaussian filter is a causal linear filter with fixed Gaussian-shaped coefficients applied to past bars only; the common charting form of kernel regression normalizes its weights over the window and looks both directions, which is why it appears smoother in hindsight.

## FAQ

### Does Nadaraya-Watson kernel regression repaint?

The standard two-sided version does. Each estimate uses bars on both sides, so new data re-weights the window and shifts recent values of the curve; signals read from the historical line were not available in real time. Causal variants weight only past bars and do not repaint, but they lag like any moving average. Always confirm which form an implementation uses.

### What does the bandwidth parameter control in kernel regression?

How quickly kernel weights decay with distance, which sets the smoothness of the fit. A small bandwidth concentrates weight on the nearest bars, so the curve tracks price closely but stays noisy; a large bandwidth spreads weight widely, giving a smoother, flatter, slower curve. There is no correct value: it trades responsiveness against noise, much like a moving-average length.

### Is kernel regression better than a moving average?

It is a generalization rather than a rival. A trailing [SMA](https://www.luxalgo.com/library/concept/sma/) is one-sided kernel regression with a flat, rectangular kernel, so kernel weighting mainly reshapes the smoothing. Two-sided charting versions look dramatically better than moving averages, but that edge is hindsight, not foresight. Compared causally, the difference is a modest change in weight shape, not a different class of tool.

## Implementations in the Library

- Nadaraya-Watson Smoothers (LuxAlgo): https://www.luxalgo.com/library/indicator/nadaraya-watson-smoothers/
- Nadaraya-Watson Envelope (LuxAlgo): https://www.luxalgo.com/library/indicator/nadaraya-watson-envelope/
- Machine Learning: Gaussian Process Regression (LuxAlgo): https://www.luxalgo.com/library/indicator/machine-learning-gaussian-process-regression/
- Machine Learning: Anchored Gaussian Process Regression (LuxAlgo): https://www.luxalgo.com/library/indicator/machine-learning-anchored-gaussian-process-regression/

## Related concepts

- Gaussian Process Regression: https://www.luxalgo.com/library/concept/gaussian-process-regression/
- Kernel Density Estimation: https://www.luxalgo.com/library/concept/kernel-density-estimation/
- Support Vector Machines: https://www.luxalgo.com/library/concept/support-vector-machines/
- Decision Trees: https://www.luxalgo.com/library/concept/decision-trees/
- Gradient Boosting: https://www.luxalgo.com/library/concept/gradient-boosting/
- Random Forest: https://www.luxalgo.com/library/concept/random-forest/
- Neural Networks: https://www.luxalgo.com/library/concept/neural-networks/
- LSTM / Recurrent Networks: https://www.luxalgo.com/library/concept/lstm-recurrent-networks/
- Bayesian Classifiers: https://www.luxalgo.com/library/concept/bayesian-classifiers/
- Self-organizing Maps: https://www.luxalgo.com/library/concept/self-organizing-maps/

---

Source: https://www.luxalgo.com/library/concept/kernel-regression/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/