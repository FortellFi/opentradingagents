# Reversal

A Trend concept (Trend events) in the LuxAlgo Library, with 7 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Reversal?

A reversal is a durable change in the direction of the prevailing trend: an uptrend rolling over into a downtrend, or a downtrend turning up. In structural terms the trend's swing pattern fails first. An uptrend stops printing higher highs and higher lows, breaks its most recent higher low, and begins building the opposite sequence. That is what separates a reversal from a [pullback](https://www.luxalgo.com/library/concept/pullback/), a counter-move the trend later absorbs.

Reversals are usually a process rather than an event. A common anatomy runs: momentum fades against price ([divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/)), the trend makes a final climactic or failed push, often sweeping an obvious high or low ([liquidity sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/)), and then structure breaks the other way, a [change of character](https://www.luxalgo.com/library/concept/change-of-character/) in modern structure grammar. Candlestick signals such as [engulfing bars](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/) appear earliest but carry the least weight alone; structural confirmation arrives later but means more.

Reversals matter because they bracket every trend trade: catching one early offers the largest repricing available, and missing one turns winners back into losers. They are also where most counter-trend attempts die, since strong trends generate failed reversal signals continuously. That asymmetry is why experienced traders demand confluence and a defined invalidation before calling a turn, and why the old line that the trend is your friend until it ends survives as a warning.

## How to identify a Reversal

No single bar announces a reversal. The read is a sequence: trend evidence deteriorates, then opposite structure appears.

1. Establish what is being reversed: a clear sequence of higher highs and higher lows, or the mirror image. In a sideways range there is no trend to reverse, only rotation between the extremes.
2. Watch for deterioration: momentum divergence at the newest extreme, shrinking follow-through after breakouts, climactic volume, or a sweep of an obvious high or low that immediately fails.
3. Require the structural break: price closing through the most recent counter-swing, in an uptrend the last higher low. Until that break, the move is still a pullback by definition.
4. Track the retest: reversals commonly return to the broken area before extending. A rejection there strengthens the case; a reclaim of the old trend's extreme invalidates it.

## How traders use it

- As a counter-trend entry model: exhaustion evidence plus a structural break plus a meaningful location (a higher-timeframe [support level](https://www.luxalgo.com/library/concept/support-level/) or supply zone) stacked into one setup, sized conservatively because failure is common.
- As an exit or de-risking trigger for trend followers: the same structural break that starts a reversal trade tells a holder of the old trend that the easy portion is over.
- As the backbone of Smart Money Concepts sequencing: a sweep of liquidity, then a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) in the new direction, then entry on the retracement into the origin of the move.
- As a filter discipline: taking reversal signals only at pre-marked levels and ignoring them mid-range, which removes many failed counter-trend attempts before they are ever taken.

## Reversal vs look-alike events

- **Pullback** (https://www.luxalgo.com/library/concept/pullback/): A pullback moves against the trend and then the trend resumes; a reversal moves against the trend and keeps going. The two are indistinguishable early on, which is why the break of the prior counter-swing is the usual dividing line.
- **False Breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout is a single failed excursion beyond a level that snaps back. It often seeds a reversal, but it is one event; a reversal is the full directional change that may follow it.
- **Change of Character** (https://www.luxalgo.com/library/concept/change-of-character/): CHoCH is the first structural break against the prevailing trend, the earliest chart evidence of a possible turn. The reversal is the completed outcome; plenty of CHoCHs resolve into ranges instead.
- **Trend Exhaustion** (https://www.luxalgo.com/library/concept/trend-exhaustion/): Exhaustion is the fading of trend momentum, a precondition rather than a turn. An exhausted trend can consolidate sideways and then continue; a reversal requires the opposite trend to actually begin.

## FAQ

### How can you tell a reversal from a pullback in real time?

With certainty, you cannot; the label is only settled after the fact. The working evidence is structural: a pullback holds the prior higher low (in an uptrend), while a reversal breaks it and then fails to reclaim the old high. Depth, momentum, and volume of the counter-move shift the odds, but every method mislabels some turns.

### What is the most reliable reversal signal?

None is reliable alone. Divergence, climactic volume, failed sweeps, and candlestick patterns all fire constantly inside healthy trends. Reliability improves by stacking independent evidence at a meaningful location and waiting for the structural break that confirms it, and even that combination fails often enough to require a defined stop.

### Do candlestick reversal patterns actually work on their own?

Backtests of isolated patterns generally find little standalone edge. Their practical value is as timing triggers inside a larger context: an engulfing bar at a tested higher-timeframe level after a liquidity sweep says far more than the same bar mid-range. Location and the preceding structure do most of the work.

### What is a V reversal?

A turn with no basing process: price reverses within a handful of bars and never retests, usually on news or a forced-liquidation flush. V reversals are the hardest type to trade because structural confirmation arrives only after much of the move is done, so entries chase by definition.

### Are reversal trades riskier than trend trades?

Generally yes. A reversal entry argues with the prevailing flow, so the base rate of failure is higher, and strong trends punish early tops and bottoms repeatedly. The compensation is location: a correct reversal entry sits near the extreme with a tight invalidation, so losses can stay small relative to the payoff.

## Implementations in the Library

- Reversal Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-signals/
- Reversal Candlestick Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-candlestick-structure/
- Reversal Probability Rows (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-probability-rows/
- Reversal Probability Zone & Levels (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-probability-zone-levels/
- HTF Reversal Divergences (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-reversal-divergences/
- Bart Pattern (LuxAlgo): https://www.luxalgo.com/library/indicator/bart-pattern/
- 9:29 ET Fair Price Reversal (LuxAlgo): https://www.luxalgo.com/library/indicator/9-29-et-fair-price-reversal/

## Related concepts

- Breakout: https://www.luxalgo.com/library/concept/breakout/
- Retest: https://www.luxalgo.com/library/concept/retest/
- Trend Exhaustion: https://www.luxalgo.com/library/concept/trend-exhaustion/
- Pullback: https://www.luxalgo.com/library/concept/pullback/
- Continuation: https://www.luxalgo.com/library/concept/continuation/
- Trend Acceleration/inflection: https://www.luxalgo.com/library/concept/trend-acceleration-inflection/
- Climactic Moves: https://www.luxalgo.com/library/concept/climactic-moves/

---

Source: https://www.luxalgo.com/library/concept/reversal/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/