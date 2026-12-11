# Confluence & Scoring Systems

Also known as: weighted voting, checklists/A+ grading, factor stacking, veto conditions, conflict resolution.
A Meta & Composition concept (Confluence & scoring) in the LuxAlgo Library, with 10 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Confluence & Scoring Systems?

Confluence is the agreement of multiple independent pieces of evidence at the same time and place: trend, momentum, a key level, and a volume signature all pointing the same way. A confluence or scoring system formalizes that idea, and traders know it under several names: factor stacking, weighted voting, checklist trading. Instead of one condition gating a trade, each factor contributes a vote or a weighted score, and the aggregate expresses how much of the evidence currently lines up.

Common architectures include equal-weight voting (how many of N conditions are true), weighted scoring (factors scaled by assumed importance), A+ grading (setups ranked by how many checklist criteria they meet), and veto conditions (a single disqualifier zeroes the setup regardless of score). [Composite oscillators](https://www.luxalgo.com/library/concept/composite-oscillators/) blend inputs into one plotted line and [ensemble voting](https://www.luxalgo.com/library/concept/ensemble-voting-of-signals/) aggregates model outputs; a scoring system does the same job one level up, at the rule layer. The binding design constraint is independence: five momentum oscillators agreeing is one measurement taken five ways, not five factors.

It matters because individual signals fail routinely, and requiring agreement trades frequency for selectivity. It also imposes discipline: the score is computed the same way on every setup, which blocks the habit of counting only the evidence that favors the trade you already want to take. A high score raises the evidence bar; it does not guarantee the outcome.

## How to calculate a confluence score

A workable scoring system can be built as a manual checklist or coded; the calculation is the same either way.

1. Choose factors that measure different dimensions: trend direction, momentum state, volatility regime, location relative to a level, volume behavior. Reject a candidate that mostly correlates with a factor already on the list.
2. Define each factor as a testable condition with a point value, for example +1 when price holds above a long-term moving average, and add weights only where you can defend them; equal weights are the robust default.
3. Set the action threshold and the vetoes: a minimum score to act (say 4 of 6) plus hard disqualifiers, such as a [scheduled macro event](https://www.luxalgo.com/library/concept/macro-event-days/), that stand you down at any score.
4. Validate the score itself: check [out of sample](https://www.luxalgo.com/library/concept/in-sample-out-of-sample-split/) that higher scores actually corresponded to better outcomes, and prune factors that add correlation without adding information.

## How traders use it

- As a trade filter: entries are only taken when the score clears a threshold, converting a stream of raw signals into a shorter list of higher-agreement candidates.
- As setup grading: A+, B, and C setups defined by criteria met, with position size scaled to grade rather than treating every signal identically.
- As veto logic: certain conditions (against the [higher-timeframe trend](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/), inside a news window, spread too wide) override any score, encoding the judgment that some negatives are not offset by positives.
- As conflict resolution: when trend and momentum disagree, the score makes the disagreement explicit and quantified, and a mixed reading becomes a defined stand-aside state instead of a coin flip.

## Confluence scoring vs. related concepts

- **Composite Oscillators** (https://www.luxalgo.com/library/concept/composite-oscillators/): A composite blends several inputs into one continuous indicator line you read on the chart. A scoring system aggregates discrete rule-level conditions into a decision framework; the output is a grade or count, not a plotted oscillator.
- **Ensemble Voting of Signals** (https://www.luxalgo.com/library/concept/ensemble-voting-of-signals/): Ensemble voting aggregates the outputs of multiple models or strategies, usually machine-built with data-driven weights. Confluence scoring is typically hand-designed from chart factors with discretionary weights; the underlying aggregation idea is the same.
- **MTF Alignment & Confluence Scoring** (https://www.luxalgo.com/library/concept/mtf-alignment-and-confluence-scoring/): MTF alignment scores one condition across several timeframes; general confluence scoring pools several different conditions at one time and place. Many systems combine both axes.

## FAQ

### How many factors should a confluence scoring system use?

There is no magic number; independence matters more than count. Three to five factors drawn from genuinely different dimensions (trend, momentum, volatility, location, volume) usually cover the evidence space. Adding a sixth factor that correlates with an existing one inflates the score's apparent confidence without adding information.

### Does more confluence mean a higher win rate?

Not automatically. Requiring more agreement cuts trade frequency, and it improves average quality only if the factors are independent and honestly chosen. Correlated factors can all be wrong together, so a stacked score can fail in bunches. Whether a given threshold actually helped is an empirical question to test, not an assumption.

### What is a veto condition in a scoring system?

A veto is a single disqualifying condition that overrides the score entirely: scheduled high-impact news, a position already open in a correlated market, or a setup against the higher-timeframe trend. It encodes the judgment that some risks are not compensated by other factors looking good, so no score can buy them back.

### Are weighted scores better than simple vote counts?

Weights add expressiveness and overfitting risk in equal measure. If the weights come from robust testing, they can help; if they come from intuition or a single backtest, an equal-weight vote count is usually the more durable choice, because it has nothing to mis-estimate when conditions change.

### What is the difference between confluence and confirmation?

Confluence is simultaneous: several independent factors agree right now, at this price. Confirmation is sequential: you wait for the next event, such as a close beyond a level, before acting. Many plans use both, scoring the setup's confluence first and then requiring a confirming trigger before entry.

## Implementations in the Library

- Signals & Overlays (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-signals-overlays/
- Oscillator Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-oscillator-matrix/
- Signal Forge (LuxAlgo): https://www.luxalgo.com/library/indicator/signal-forge/
- Market Sentiment Technicals (LuxAlgo): https://www.luxalgo.com/library/indicator/market-sentiment-technicals/
- Omni-Flow Consensus (LuxAlgo): https://www.luxalgo.com/library/indicator/omni-flow-consensus/
- LuxAlgo - Screener (S&O) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-screener-s-o/
- Christmas Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/christmas-toolkit/
- Backtester (OSC) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-backtester-osc/
- Backtester (PAC) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-backtester-pac/
- Backtester (S&O) (LuxAlgo): https://www.luxalgo.com/library/indicator/luxalgo-backtester-s-o/

## Related concepts

- Composite Oscillators: https://www.luxalgo.com/library/concept/composite-oscillators/

---

Source: https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/