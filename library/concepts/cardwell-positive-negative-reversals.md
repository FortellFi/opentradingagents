# Cardwell Positive/negative Reversals

A Momentum & Oscillators concept (RSI family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Cardwell positive and negative reversals?

Positive and negative reversals are [RSI](https://www.luxalgo.com/library/concept/rsi/) patterns described by Andrew Cardwell, an analyst known for reinterpreting RSI as a trend tool rather than a reversal tool. A positive reversal occurs when RSI makes a lower low while price makes a higher low: momentum looks weaker, yet price holds firmer, and Cardwell reads that as bullish continuation. A negative reversal is the mirror: RSI makes a higher high while price makes a lower high, which he reads as bearish continuation.

The insight is that these patterns are the logical opposite of classic [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/). In a regular bearish divergence, price out-performs momentum at a high and the analyst expects reversal. In a negative reversal, momentum out-performs price at a high, and the expectation is that the prevailing downtrend resumes. Cardwell argued that reversals are with-trend signals: positive reversals appear in uptrends, negative reversals in downtrends, and their presence helps confirm which regime the market is in, complementing his shifted-range observations covered under [RSI range rules](https://www.luxalgo.com/library/concept/rsi-range-rules/).

Cardwell also attached a price-projection technique to the patterns: measure the price distance traveled during the segment where RSI made its counter-intuitive swing, and project that distance from the breakout point to estimate a minimum objective. Traders care about the whole package because it turns RSI from a fade tool into a trend-following tool with built-in targets, a genuinely different reading of the same indicator most people use for extremes.

## How to identify positive and negative reversals

Both patterns compare two successive swing points on price and on RSI. The positive reversal is described; invert for the negative.

1. Mark two successive swing lows on price during an uptrend or suspected uptrend.
2. Require price to print a higher low at the second swing.
3. Require RSI to print a lower low at the corresponding swing, typically from the mid-range rather than from a deep oversold extreme.
4. Read the combination as bullish: sellers pushed momentum lower but could not push price to a new low.
5. For a target, measure the price rise from the first RSI low's price to the intervening swing high, and project that amount above the second higher low.

## How traders use it

- As trend confirmation: repeated positive reversals mark healthy uptrends, and their appearance argues for buying pullbacks rather than fading strength.
- As a counterweight to divergence signals: when a chart shows both a divergence and a reversal pattern at different swings, Cardwell practitioners weight the reversal, on the argument that reversals side with the trend.
- For price objectives: the measured projection gives a minimum target, which some traders use for scaling out or validating whether a trade offers enough range to be worth taking.
- As a regime cue alongside RSI range analysis: positive reversals plus RSI ranges holding above roughly 40 reinforce a bull-regime read; negative reversals plus capped rallies reinforce a bear regime.
- With realistic limits: swing selection is discretionary, the patterns are only meaningful relative to a correctly identified trend, and no public, rigorous statistics validate the projection technique.

## Cardwell reversals vs. divergence concepts

- **Hidden divergence** (https://www.luxalgo.com/library/concept/hidden-divergence/): Hidden divergence describes the same geometric configurations (price higher low with oscillator lower low, and the bearish mirror) under a different name and framing. Cardwell's treatment adds the with-trend interpretation and the price-projection method.
- **Regular divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): Regular divergence has price making the more extreme swing and anticipates reversal. Cardwell reversals have the oscillator making the more extreme swing and anticipate continuation. They are opposite configurations with opposite implications.
- **RSI failure swing** (https://www.luxalgo.com/library/concept/rsi-failure-swing/): A failure swing is defined on RSI alone, without reference to price swings, and signals reversal. Cardwell reversals require comparing RSI swings against price swings and signal continuation.

## FAQ

### Are Cardwell reversals the same thing as hidden divergence?

The geometry is the same, and many platforms label these setups hidden divergence. Cardwell's contribution is the continuation interpretation, the trend-regime context, and the measured price projection attached to the pattern.

### Why is a lower RSI low bullish in a positive reversal?

Because price refused to confirm it. Momentum weakened more than price did, which suggests the pullback was driven by momentum mechanics rather than genuine supply, and the prevailing uptrend is favored to resume.

### Do the patterns require overbought or oversold readings?

No. Reversals typically form in the middle of the RSI range. Deeply oversold or overbought territory is more associated with regular divergences and regime extremes.

### How reliable is the price projection?

It is a heuristic, not a verified estimator. Treat the projection as a minimum objective for planning purposes and manage the trade on structure; there is no rigorous public evidence for its accuracy.

## Implementations in the Library

- Cardwell Positive/negative Reversals (LuxAlgo): https://www.luxalgo.com/library/indicator/cardwell-positive-negative-reversals/

## Related concepts

- RSI: https://www.luxalgo.com/library/concept/rsi/
- Adaptive/dynamic RSI: https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/
- Stochastic RSI: https://www.luxalgo.com/library/concept/stochastic-rsi/
- Connors RSI: https://www.luxalgo.com/library/concept/connors-rsi/
- RSI-2: https://www.luxalgo.com/library/concept/rsi-2/
- Laguerre RSI: https://www.luxalgo.com/library/concept/laguerre-rsi/
- RSI Bands: https://www.luxalgo.com/library/concept/rsi-bands/
- RSI of Other Sources: https://www.luxalgo.com/library/concept/rsi-of-other-sources/
- RSI Range Rules: https://www.luxalgo.com/library/concept/rsi-range-rules/
- RSI Failure Swing: https://www.luxalgo.com/library/concept/rsi-failure-swing/

---

Source: https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/