# Outside Bar

A Chart & Candlestick Patterns reference entry (Single/multi-bar (western)) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is an Outside Bar?

An outside bar posts both a higher high and a lower low than the bar before it: its range fully engulfs the prior bar's range. Where the [inside bar](https://www.luxalgo.com/library/concept/inside-bar/) records contraction, the outside bar records expansion, an auction that traveled beyond both of the prior bar's extremes within a single period and ran any stops resting on each side. The bar is two-sided by construction, so the close carries the directional information: a close near the low after taking out the prior high reads as a bearish outside reversal, and the mirror reads bullish.

Location decides the reading. At the end of a swing, an outside bar that sweeps the prior [swing high or low](https://www.luxalgo.com/library/concept/swing-high-low/) and closes hard the other way is a classic reversal candidate; in the middle of a trend or range it is often just volatility, both sides probed and neither resolved. The pattern also anchors a modern vocabulary: in Rob Smith's 'Strat' framework the outside bar is the '3', broadening action, alongside '1' for inside bars and '2' for directional bars. However it is labeled, an outside bar with a mid-range close is ambiguous by nature, and most methods require the close, the level, or the next bar to commit before acting.

## How to identify an Outside Bar

The definition is mechanical; the meaning depends on the close and the location.

1. Verify engulfment of range: the bar's high must exceed the prior high and its low must undercut the prior low. Bodies are irrelevant at this step; the comparison is wick to wick.
2. Read the close: a close in the upper or lower portion of the bar gives a directional lean, while a mid-range close leaves the bar unresolved and better treated as expansion only.
3. Check the sequence on a lower timeframe if your model cares: which extreme broke first separates 'swept the lows then reversed' from 'broke out then failed', the same information a [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) spreads across two bars.
4. Grade the location: outside bars at swing extremes, session extremes, or major levels are decision candles; mid-range ones are usually noise with a wide range.

## How traders use it

- As a reversal signal at extremes: an outside bar that takes out a prior low and closes near its high is traded as a bullish outside reversal, with entries on the close or a break of the bar's high and the stop beyond the opposite end.
- As an order-flow read: the two-sided range means any resting stops on both sides were run, so when the close commits to one direction, sweep-based traders treat the bar as a completed [liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) plus displacement in one candle.
- As a scenario label: Strat-style methods tag the bar a 3 and trade the sequences it starts (3-1-2 combinations, for example), using the outside bar's extremes as the governing range.
- As a volatility flag: an outside bar is by construction a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/) relative to its neighbor, so systems treat it as range expansion and adjust stops and targets accordingly.

## Outside Bar vs similar patterns

- **Bullish/bearish Engulfing** (https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/): Candlestick engulfing compares real bodies: the second body must contain the first, usually with opposite colors. The outside bar compares full ranges and ignores body color. Many bars qualify as both, but a small-bodied outside bar with long wicks may engulf nothing body-wise.
- **Key Reversal** (https://www.luxalgo.com/library/concept/key-reversal/): A key reversal (definitions vary by author) typically requires a new extreme in the trend's direction plus a close back beyond the prior bar's close, without necessarily engulfing both extremes. An outside reversal is the stricter cousin: both extremes taken, then a committed close.
- **Two-bar Reversal** (https://www.luxalgo.com/library/concept/two-bar-reversal/): The two-bar reversal spreads the story across two candles: one directional bar, then a second that closes back through it. An outside reversal compresses probe and rejection into a single bar; drop to a lower timeframe and it usually resolves into that two-bar sequence.

## FAQ

### Is an outside bar bullish or bearish?

Neither by default. It is an expansion bar that traded through both of the prior bar's extremes, so the information is in the close and the location: a close near the high after undercutting the prior low leans bullish, the mirror leans bearish, and a mid-range close is genuinely ambiguous. Where it forms matters as much as its shape.

### What is a 3 bar in The Strat?

In Rob Smith's Strat notation, every bar is labeled by its relationship to the prior bar: 1 for an inside bar, 2 for a directional bar that breaks one side, and 3 for an outside bar that breaks both. The 3 marks broadening action, and Strat setups are built from these labeled sequences.

### How do you trade an outside bar?

Common approaches: at a swing extreme, trade in the direction of the close (a bullish or bearish outside reversal) with the stop beyond the opposite end of the bar; mid-trend, treat it as volatility and wait for the next bar to resolve. Both approaches accept that outside bars fail regularly, and the wide range argues for reduced size.

## Related concepts

- Two-bar Reversal: https://www.luxalgo.com/library/concept/two-bar-reversal/
- Three-bar Reversal: https://www.luxalgo.com/library/concept/three-bar-reversal/
- Pin Bar: https://www.luxalgo.com/library/concept/pin-bar/
- Inside Bar: https://www.luxalgo.com/library/concept/inside-bar/
- Engulfing Bar: https://www.luxalgo.com/library/concept/engulfing-bar/
- Exhaustion Bar: https://www.luxalgo.com/library/concept/exhaustion-bar/
- Hikkake: https://www.luxalgo.com/library/concept/hikkake/
- Classic Bar Setups: https://www.luxalgo.com/library/concept/classic-bar-setups/
- Wide-range Bar: https://www.luxalgo.com/library/concept/wide-range-bar/
- The Strat: https://www.luxalgo.com/library/concept/the-strat/

---

Source: https://www.luxalgo.com/library/concept/outside-bar/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/