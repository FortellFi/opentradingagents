# High Tight Flag

A Chart & Candlestick Patterns concept (Continuation chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a High Tight Flag?

The high tight flag is the most demanding continuation pattern in the growth-stock playbook: a stock roughly doubles in about two months or less, then pauses in a shallow, tight drift, typically giving back no more than about 20 to 25 percent of its price, for a few weeks. A breakout from that pause is read as the start of another powerful leg. The pattern was popularized by William O'Neil, who catalogued it among the rarest and strongest bases in his study of historical winning stocks, and Thomas Bulkowski's pattern statistics likewise rank it among the better-performing chart patterns while stressing how rarely a strict example appears.

The logic is supply scarcity. A doubling in weeks should invite heavy profit-taking; when the retreat is instead shallow and brief, holders are refusing to sell into strength, and float is effectively locked up. The pattern is an extreme case of the general [bull flag](https://www.luxalgo.com/library/concept/bull-bear-flag/) principle that the quality of a pause is judged by how little ground it surrenders.

Its rarity is the point and the trap. Genuine high tight flags appear in only a handful of stocks per cycle, usually where a fundamental catalyst justifies the violence of the move. Most charts that look similar are late-stage speculative spikes that fail, so practitioners who use the pattern spend more effort rejecting lookalikes than finding candidates.

## How to identify a high tight flag on a chart

Every element has a threshold; a pattern that misses on depth or duration is a different, weaker setup.

1. Find the pole: a gain of roughly 100 percent or more in about eight weeks or less, on a weekly chart.
2. Require the flag to be shallow: a correction of no more than about 20 to 25 percent from the high.
3. Require it to be brief: typically three to five weeks of sideways to slightly downward drift.
4. Check volume: heavy on the pole, drying up during the flag, consistent with a genuine [volume dry-up](https://www.luxalgo.com/library/concept/volume-dry-up/).
5. Prefer names with a real catalyst behind the advance rather than pure momentum froth.
6. The buy trigger is a high-volume breakout above the flag's high; acceptance back inside the flag, or a flag deepening past the threshold, voids the setup.

## How traders use it

- Breakout entry within a growth framework: buy the move through the flag high on expanding volume, with a stop under the flag low or a fixed percentage below entry, the standard treatment in [O'Neil-style base analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/).
- Position management leans on the pattern's asymmetry: historical examples that worked often produced outsized continuation, so practitioners typically hold a core through normal shakeouts rather than exiting at the first target.
- Selectivity is the main discipline: the pattern's strong published statistics come from strict definitions, and loosening the depth or duration limits admits exactly the failure-prone spikes the strictness exists to exclude.
- The honest limitation is sample size: valid patterns are so rare that no trader accumulates a large personal sample, so risk per trade must assume the individual outcome is uncertain regardless of the pattern's aggregate record.

## High tight flag vs. other pauses

- **Bull/bear Flag** (https://www.luxalgo.com/library/concept/bull-bear-flag/): An ordinary bull flag follows any sharp impulse on any timeframe; the high tight flag demands a near-doubling in weeks and a drawdown capped near a quarter, which is why it is orders of magnitude rarer.
- **Flat Base** (https://www.luxalgo.com/library/concept/flat-base/): A flat base is also a shallow, tight pause, but it follows a normal prior uptrend rather than a doubling, and its expectations are correspondingly ordinary.
- **Pennant** (https://www.luxalgo.com/library/concept/pennant/): A pennant converges to a point after a pole of any size; the high tight flag is defined by the pole's magnitude and the pause's shallowness, not by converging boundaries.

## FAQ

### How rare is a valid high tight flag?

Very rare. Strict examples number a few per market cycle across the whole equity universe, and most candidates that surface in scans fail the depth, duration, or pole requirements on inspection.

### Why does such an extended stock keep going?

The pattern's premise is that a shallow pause after a doubling shows holders refusing to sell, leaving little supply overhead. When demand returns, small buying moves price a long way.

### Does the pattern work outside stocks?

The supply-scarcity logic transfers to any market capable of violent trends, and crypto traders apply it, but the published statistics come from equities, so expectations elsewhere should be humbler.

### What is the most common way it fails?

The flag deepens beyond the roughly 25 percent limit or the breakout reverses back into the range. Both indicate the supply scarcity the pattern depends on was not actually there.

## Implementations in the Library

- High Tight Flag (LuxAlgo): https://www.luxalgo.com/library/indicator/high-tight-flag/

## Related concepts

- Rising/falling Wedge: https://www.luxalgo.com/library/concept/rising-falling-wedge/
- Bull/bear Flag: https://www.luxalgo.com/library/concept/bull-bear-flag/
- Pennant: https://www.luxalgo.com/library/concept/pennant/
- Rectangle: https://www.luxalgo.com/library/concept/rectangle/
- Channel Continuation: https://www.luxalgo.com/library/concept/channel-continuation/
- Cup & Handle: https://www.luxalgo.com/library/concept/cup-and-handle/
- Scallop: https://www.luxalgo.com/library/concept/scallop/
- Measured-move Up/down: https://www.luxalgo.com/library/concept/measured-move-up-down/
- Ascending/descending/symmetrical Triangle: https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/
- Broadening Formation: https://www.luxalgo.com/library/concept/broadening-formation/

---

Source: https://www.luxalgo.com/library/concept/high-tight-flag/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/