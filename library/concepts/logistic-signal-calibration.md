# Logistic Signal Calibration

A Machine Learning concept (Features & pipeline) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Logistic Signal Calibration?

Logistic signal calibration is the use of logistic regression, or the logistic (sigmoid) function more generally, to turn indicator readings into a probability-style score between 0 and 1. Logistic regression models the log-odds of a binary outcome, such as price being higher after some number of bars, as a weighted sum of input features; the sigmoid maps that sum into the 0-to-1 range. Instead of a hard buy or sell flag, the output is graded: values near 1 read as confident bullish, near 0 as confident bearish, and near 0.5 as no edge.

Calibration is the stricter claim behind the score. A model is calibrated when its probabilities match observed frequencies: of all bars scored around 0.7, roughly 70 percent should resolve in the predicted direction. That property is fitted on historical data and decays as conditions drift, so the honest reading of a logistic score is ranked confidence, not a literal win probability. The weights themselves depend on feature engineering choices and on which label definition the model was trained against.

The model's virtues are fit for trading's constraints. Fitting is maximum likelihood, cheap enough for modest data and even for on-chart gradient updates; the learned weights are interpretable, each feature's coefficient reading directly as its log-odds contribution, so the model can be audited input by input; and regularization handles the correlated features that markets always supply, shrinking redundant weights instead of double-counting shared information. Calibration itself is checked with a reliability diagram, bucketing historical scores and comparing each bucket's predicted probability against its realized frequency, and repaired post-hoc when needed by refitting the score-to-probability map.

That post-hoc role is the concept's second job: logistic calibration is the standard repair for other models' scores. Platt scaling is nothing but a logistic regression fitted on another classifier's outputs, converting overconfident scores from naive [Bayesian classifiers](https://www.luxalgo.com/library/concept/bayesian-classifiers/) or margin-based models into honest probabilities, with isotonic fits as the nonparametric alternative. On-chart implementations span the range, from standalone logistic models over indicator features, through multi-feature versions, to hybrids where a logistic score gates a conventional regime tool, and the [online-learning](https://www.luxalgo.com/library/concept/online-incremental-learning/) variants update their weights bar by bar.

## How to identify logistic calibration in practice

A fitted weighted sum, a sigmoid, and a calibration check: each part is auditable.

1. Fix the label first: the binary outcome and horizon the score will predict, since every weight is relative to that choice.
2. Assemble and scale the features, with correlated inputs pruned or regularized rather than left to double-count.
3. Fit the weights by maximum likelihood under walk-forward discipline, so each period's model only saw its own past.
4. Check calibration out of sample: bucket the scores, compare predicted probability against realized frequency, and refit the mapping if the curve bows.
5. Deploy with an explicit consumption rule: a threshold for filtering, or a monotone sizing map, so the graded score does graded work.

## How traders use it

- As a signal filter: an underlying setup is taken only when the fitted probability clears a threshold above 0.5, so marginal signals are skipped.
- As a ranking and sizing input: higher scores get priority or larger allocations, while scores hovering near 0.5 are treated as stand-aside conditions.
- As a way to fuse features: several indicator readings are combined through learned weights into one score, a fitted alternative to hand-built [sigmoid transforms](https://www.luxalgo.com/library/concept/sigmoid-softmax-transforms/) or fixed-weight scoring.
- As the calibration layer for other models: Platt-style logistic fits map a classifier's raw scores onto honest probabilities, the standard repair for overconfident outputs before they feed sizing.
- In hybrid gates: a logistic score trained on regime features arbitrates when a conventional tool's signals are honored, the construction behind supertrend-plus-logistic style systems.

## Logistic calibration vs related learned scorers

- **Bayesian Classifiers** (https://www.luxalgo.com/library/concept/bayesian-classifiers/): Naive Bayes counts per-feature likelihoods under an independence assumption and pays with overconfident posteriors; logistic regression learns joint weights that absorb correlation, at the cost of needing optimization. The pairing is standard: Bayes for cheap ranking, logistic to calibrate it.
- **Neural Networks** (https://www.luxalgo.com/library/concept/neural-networks/): A logistic regression is a neural network with no hidden layer: the same sigmoid output over a weighted sum, minus the learned representation. That austerity is the point, fewer parameters, interpretable weights, harder to overfit, and on small trading datasets the austere model is often the better bet.
- **Sigmoid/Softmax Transforms** (https://www.luxalgo.com/library/concept/sigmoid-softmax-transforms/): The hand-set cousin: squashing an indicator through a sigmoid with chosen center and slope produces a score shaped like a probability without any fitting. Logistic calibration earns the probability interpretation by fitting weights to outcomes; the transform merely borrows the shape.

## FAQ

### What does a logistic regression score of 0.8 mean on a chart?

It means the fitted model assigns 80 percent probability to the labeled outcome, for example price closing higher within the prediction horizon, given current feature values. That figure reflects historical relationships in the training window. If conditions have shifted or the features are weak, the realized frequency can be far lower, so treat the score as relative confidence rather than a promised hit rate.

### Is a calibrated signal the same as an accurate signal?

No. Calibration means predicted probabilities match observed frequencies; accuracy means predictions are usually right. A model can be well calibrated yet weakly predictive, spending most of its time near 0.5 and honestly reporting that it has little edge. Both properties are measured on past data and neither is guaranteed to persist, which is why out-of-sample checks matter before trading a score.

### How is a logistic model fitted?

By maximum likelihood: the weights are chosen so the predicted probabilities make the observed outcomes most probable, solved by gradient methods since no closed form exists. Regularization terms are standard on market features, shrinking weights so correlated inputs share credit instead of inflating each other. The optimization is light enough for walk-forward refitting and even for incremental on-chart updates as new labeled bars arrive.

### What is Platt scaling?

The technique of fitting a logistic regression on another model's raw scores, with the realized outcomes as labels, so the score-to-probability mapping is learned rather than assumed. It is the standard post-hoc calibration for classifiers that rank well but report overconfident or distorted probabilities. Its nonparametric sibling fits a monotone step function instead, trading Platt's smooth parametric curve for flexibility when the distortion is irregular.

### How do you check whether a score is calibrated?

With a reliability diagram: bucket historical predictions by score, then plot each bucket's average predicted probability against its realized outcome frequency. A calibrated model tracks the diagonal; bowing above or below it exposes systematic over- or under-confidence. Scalar summaries like the Brier score compress the same comparison into one number. The check belongs on out-of-sample data, since in-sample calibration is nearly free and nearly meaningless.

### Can logistic models run directly on charts?

Yes, more practically than most learned models: the parameter count is tiny, prediction is one dot product and a sigmoid, and weights can update incrementally by gradient as each labeled bar completes. Platform implementations range from single-feature logistic curves to multi-feature regressions and logistic-gated hybrids. The on-chart constraint is the usual one, honest labels and causal features, since a leaking feature calibrates beautifully against a future it already saw.

## Implementations in the Library

- Logistic Signal Calibration (LuxAlgo): https://www.luxalgo.com/library/indicator/logistic-signal-calibration/

## Related concepts

- Online/incremental Learning: https://www.luxalgo.com/library/concept/online-incremental-learning/
- PCA: https://www.luxalgo.com/library/concept/pca/

---

Source: https://www.luxalgo.com/library/concept/logistic-signal-calibration/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/