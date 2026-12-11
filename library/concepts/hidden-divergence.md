# Hidden Divergence

A Momentum & Oscillators concept (Oscillator grammar (cross-cutting)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Hidden Divergence?

Hidden divergence is a swing-to-swing disagreement between price and an oscillator in which the oscillator, not price, makes the more extreme print. In an uptrend, price sets a higher low while [RSI](https://www.luxalgo.com/library/concept/rsi/) or another momentum gauge sets a lower low: hidden bullish divergence. In a downtrend, price sets a lower high while the oscillator sets a higher high: hidden bearish divergence. Where [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) warns of a possible reversal, hidden divergence argues for continuation.

The logic is a momentum reset inside intact structure. The pullback was sharp enough to drive the oscillator below its prior swing low, yet price still defended a higher low, so the trend absorbed the counter-pressure without breaking. Because the signal points with the prevailing trend, it is treated as a continuation setup. Some sources call it reverse or continuation divergence; the geometry is agreed on, while preferred oscillators and swing definitions vary by author.

It matters because it completes the divergence grammar: regular divergence hunts turns, hidden divergence times [pullback](https://www.luxalgo.com/library/concept/pullback/) entries, and confusing the two produces countertrend trades at the worst spots. Its failure modes are equally predictable: without an established trend there is nothing to continue, and swing points only exist once confirmed, so the pattern counts only after both pivots are fixed.

## How to identify hidden divergence

The pattern is defined on confirmed swing points, compared like-for-like between price and the oscillator.

1. Establish the trend first, from structure (higher highs and higher lows, or their inverse) or a [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/). Hidden divergence is only defined when there is a trend to continue.
2. Mark two consecutive confirmed swing lows in an uptrend (swing highs in a downtrend) on price, and read the oscillator's values at those same swings.
3. Check the geometry: hidden bullish needs a higher low in price against a lower low on the oscillator; hidden bearish needs a lower high in price against a higher high on the oscillator.
4. Act only after the second pivot confirms. A [swing high/low](https://www.luxalgo.com/library/concept/swing-high-low/) is confirmed only once a set number of bars have printed on each side of it without exceeding it, and divergence lines drawn to unconfirmed pivots repaint.

## How traders use it

- As a pullback-entry timer: in an uptrend, hidden bullish divergence printing as price retraces into support argues the correction is ending, often stacked with a [fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/) or moving-average zone for confluence.
- As a trend-alignment filter: divergence detectors typically fire both types, and taking only the hidden signals that point with the higher-timeframe trend screens out countertrend temptation.
- As a structure anchor: pairing the oscillator geometry with the actual higher low gives the trade a falsifiable premise, since the continuation idea is wrong if that low breaks.
- As one input in divergence scoring: alongside regular divergence and [volume divergence](https://www.luxalgo.com/library/concept/volume-divergence/), hidden divergence contributes to composite evidence rather than acting as a standalone trigger.

## Hidden Divergence vs other divergences

- **Regular Bullish/bearish Divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): In regular divergence price makes the more extreme swing (a new high or low) that the oscillator refuses to confirm, arguing for reversal. Hidden divergence mirrors it: the oscillator makes the extreme, price does not, and the argument is continuation.
- **Divergence Variants & Confirmation** (https://www.luxalgo.com/library/concept/divergence-variants-and-confirmation/): That page covers the taxonomy around both types: strength classes, multi-swing variants, and the confirmation rules (pivot completion, trigger conditions) that determine when any divergence is treated as tradeable.
- **Smart Money Technique Divergence** (https://www.luxalgo.com/library/concept/smart-money-technique-divergence/): SMT divergence compares two correlated instruments, where one makes a new extreme and the other refuses, rather than comparing price against an oscillator. Same word, different axis of comparison.
- **Volume Divergence** (https://www.luxalgo.com/library/concept/volume-divergence/): Volume divergence compares price swings against volume or a volume-derived line, asking whether participation confirms the move. Hidden divergence is strictly a momentum-versus-price geometry with a continuation read.

## FAQ

### What is the difference between hidden and regular divergence?

Which side makes the extreme, and what that implies. Regular: price prints a new swing extreme the oscillator does not confirm, warning of a possible reversal. Hidden: the oscillator prints the extreme while price holds a tighter swing, arguing the prevailing trend resumes. Regular is hunted near trend ends, hidden at pullbacks within trends.

### Is hidden bullish divergence a buy signal on its own?

No. It is evidence that a pullback within an uptrend may be ending, and it fails routinely when the trend is weaker than it looked or the market was actually ranging. Many workflows require an established trend, a confirmed second pivot, and a separate trigger such as a structure break or level reclaim before entering.

### Which indicators show hidden divergence?

Any oscillator with identifiable swings: RSI and the stochastic oscillator are the common choices, and MACD (or its histogram), CCI, and volume-based lines are also used. The geometry is identical in every case; what changes is how smooth the oscillator's swings are, and therefore how often the pattern appears and how noisy it is.

### Why is it called hidden divergence?

The usual explanation is visibility. Regular divergence is easy to spot because price makes a fresh extreme that draws the eye, while the hidden variant places the extreme on the oscillator during an ordinary-looking pullback, so traders scanning price alone miss it. The name spread through trader usage rather than from one canonical source.

### Does hidden divergence work in ranging markets?

Poorly, by definition. The premise is a trend whose pullback is ending; in a range there is no prevailing direction to continue, and oscillator swings routinely out-travel price swings near range boundaries, printing the geometry without the meaning. Classify the regime first, then look for the pattern within it.

## Implementations in the Library

- Hidden Divergence (LuxAlgo): https://www.luxalgo.com/library/indicator/hidden-divergence/

## Related concepts

- Regular Bullish/bearish Divergence: https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/
- Overbought/oversold: https://www.luxalgo.com/library/concept/overbought-oversold/
- Divergence Variants & Confirmation: https://www.luxalgo.com/library/concept/divergence-variants-and-confirmation/
- Oscillator Swing Failure: https://www.luxalgo.com/library/concept/oscillator-swing-failure/
- Embedded Readings: https://www.luxalgo.com/library/concept/embedded-readings/
- Oscillator of Oscillator: https://www.luxalgo.com/library/concept/oscillator-of-oscillator/
- Momentum Expansion vs Contraction: https://www.luxalgo.com/library/concept/momentum-expansion-vs-contraction/
- Centerline Regime: https://www.luxalgo.com/library/concept/centerline-regime/
- Momentum Thrust: https://www.luxalgo.com/library/concept/momentum-thrust/

---

Source: https://www.luxalgo.com/library/concept/hidden-divergence/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/