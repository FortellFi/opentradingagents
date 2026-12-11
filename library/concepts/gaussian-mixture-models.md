# Gaussian Mixture Models

A Machine Learning concept (Regimes & clustering) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Gaussian Mixture Models?

A Gaussian mixture model (GMM) assumes the observed data were drawn from a blend of several normal distributions, each with its own mean, variance (covariance in higher dimensions), and mixture weight. Fitting the model, usually with the expectation-maximization (EM) algorithm, recovers those component parameters and, for every observation, the probability that it came from each component. That soft assignment is the defining feature: rather than declaring a bar a member of the second component outright, a GMM might report 70% odds it belongs to the quiet regime and 30% to the volatile one.

Mixture modeling is one of statistics' oldest ideas: Karl Pearson fit a two-component normal mixture by hand in 1894 to argue that a sample of crab measurements hid two distinct populations. The fitting workhorse arrived in 1977, when Dempster, Laird, and Rubin formalized the expectation-maximization algorithm, the machinery that lets a GMM converge to a fit without needing labeled training data.

In trading, the fitted components double as market regimes. Fit a mixture to features such as returns and volatility and the low-variance component reads as the calm regime, the high-variance component as the stressed one, with the model reporting how confidently the current bar sits in each. It is the probabilistic cousin of [K-means regime clustering](https://www.luxalgo.com/library/concept/k-means-regime-clustering/): where K-means draws hard boundaries around implicitly spherical groups, a GMM fits each component's shape and admits uncertainty. Unlike [Hidden Markov / Markov-switching regimes](https://www.luxalgo.com/library/concept/hidden-markov-markov-switching-regimes/), a plain GMM treats each observation independently, with no memory of which regime came last.

Getting value from a GMM is mostly a data question. Components are only as meaningful as the inputs chosen through feature engineering, and correlated features are often compressed with [PCA](https://www.luxalgo.com/library/concept/pca/) first so the mixture fits structure rather than redundancy. As a density model it is the parametric counterpart of [kernel density estimation](https://www.luxalgo.com/library/concept/kernel-density-estimation/), and its posterior probabilities are the currency [Bayesian classifiers](https://www.luxalgo.com/library/concept/bayesian-classifiers/) work in, so regime odds drop straight into probabilistic decision rules.

## How to identify GMM output on a chart

A mixture model has no candlestick shape of its own; it shows up through indicators that color bars or plot probabilities by regime.

1. Add a GMM-based tool such as AlphaNatt's Machine Learning Gaussian Mixture Model and look for regime-colored candles or background shading, sometimes with per-regime probability lines.
2. Check the settings for the number of components and the input features, most commonly returns and a volatility measure over a training window.
3. Read the probabilities, not just the colors: values near one mean confident assignment, while middling values mean the bar sits between regimes and labels may flip.
4. Expect flicker: a plain GMM has no memory, so labels can alternate bar to bar in transitional stretches unless the script smooths the probabilities.
5. Sanity-check the fit by eye: the high-variance component should coincide with visibly turbulent stretches; if not, the features or component count deserve a second look.

## How it's calculated

Models the distribution of a feature such as returns as a weighted sum of K Gaussian components and assigns each observation a probability of belonging to each component.

```
p(x) = Σ_(k=1..K) w_k × N(x | μ_k, σ_k^2)
N(x | μ_k, σ_k^2) = exp(-(x - μ_k)^2 / (2 × σ_k^2)) / (σ_k × sqrt(2 × π))
Constraints: w_k >= 0 and Σ_(k=1..K) w_k = 1
E-step: r_(i,k) = w_k × N(x_i | μ_k, σ_k^2) / Σ_(j=1..K) w_j × N(x_i | μ_j, σ_j^2)
M-step: w_k = (1 / n) × Σ_(i=1..n) r_(i,k)
M-step: μ_k = Σ_(i=1..n) r_(i,k) × x_i / Σ_(i=1..n) r_(i,k)
M-step: σ_k^2 = Σ_(i=1..n) r_(i,k) × (x_i - μ_k)^2 / Σ_(i=1..n) r_(i,k)
Iterate the E and M steps until the log-likelihood Σ_(i=1..n) ln(p(x_i)) converges

  x: value of the modeled feature (for example a return or normalized indicator reading)
  x_i: the i-th observation in the sample, i = 1..n
  n: number of observations
  K: number of Gaussian components (user-chosen, commonly 2 to 5)
  k: component index
  j: summation index over components in the E-step denominator
  p(x): mixture probability density at x
  N(x | μ_k, σ_k^2): Gaussian density with mean μ_k and variance σ_k^2
  μ_k: mean of component k
  σ_k^2: variance of component k
  w_k: mixing weight of component k (often written π_k)
  r_(i,k): responsibility, the probability that observation i belongs to component k
  π: the circle constant 3.14159...
  exp(), ln(), sqrt(): exponential, natural logarithm, and square root
```

Shown univariate; the multivariate form replaces μ_k and σ_k^2 with a mean vector and covariance matrix per component.

Fitting uses expectation-maximization from a random or k-means start and can converge to local optima; K is often selected with BIC or AIC.

In market use the fitted components are commonly read as regimes, such as quiet and volatile states.

## How traders use it

- As a regime classifier: fit two or three components to volatility and return features, label each bar with its highest-probability component, and gate strategy logic by regime (trend rules in the calm component, mean-reversion or stand-aside in the stressed one), a probabilistic take on volatility regime classification.
- As a distribution model: a mixture of normals reproduces the fat tails and skew that a single bell curve misses, so GMMs appear inside tools that estimate where returns actually concentrate instead of assuming normality.
- As a soft filter: because the output is a probability per regime, signal weight or position size can scale continuously with regime confidence rather than flipping at a hard threshold.
- As an anomaly flag: an observation with low likelihood under every component is unlike anything in the training window, a warning that current conditions may not match the fitted regimes.
- As a pipeline stage: regime probabilities become features or gates for downstream models, blended with other signals through [ensemble voting](https://www.luxalgo.com/library/concept/ensemble-voting-of-signals/), with the label definition and prediction horizon fixed before judging results.
- On a refit schedule: fits go stale as markets drift, so practical tools refit on a rolling window or update incrementally in the spirit of [online learning](https://www.luxalgo.com/library/concept/online-incremental-learning/), accepting that past labels can change with each refit.

## GMMs vs adjacent modeling approaches

- **K-means Regime Clustering** (https://www.luxalgo.com/library/concept/k-means-regime-clustering/): K-means makes hard assignments around implicitly equal, spherical groups; a GMM fits each component's own shape and weight and returns probabilities, at the price of more parameters to estimate.
- **Hidden Markov / Markov-switching Regimes** (https://www.luxalgo.com/library/concept/hidden-markov-markov-switching-regimes/): An HMM adds a transition matrix, so today's regime depends on yesterday's, giving persistent labels. A plain GMM scores every bar independently, simpler but prone to label flicker in choppy conditions.
- **Kernel Density Estimation** (https://www.luxalgo.com/library/concept/kernel-density-estimation/): KDE estimates the distribution nonparametrically with no components at all, flexible but yielding no regime labels. A GMM imposes a few normal components, buying interpretability and probabilities at the risk of choosing the wrong count.

## FAQ

### How is a Gaussian mixture model different from K-means clustering?

K-means assigns every point outright to its nearest centroid, which implicitly assumes equally weighted, spherical groups. A GMM fits each component's own spread and weight and returns membership probabilities instead of hard labels. K-means can be viewed as a limiting special case of a GMM, so the mixture is essentially the softer, shape-aware version, at the cost of more parameters to estimate.

### How many components should a GMM use for market regimes?

There is no universal answer. Two or three components (calm, stressed, sometimes crisis) are common starting points, and practitioners compare candidate counts with information criteria such as AIC or BIC. Adding components never worsens the in-sample fit, but the extra flexibility often models noise, so whatever count is chosen should be sanity-checked on data the model was not fit on.

### What does the expectation-maximization algorithm actually do?

EM alternates two steps. The expectation step takes the current parameters and computes, for every observation, the probability it came from each component; the maximization step re-estimates each component's mean, spread, and weight using those probabilities. Repeating the pair improves the likelihood until it stalls, sometimes at a local optimum, which is why fits are often restarted from several starting points.

### Are GMM regime labels stable in real time?

Only partly. Refitting on a rolling window can relabel past bars, component indexing can swap between fits, and bars near a boundary flip with small data changes. Robust implementations fix component identities by ordering them on variance, smooth the probabilities, and evaluate signals only on information available at the time.

### Do Gaussian mixture models predict where price is going?

Not by themselves. A GMM describes the distribution of recent observations and how confidently the present bar belongs to each regime; it contains no directional forecast. Any predictive use comes from the layer built on top, such as switching strategy rules by regime, and that layer is what needs testing.

## Implementations in the Library

- Gaussian Mixture Models (LuxAlgo): https://www.luxalgo.com/library/indicator/gaussian-mixture-models/

## Related concepts

- K-means Regime Clustering: https://www.luxalgo.com/library/concept/k-means-regime-clustering/
- Hidden Markov / Markov-switching Regimes: https://www.luxalgo.com/library/concept/hidden-markov-markov-switching-regimes/
- Spectral Clustering: https://www.luxalgo.com/library/concept/spectral-clustering/

---

Source: https://www.luxalgo.com/library/concept/gaussian-mixture-models/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/