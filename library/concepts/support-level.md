# Support Level

A Support/Resistance & Levels concept (Horizontal S/R) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Support Level?

A support level is a price where a market has repeatedly stopped falling and turned higher, drawn as a horizontal line beneath current price. The classical mechanism is resting demand: buyers who acted there before, or missed the first turn and want another chance, are assumed willing to act there again. Support is typically located at prior [swing lows](https://www.luxalgo.com/library/concept/swing-high-low/), consolidation floors, [round numbers](https://www.luxalgo.com/library/concept/round-numbers/), and widely watched [prior period extremes](https://www.luxalgo.com/library/concept/prior-period-levels/).

A level is really a behavior, not a price. Reversals rarely print twice at the same tick, so the line is an idealization of a scatter of lows, and many traders widen it into an [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/) or keep a body-based line inside a wick-based band. The common reading says more touches, heavier volume at the touches, and greater age strengthen support; the liquidity-based counterargument says every test consumes the demand that made it hold, so the count cuts both ways.

Support organizes decisions on both sides of the market. Bulls stage entries at or just above it and hide stops beneath it; breakout traders watch for a decisive close below, after which the level becomes candidate [resistance](https://www.luxalgo.com/library/concept/resistance-level/) under the [role reversal](https://www.luxalgo.com/library/concept/role-reversal/) convention. It matters because so many participants key off the same line, and it fails for the same reason: the stops clustered under obvious support are themselves a target for [liquidity sweeps](https://www.luxalgo.com/library/concept/liquidity-sweep/), so holding is never guaranteed.

## How to identify a support level

Support is read from prior lows and the behavior around them rather than computed from a formula.

1. Collect the swing lows. Mark the points where price fell, reversed, and left visible rejection: long lower wicks or strong closes off the low.
2. Find agreement. A level needs at least two reversals near the same price; run the line through the cluster, using bodies for a conservative read or wick extremes for the full reach of the reaction.
3. Check what else lives there. A round number, a prior consolidation floor, a high-volume shelf, or a higher-timeframe low at the same price all increase how many participants are watching the level.
4. Judge it by the next test. A bounce keeps it alive; a decisive close below breaks the map; a wick through that recovers is a false break. Update the level's status instead of defending it.

## How traders use it

- For long entries: buying pullbacks into support, either with resting limit orders at the level or after a confirming reaction, a choice that trades fill quality against evidence.
- For risk placement: protective stops sit below support with an allowance for noise, often sized from recent volatility or the structure beneath, because stops set exactly at the level live inside ordinary wick traffic.
- For breakdown trades: a decisive close below support is a common short trigger or long exit, with the caveat that [false breakouts](https://www.luxalgo.com/library/concept/false-breakout/) beneath obvious support happen often enough that many traders wait for the level to be retested from below.
- For building the map: support levels layered with other references become the skeleton of a plan, defining where longs make sense, where they are wrong, and where the next decision point waits.

## Support Level vs related concepts

- **Resistance Level** (https://www.luxalgo.com/library/concept/resistance-level/): The mirror image above price, where selling has repeatedly capped advances. The two swap roles when broken, which is the role-reversal convention.
- **S/R Zone** (https://www.luxalgo.com/library/concept/s-r-zone/): The band version. A line claims one price; a zone spans the scatter of actual reversal prints. Same logic, different tolerance for noise.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): Origin-based rather than touch-based: drawn from the base before an impulsive departure and considered strongest untested, whereas classical support is validated by its touch history.
- **Trendline** (https://www.luxalgo.com/library/concept/trendline/): Diagonal support rising under successive higher lows. Its price changes every bar, and both its drawing conventions and its break semantics differ from a horizontal level's.

## FAQ

### How many touches confirm a support level?

Two reversals near the same price are the usual minimum, and a third is widely read as confirmation. Whether further touches strengthen or weaken the level is contested: the classical view says stronger, while the liquidity view says each test consumes demand until the level finally gives way. Recency and the quality of each reaction matter as much as the raw count.

### What happens when a support level breaks?

Stops resting beneath the level trigger, longs exit, and the move can accelerate before new buyers appear. Under the role-reversal convention the broken level becomes candidate resistance, and a retest from below is a common short entry. Not every break follows through: some are wicks that recover immediately and trap the sellers instead.

### Should I buy exactly at support?

A resting limit at the level gets the best price but takes every failure, including clean breakdowns. Waiting for confirmation, such as a rejection candle or a reclaimed low, filters some losers at the cost of worse fills and missed trades. Both approaches are defensible; either way the stop must assume the level can fail, because it can.

### Is support stronger on higher timeframes?

Higher-timeframe support is generally treated as more significant because it is visible to more participants and was built from more volume, so weekly levels tend to produce larger reactions than five-minute levels. Stronger does not mean safe: major levels break too, and when they do, the resolution tends to be proportionally larger.

### How do I know if a support level is still valid?

Watch its recent behavior. A level that just produced a clean bounce is live; one ground down by repeated tests, or sliced through and reclaimed several times, has lost most of its information value. Many traders also retire levels once the context that created them, such as an old range, sits far behind the market.

## Implementations in the Library

- Candle Body Support/Resistance (LuxAlgo): https://www.luxalgo.com/library/indicator/candle-body-support-resistance/
- NY Opens (LuxAlgo): https://www.luxalgo.com/library/indicator/ny-opens/

## Related concepts

- S/R Zone: https://www.luxalgo.com/library/concept/s-r-zone/
- Level Interaction Rules: https://www.luxalgo.com/library/concept/level-interaction-rules/
- Level Clustering Algorithms: https://www.luxalgo.com/library/concept/level-clustering-algorithms/
- Resistance Level: https://www.luxalgo.com/library/concept/resistance-level/
- Level Freshness & Decay: https://www.luxalgo.com/library/concept/level-freshness-and-decay/
- Round Numbers: https://www.luxalgo.com/library/concept/round-numbers/
- Role Reversal: https://www.luxalgo.com/library/concept/role-reversal/
- Malaysian SnR: https://www.luxalgo.com/library/concept/malaysian-snr/

---

Source: https://www.luxalgo.com/library/concept/support-level/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/