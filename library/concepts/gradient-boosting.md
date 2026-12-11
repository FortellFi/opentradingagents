# Gradient Boosting

A Machine Learning concept (Learned models) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is gradient boosting?

Gradient boosting builds a strong model as a sum of many weak ones, usually shallow [decision trees](https://www.luxalgo.com/library/concept/decision-trees/), added one at a time. Each new tree is fitted to the errors of the ensemble so far: formally, to the negative gradient of the loss function with respect to the current predictions. A learning rate shrinks each tree's contribution so the model improves in small, correctable steps. Jerome Friedman formalized the general procedure around 2001, and modern implementations in the XGBoost and LightGBM style added regularization, histogram-based splitting, and speed that made boosted trees the default strong learner for tabular data.

Traders reach for boosting because trading features are exactly the kind of data it dominates: modest-sized tables of numeric inputs with nonlinear thresholds and interactions. Boosted models often beat [random forests](https://www.luxalgo.com/library/concept/random-forest/) in tuned benchmarks. The flip side is that the sequential error-chasing that gives boosting its power also makes it eager to chase noise, and financial labels are mostly noise. On market data the gap between a tuned boosted model and a forest is often smaller than the extra overfitting risk, so conservative settings, strong regularization, and strict train/validation discipline matter more here than in most applications.

## How it's calculated

The standard form builds the model stagewise, fitting each tree to the loss gradient of the current ensemble.

```
F_0(x) = argmin_c sum(L(y_i, c))
r_i = -dL(y_i, F_prev(x_i)) / dF_prev(x_i)
h_m = tree fitted to the pairs (x_i, r_i)
F_m(x) = F_prev(x) + eta * h_m(x)

  L: loss function (squared error for regression, log loss for classification)
  y_i: label for observation i
  F_m: ensemble prediction after m trees; F_prev is the ensemble before the current tree
  r_i: pseudo-residual, the negative gradient for observation i
  h_m: the m-th weak learner, typically a depth-limited tree
  eta: learning rate, commonly 0.01 to 0.1
  m: boosting round, up to a total M chosen by early stopping
```

XGBoost-style variants add second-order gradient information and explicit regularization terms on tree size and leaf weights.

Subsampling rows and columns per round (stochastic gradient boosting) is standard and further reduces overfitting.

## How traders use it

- Directional classification: engineered features feed a boosted classifier predicting the label defined by the prediction horizon, with early stopping on a chronologically later validation slice rather than a random one.
- Taming it for markets: practitioners lower depth (2 to 4), lower the learning rate, subsample rows and features, and stop early; default library settings are tuned for cleaner data than markets provide.
- Meta-labeling and filtering: a boosted model predicts whether an existing strategy's signal will succeed, letting the base strategy provide direction while the model gates participation.
- Reading feature importance cautiously: gain-based importances flatter high-cardinality features and split credit erratically among correlated inputs, so permutation importance on held-out data is the safer read.
- Calibrating outputs: boosted probability estimates are often distorted toward the middle, so checking a [probability calibration curve](https://www.luxalgo.com/library/concept/logistic-signal-calibration/) before sizing on the probabilities is standard practice.

## Gradient boosting vs. neighboring methods

- **Random Forest** (https://www.luxalgo.com/library/concept/random-forest/): A forest grows independent trees in parallel and averages them; boosting grows dependent trees sequentially. Boosting usually wins tuned benchmarks, while forests are harder to break with default settings, a real virtue on noisy data.
- **Decision Trees** (https://www.luxalgo.com/library/concept/decision-trees/): The single tree is the weak learner boosting is built from. Alone it is readable but unstable; boosted, hundreds of shallow trees form an accurate but opaque committee.
- **Neural Networks** (https://www.luxalgo.com/library/concept/neural-networks/): On modest tabular datasets boosted trees usually match or beat networks with far less tuning. Networks pull ahead on very large datasets or unstructured inputs like text and order-book sequences.

## FAQ

### Is XGBoost better than LightGBM for trading models?

They implement the same core idea with different engineering; LightGBM tends to train faster on large datasets, XGBoost is longest-established. On typical bar-level datasets the difference in results is usually smaller than the difference made by features, labels, and validation design.

### Why does my boosted model look great in backtest and fail live?

Boosting fits residuals aggressively, so any leakage, look-ahead in features, or random-split validation inflates backtest results more than it would for a simpler model. Regime drift then removes whatever fragile fit remained. Walk-forward evaluation and heavy regularization are the standard countermeasures.

### How many boosting rounds should I use?

Do not pick a number; use early stopping against a chronologically later validation set. With a low learning rate the optimal round count may be in the hundreds or thousands, and it varies by dataset.

### Can gradient boosting output usable probabilities?

With log loss it outputs probabilities, but they are frequently miscalibrated. Check them against realized frequencies and recalibrate on held-out data before letting them drive position size.

## Implementations in the Library

- Gradient Boosting (LuxAlgo): https://www.luxalgo.com/library/indicator/gradient-boosting/

## Related concepts

- Kernel Regression: https://www.luxalgo.com/library/concept/kernel-regression/
- Gaussian Process Regression: https://www.luxalgo.com/library/concept/gaussian-process-regression/
- Kernel Density Estimation: https://www.luxalgo.com/library/concept/kernel-density-estimation/
- Support Vector Machines: https://www.luxalgo.com/library/concept/support-vector-machines/
- Decision Trees: https://www.luxalgo.com/library/concept/decision-trees/
- Random Forest: https://www.luxalgo.com/library/concept/random-forest/
- Neural Networks: https://www.luxalgo.com/library/concept/neural-networks/
- LSTM / Recurrent Networks: https://www.luxalgo.com/library/concept/lstm-recurrent-networks/
- Bayesian Classifiers: https://www.luxalgo.com/library/concept/bayesian-classifiers/
- Self-organizing Maps: https://www.luxalgo.com/library/concept/self-organizing-maps/

---

Source: https://www.luxalgo.com/library/concept/gradient-boosting/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/