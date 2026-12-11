# VVIX

Also known as: VIX of VIX, volatility-of-volatility index.
A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the VVIX?

The VVIX is Cboe's volatility-of-volatility index. It applies a VIX-style calculation to options on the [VIX](https://www.luxalgo.com/library/concept/vix/) itself, producing a 30-day, option-implied measure of how violently the market expects volatility to move. Where the VIX prices expected swings in the S&P 500, the VVIX prices expected swings in the VIX.

Because VIX calls are a standard crash hedge, the VVIX largely tracks demand for tail protection. When investors bid aggressively for VIX upside, the [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) of those options rises and the VVIX climbs, sometimes before the VIX itself moves. A depressed VVIX signals cheap volatility convexity and, often, complacency.

Much of the index's history has been spent roughly in an 80 to 120 band, with spikes far above that during acute stress, including August 2015, February 2018, March 2020, and August 2024. VVIX spikes tend to be sharp and brief, since demand for volatility optionality is bursty and fades quickly once a shock passes.

## How to read the VVIX

The VVIX is a published index, so reading it well is mostly about context.

1. Compare the current level to its own multi-year range rather than fixed thresholds; the typical band drifts across regimes.
2. Watch divergences: a VVIX grinding higher while the VIX stays quiet suggests hedgers are paying up for crash protection under the surface.
3. Note spike behavior: an elevated reading that refuses to fade is more unusual, and more informative, than the spike itself.
4. Read it jointly with the VIX to gauge hedge cost: a high VVIX against a low VIX means optionality on a volatility spike is expensive relative to the calm tape.

## Why there's no indicator for this

The VVIX is computed from the prices of out-of-the-money VIX options across strikes and expirations, so its raw input is an options chain on a derivative index. None of that exists in the price and volume of any chartable symbol; a platform can only display the VVIX if its data feed licenses the index from Cboe. The nearest chart-native substitute, realized volatility of the VIX itself, is computable but answers a different question: it measures how much the VIX has moved, not what the options market is currently paying for future VIX movement. No indicator built on OHLCV data can close that gap.

## How traders use it

- As a fear gauge one derivative removed from equities: volatility traders watch it to judge whether the options market believes the current volatility regime is stable.
- As a hedging-cost dial: a high VVIX makes VIX calls and tail hedges expensive, pushing desks toward alternative structures, while a low VVIX makes convexity cheap to own.
- As an early-warning divergence: VVIX firming ahead of the VIX has preceded some stress episodes, though it also produces false positives and is treated as a nudge rather than a trigger.
- As regime confirmation alongside dealer-flow estimates like [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) and sentiment composites such as the [Fear & Greed Index](https://www.luxalgo.com/library/concept/fear-and-greed-index/) when judging whether a quiet tape is genuinely quiet.

## VVIX vs related volatility measures

- **VIX** (https://www.luxalgo.com/library/concept/vix/): The VIX tracks expected swings in equities; the VVIX tracks expected swings in the VIX itself. They usually spike together, but the VVIX can firm first when hedgers accumulate protection quietly.
- **Implied Volatility** (https://www.luxalgo.com/library/concept/implied-volatility/): Standard IV readings describe an asset's own options. The VVIX is implied volatility applied to volatility itself, making it a gauge of demand for convexity rather than direction.

## FAQ

### What does a high VVIX mean?

Options on the VIX are pricing large moves in volatility itself, usually because demand for crash hedges has surged. Tail protection is expensive and the market is braced for instability.

### What is the difference between the VIX and the VVIX?

The VIX measures expected 30-day S&P 500 volatility from SPX options; the VVIX measures expected 30-day volatility of the VIX from VIX options. One prices equity swings, the other prices swings in fear itself.

### Can the VVIX predict VIX spikes?

It sometimes firms first as hedgers position early, but the lead is unreliable and short. Most practitioners use it for context and hedge pricing rather than prediction.

### What is a normal VVIX level?

There is no official threshold. Much of its history has clustered roughly between 80 and 120, with crisis spikes well above 150, and the useful comparison is always against its own recent range.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/vvix/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/