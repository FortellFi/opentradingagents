# Divergence Variants & Confirmation

Also known as: exaggerated, triple, confirmation rules.
A Momentum & Oscillators concept (Oscillator grammar (cross-cutting)) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Divergence Variants & Confirmation?

Beyond the two textbook cases, divergence comes in variants, and none of them is a trade without a confirmation rule. [Regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) (new price extreme, weaker oscillator extreme) and [hidden divergence](https://www.luxalgo.com/library/concept/hidden-divergence/) (weaker price extreme, stronger oscillator extreme) form the base grammar. Exaggerated divergence relaxes the price condition: a double top or double bottom at roughly equal extremes while the oscillator prints a clearly lower high or higher low. Triple, or multiple, divergence chains three or more swings with successively weaker oscillator readings, usually read as a longer, more mature momentum decay.

The vocabulary accreted through the oscillator literature rather than arriving from one author. Wilder's original [RSI](https://www.luxalgo.com/library/concept/rsi/) work discussed divergence and failure swings, [MACD](https://www.luxalgo.com/library/concept/macd/) practice built divergence reading into standard usage, and later teaching named the hidden and exaggerated variants and organized the confirmation rules. The taxonomy matters less than the shared mechanic: bounded or normalized oscillator arithmetic weakening while price pushes on, the arithmetic signature of a move running on fewer participants.

Confirmation is the other half of the topic. A divergence is a condition, not a signal: it only exists once the second oscillator pivot is confirmed, which always costs bars (the reason honest detectors flag it late; see repaint-safe engineering), and it is only acted on when price does something concrete, such as breaking the swing that built it, breaking a trendline, or closing decisively against the prior move. It also carries an invalidation rule: a fresh price extreme matched by a fresh oscillator extreme cancels the pattern.

Grading separates practitioners from pattern-spotters. A divergence's weight rises with the number of swings involved, the size of the oscillator's shortfall, the timeframe it prints on, and agreement across independent oscillators, a [stochastic](https://www.luxalgo.com/library/concept/stochastic-oscillator/) and an [ROC](https://www.luxalgo.com/library/concept/roc/) failing together mean more than either alone. Location adds the final multiplier: the same pattern at a tested level inside [overbought or oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) territory is a different proposition from one floating mid-range.

## How to identify divergence variants on a chart

Every variant is a comparison between confirmed price pivots and confirmed oscillator pivots; nothing counts until both legs of the comparison exist.

1. Confirm the pivots first: the price swing and the oscillator swing must both be complete by your pivot rule; lines drawn to a still-forming extreme are provisional by definition.
2. Classify the variant: new price extreme with weaker oscillator extreme is regular; weaker price extreme with stronger oscillator reading is hidden; equal price extremes with a weaker oscillator is exaggerated; three or more weakening swings is multiple divergence.
3. Check the oscillator's zone: patterns printing from [overbought or oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) territory carry the classic reading; mid-range wiggles are graded down.
4. Wait for the confirmation event: a break of the swing that built the pattern, a trendline break, or a decisive close against the prior move, per your written rule.
5. Define invalidation before entry: a fresh price extreme matched by a fresh oscillator extreme re-synchronizes the pair and cancels the pattern.
6. Grade what remains: swing count, oscillator displacement, timeframe, and cross-oscillator agreement decide position size, not whether a pattern technically exists.

## How traders use it

- As a grading system: scanners score divergences by variant, swing count, oscillator displacement, and timeframe instead of treating every instance as equal; a third-swing divergence on a higher timeframe is weighted differently from a first, marginal one.
- As an entry architecture: the divergence sets the bias, a confirmation event (structure break, centerline cross, strong close) provides the trigger, and the extreme that would re-synchronize price and oscillator defines invalidation.
- As a quality gate on automation: pivot-confirmed logic lags by design, so signals that appear exactly at the extreme are usually built on unconfirmed pivots and can repaint or vanish.
- As a cross-oscillator vote: requiring two independent constructions to diverge together, such as [RSI](https://www.luxalgo.com/library/concept/rsi/) alongside [MACD](https://www.luxalgo.com/library/concept/macd/) or a [volume-weighted MACD](https://www.luxalgo.com/library/concept/volume-weighted-macd/), filters the single-indicator artifacts that one formula's quirks produce.
- As trend-phase context: regular variants are treated as maturity warnings inside extended legs, while hidden divergence is used in the opposite phase, qualifying pullbacks within trends that are expected to continue.

## Variants vs the base divergence cases

- **Regular Bullish/bearish Divergence** (https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/): The reference case: price presses to a new extreme, the oscillator refuses to match it, and the pattern warns the move is thinning. Every variant is graded against this template, and it remains the version with the widest usage.
- **Hidden Divergence** (https://www.luxalgo.com/library/concept/hidden-divergence/): The continuation mirror: price holds a shallower extreme while the oscillator overshoots, read as strength being rebuilt inside a pullback. Same comparison machinery, opposite phase of the trend, and the same demand for price confirmation.
- **Overbought/oversold** (https://www.luxalgo.com/library/concept/overbought-oversold/): Zone readings grade a single oscillator value against fixed bands; divergence grades the relationship between successive swings of price and oscillator. Zones say stretched, divergence says weakening, and the classic setups look for both at once.

## FAQ

### What is exaggerated divergence?

It is the variant where price makes roughly equal extremes, a double top or double bottom, while the oscillator prints a clearly lower high or higher low. The momentum-decay logic matches regular divergence; only the price condition is relaxed from a new extreme to an equal one. Most practitioners grade it slightly weaker than regular divergence and demand the same price confirmation before acting.

### How do you confirm a divergence before trading it?

Two layers. First, the pattern must be complete: the second oscillator pivot has to be confirmed, which always costs a few bars. Second, price has to do something: break the swing that built the divergence, break a trendline, or close decisively against the prior move; oscillator centerline or signal-line crosses are common secondary checks. A new price extreme with a new oscillator extreme invalidates the count.

### What is triple divergence and is it stronger?

Triple (or multiple) divergence chains three or more price swings against successively weaker oscillator readings, describing a long momentum decay rather than a single failure. It is conventionally graded stronger because the condition is rarer and more mature, but the same honesty applies: strong trends can carry a market through several divergent swings, so confirmation and invalidation rules do not relax.

### Which oscillator works best for divergence analysis?

No single winner is demonstrable. RSI and MACD dominate practice through familiarity, stochastics behave well in ranges, and rate-of-change constructions make momentum decay explicit. Each formula produces its own artifacts, which is why agreement across two differently built oscillators is worth more than any one tool's signal, and why switching oscillators to find a divergence is a red flag.

### Why do divergences keep failing in strong trends?

Because bounded and normalized oscillators compress at extremes: a powerful trend saturates the calculation, prints a weaker second reading almost mechanically, and marches on. That is exactly why the topic pairs variants with confirmation, the pattern alone flags a condition that strong trends generate for free, and only price behavior distinguishes decay from saturation.

### Can divergence detection be automated without repainting?

Yes, if the detector only uses confirmed pivots and accepts the built-in lag. Repaint-safe logic waits until both the price and oscillator pivots are final by rule before drawing anything, so the signal appears bars after the extreme and stays put. Detectors that mark divergences at the live edge are drawing provisional pivots, and their history will not match what a live trader actually saw.

## Implementations in the Library

- Divergence Variants & Confirmation (LuxAlgo): https://www.luxalgo.com/library/indicator/divergence-variants-and-confirmation/

## Related concepts

- Regular Bullish/bearish Divergence: https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/
- Overbought/oversold: https://www.luxalgo.com/library/concept/overbought-oversold/
- Hidden Divergence: https://www.luxalgo.com/library/concept/hidden-divergence/
- Oscillator Swing Failure: https://www.luxalgo.com/library/concept/oscillator-swing-failure/
- Embedded Readings: https://www.luxalgo.com/library/concept/embedded-readings/
- Oscillator of Oscillator: https://www.luxalgo.com/library/concept/oscillator-of-oscillator/
- Momentum Expansion vs Contraction: https://www.luxalgo.com/library/concept/momentum-expansion-vs-contraction/
- Centerline Regime: https://www.luxalgo.com/library/concept/centerline-regime/
- Momentum Thrust: https://www.luxalgo.com/library/concept/momentum-thrust/

---

Source: https://www.luxalgo.com/library/concept/divergence-variants-and-confirmation/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/