The **Structural SVM Ranker** puts a number on market structure. Every break of structure (BOS) and change of character (CHoCH) it detects from pivot highs and lows is scored 0–100 by a model inspired by linear support vector machines: relative volume against its 20-period average, RSI distance from the 50 midpoint, and the ATR-normalized distance price closed beyond the pivot are weighted, combined, and passed through a sigmoid. The score separates meaningful structural shifts from breaks that merely look the part.

## How to Trade the Structural SVM Ranker?

- **Solid BOS lines**: structure broke in the direction of the prevailing trend. Continuation candidates, more dependable with scores of roughly 60–70 and above.
- **Dashed CHoCH lines**: structure broke against the trend; a CHoCH scoring above 70 flags a reversal backed by volume and momentum.
- **Scores below 30**: weak participation. Treat the break as a possible false breakout or liquidity sweep rather than a signal.
- **Dashboard**: a real-time table summarizes recent structural breaks and their scores without inspecting each label.

As one of the [machine-learning tools](/library/family/machine-learning/) in the library, its role is filtering: rather than reacting to every BOS or CHoCH, you act where volume, momentum, and expansion agree.

## Structural SVM Ranker Settings

- **Pivot Lookback**: bars required to confirm a pivot; larger values map broader swings, smaller ones catch intraday shifts.
- **Show BOS / Show CHoCH**: listed in the settings, but BOS and CHoCH lines and labels are currently always drawn.
- **Relative Volume Weight / RSI Momentum Weight / Break Distance Weight**: how much each feature influences the final score.
- **ATR Length**: period of the ATR used to normalize break distance.
- **Dashboard / Position / Size**: the on-chart ranking table and its placement.

## Frequently Asked Questions

### Does a high score guarantee follow-through?

No. The score measures the quality of participation behind a break (volume, momentum, expansion), not certainty. It is a ranking filter meant to concentrate attention on the strongest setups alongside your own levels and risk plan.

### How is this different from a plain structure indicator?

A conventional tool such as [Market Structure CHoCH/BOS (Fractal)](/library/indicator/market-structure-choch-bos-fractal/) marks every qualifying break equally. This one adds a second dimension (how strong the break was) so two identical-looking labels can carry very different weight.

### How do I get access to the Structural SVM Ranker?

Access is free for everyone via the LuxAlgo Library, no subscription involved. Grab it from this page and pair it with your existing structure workflow. You can also copy the source code from this page and run it anywhere Pine Script® runs.