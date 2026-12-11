# S/R Zone

A Support/Resistance & Levels concept (Horizontal S/R) in the LuxAlgo Library, with 20 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an S/R Zone?

An S/R zone is [support](https://www.luxalgo.com/library/concept/support-level/) or [resistance](https://www.luxalgo.com/library/concept/resistance-level/) drawn as a band rather than a single line. Instead of claiming the market respects one exact price, the zone spans the area where prior reversals actually printed: the scatter of wicks, bodies, and closes around the [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/) that define the level. Price rarely turns at the same tick twice, and the zone is the honest admission of that.

Reversals scatter for structural reasons. Participants anchor to different references: some to wick extremes, some to candle bodies, some to [round numbers](https://www.luxalgo.com/library/concept/round-numbers/) sitting nearby, and different timeframes resolve the same turn at slightly different prices. A zone absorbs that dispersion. Its edges are commonly set from the extreme wick of the defining touches to the nearest cluster of bodies, and its width should scale with timeframe and volatility: wide enough to contain normal noise, narrow enough to still be actionable.

Zones matter because they set the geography of a trade: entries staged inside the band, stops placed beyond its far edge, targets trimmed ahead of the next zone over. They are also perishable. Each test consumes some of the resting interest that made the area react, so heavily revisited zones are commonly discounted ([level freshness and decay](https://www.luxalgo.com/library/concept/level-freshness-and-decay/)), and a decisive close through the band converts it into a [role reversal](https://www.luxalgo.com/library/concept/role-reversal/) candidate rather than a level worth defending.

## How to identify an S/R zone

Zones are drawn from price memory already on the chart: places where multiple reversals printed close together.

1. Mark the turning points. Find at least two swing reversals that printed in roughly the same area; independent touches from separate visits count for more than a single choppy episode.
2. Set the edges. A common convention runs the outer edge through the extreme wick of the touches and the inner edge through the nearest candle bodies, so the zone captures both the aggressive and conservative reads of the level.
3. Scale the width. Zones should widen with timeframe and volatility; many traders sanity-check width against ATR so the zone stays small relative to the moves they are trading, and treat anything wider as context rather than an entry area.
4. Maintain the map. On each revisit, record whether the zone produced a reaction or was traded through; archive zones that have been cleanly broken, or flip them to the opposite role and watch how price treats them from the other side.

## How traders use it

- As an entry area rather than an entry price: price may travel anywhere inside the band, so the trigger is a reaction at the zone (a rejection wick, an engulfing close) instead of the first touch of a line, which filters some [false breakouts](https://www.luxalgo.com/library/concept/false-breakout/) that pierce a single line by a few ticks.
- For stop placement: stops belong beyond the far edge of the zone plus a noise allowance, so a position survives ordinary wick traffic through the middle of the band instead of dying at the first probe.
- For breakout logic: the common breakout definition is a full-bodied close beyond the zone, not a wick through it, and the broken band then becomes the natural [retest](https://www.luxalgo.com/library/concept/retest/) area for continuation entries.
- As a confluence layer: a zone that stacks with other references (a round number, a high-volume shelf, a fib level) carries more weight, and scoring systems commonly weight zones by touch count, age, and freshness.

## S/R Zone vs related concepts

- **Support Level** (https://www.luxalgo.com/library/concept/support-level/): The single-line version: one precise price, easy to alert and backtest, brittle against wick noise. The zone trades that precision for tolerance; many traders keep a line inside the band for execution.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): Also bands, but constructed from the origin of an impulsive departure (a base) rather than from repeated touches, and conventionally strongest untested, whereas S/R zones are defined by their touch history.
- **Bullish/bearish Order Block** (https://www.luxalgo.com/library/concept/bullish-bearish-order-block/): The Smart Money Concepts cousin: a zone drawn from the last opposing candle before a displacement, with its own refinement and mitigation rules, rather than from clustered reversal prints.
- **Value Area** (https://www.luxalgo.com/library/concept/value-area/): A volume-derived band: the range holding roughly 70% of a period's traded volume. It describes where the market did business, not where it reversed, though the two often overlap.

## FAQ

### How wide should an S/R zone be?

There is no fixed rule. A common approach spans the extreme wick to the nearest candle bodies of the touches that define the zone, then sanity-checks the result against the timeframe and recent volatility. If the zone is wide relative to the size of your average trade, it is context for the bigger picture, not an entry area.

### Are S/R zones better than S/R lines?

They solve different problems. Zones tolerate the natural scatter of reversal prints and reduce false precision; lines give an exact reference for alerts, stops, and backtests. Many traders use both at once: the zone defines where to start paying attention, and a line inside it defines where to actually act.

### Do S/R zones always hold?

No. Zones fail routinely, and every test consumes some of the resting orders that made the area react in the first place. A zone marks where a reaction is more plausible than elsewhere, not where one is promised, which is why most plans pair zones with a confirmation trigger and a stop beyond the far edge.

### How many touches make an S/R zone valid?

Two reversals in the same area are usually taken as the minimum that defines a zone, and further touches make it more visible to other traders. Whether they make it stronger is contested: the classical reading says yes, while liquidity-based readings argue that repeated tests erode the level until it finally breaks.

### Should S/R zones be drawn from wicks or candle bodies?

Both conventions are in active use. Wicks capture the full extreme a reversal reached; bodies capture where trading actually settled. The common compromise uses both at once, outer edge at the wick extreme and inner edge at the bodies, so the disagreement between conventions simply becomes the width of the zone.

## Implementations in the Library

- Birdies (LuxAlgo): https://www.luxalgo.com/library/indicator/birdies/
- Predictive Channels (LuxAlgo): https://www.luxalgo.com/library/indicator/predictive-channels/
- Predictive Ranges (LuxAlgo): https://www.luxalgo.com/library/indicator/predictive-ranges/
- Volumetric Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-toolkit/
- Wave Consolidation (LuxAlgo): https://www.luxalgo.com/library/indicator/wave-consolidation/
- Support Resistance Classification (LuxAlgo): https://www.luxalgo.com/library/indicator/support-resistance-classification/
- Luminance Breakout Engine (LuxAlgo): https://www.luxalgo.com/library/indicator/luminance-breakout-engine/
- NFP Price Zones (LuxAlgo): https://www.luxalgo.com/library/indicator/nfp-price-zones/
- Peak Activity Range (LuxAlgo): https://www.luxalgo.com/library/indicator/peak-activity-range/
- Pivot Point Profile (LuxAlgo): https://www.luxalgo.com/library/indicator/pivot-point-profile/
- Range Intelligence Suite (LuxAlgo): https://www.luxalgo.com/library/indicator/range-intelligence-suite/
- Structural SVM Ranker (LuxAlgo): https://www.luxalgo.com/library/indicator/structural-svm-ranker/
- Support Resistance Classification (VR) (LuxAlgo): https://www.luxalgo.com/library/indicator/support-resistance-classification-vr/
- Candle Body Support/Resistance (LuxAlgo): https://www.luxalgo.com/library/indicator/candle-body-support-resistance/
- Support & Resistance Pro Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/support-resistance-pro-toolkit/
- 8am Road Map Zone (LuxAlgo): https://www.luxalgo.com/library/indicator/8am-road-map-zone/
- Support & Resistance Zones Strength Classifier (LuxAlgo): https://www.luxalgo.com/library/indicator/support-resistance-zones-strength-classifier/
- Support and Resistance Signals MTF (LuxAlgo): https://www.luxalgo.com/library/indicator/support-and-resistance-signals-mtf/
- Support and Resistance Levels with Breaks (LuxAlgo): https://www.luxalgo.com/library/indicator/support-and-resistance-levels-with-breaks/
- 10am Open Key Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/10am-open-key-levels/

## Related concepts

- Level Interaction Rules: https://www.luxalgo.com/library/concept/level-interaction-rules/
- Level Clustering Algorithms: https://www.luxalgo.com/library/concept/level-clustering-algorithms/
- Support Level: https://www.luxalgo.com/library/concept/support-level/
- Resistance Level: https://www.luxalgo.com/library/concept/resistance-level/
- Level Freshness & Decay: https://www.luxalgo.com/library/concept/level-freshness-and-decay/
- Round Numbers: https://www.luxalgo.com/library/concept/round-numbers/
- Role Reversal: https://www.luxalgo.com/library/concept/role-reversal/
- Malaysian SnR: https://www.luxalgo.com/library/concept/malaysian-snr/

---

Source: https://www.luxalgo.com/library/concept/s-r-zone/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/