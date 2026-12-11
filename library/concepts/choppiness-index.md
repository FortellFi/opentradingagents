# Choppiness Index

A Volatility concept (Regime & compression) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Choppiness Index?

The Choppiness Index (CHOP) is a 0-100 gauge of how directional recent price action has been, created by Australian commodity trader E.W. Dreiss. It compares the path traveled with the ground covered: the sum of each bar's [true range](https://www.luxalgo.com/library/concept/atr/) over a lookback (14 is standard) divided by the window's total high-low range, log-scaled and normalized by the log of the lookback. Heavy zigzagging inside a narrow span pushes the index high; bars stacking in one direction pull it low.

Dreiss developed the index in the early 1990s, reportedly drawing on fractal ideas about how price fills space: a market that wanders back and forth traces a longer path per unit of net progress than one that travels cleanly. The log normalization is what makes the reading comparable across lookbacks and instruments, pinning the theoretical extremes at 0 and 100 regardless of the window.

Readings above 61.8 are conventionally labeled choppy and readings below 38.2 trending; the thresholds are Fibonacci borrowings, not statistical guarantees. CHOP is deliberately non-directional: it says whether a trend exists, never which way it points, which places it among [trend/range classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/) rather than signal generators.

Its practical personality follows from the construction. The index is a lagging summary of the whole window, so it confirms regimes rather than anticipating them, and a single explosive bar can drag it down while the window digests the move. It also says nothing about volatility level: a violent but efficient decline reads as trending, and a quiet drift inside a tight band can still read choppy. That is why it pairs with direction tools on one side and volatility gauges such as [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) or a [volatility percentile](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) on the other.

## How to read the Choppiness Index on a chart

CHOP plots in its own 0-100 pane; the reading is about band position and how long the index has camped there.

1. Add the index with the standard 14-period lookback beneath the chart and mark the conventional 61.8 and 38.2 guide levels.
2. Read the band: above the upper level the window's action has been congested; below the lower level it has been efficiently directional; between them, ambiguous.
3. Weigh duration: a long stay above the upper band marks a mature consolidation, the kind that precedes many expansions, while a long stay low marks a persistent trend.
4. Watch the rollover: the index turning down from the high band says rotations are giving way to progress, a read worth cross-checking against a [Bollinger squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/) or [TTM squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) firing.
5. Confirm direction elsewhere: CHOP is direction-blind by design, so the side of any emerging move must come from structure or a directional indicator.

## How it's calculated

Scores how range-bound (high readings) or directional (low readings) the last n bars were, on a 0 to 100 scale.

```
TR_t = max(H_t, C_{t-1}) - min(L_t, C_{t-1})
SumTR_t = Σ TR_{t-i} over i = 0..n-1
Range_t = max(H_{t-i} over i = 0..n-1) - min(L_{t-i} over i = 0..n-1)
CHOP_t = 100 × log10(SumTR_t / Range_t) / log10(n)

  CHOP_t: Choppiness Index value at bar t
  TR_t: true range of bar t
  SumTR_t: sum of the true ranges of the last n bars
  Range_t: highest high minus lowest low over the last n bars
  H_t: high of bar t
  L_t: low of bar t
  C_{t-1}: close of the previous bar
  n: lookback length (default 14)
  i: bar offset within the window
  t: bar index
  log10(): base-10 logarithm
```

Published by Australian trader E.W. Dreiss; values are bounded between 0 and 100 by construction.

Conventional thresholds are Fibonacci-derived: above 61.8 reads as consolidation, below 38.2 as a strong trend, and the index carries no information about trend direction.

The numerator is the sum of single-bar true ranges (ATR of length 1 summed over n), not a smoothed ATR.

## How traders use it

- As a regime filter: trend-following entries are gated to low or falling readings, while mean-reversion tactics take over when the index is pinned high inside a range.
- As breakout preparation: a long stay above the upper threshold marks a mature consolidation, so traders watch for the index to roll over as a [breakout](https://www.luxalgo.com/library/concept/breakout/) attempt develops, accepting that compression can always extend further.
- As exit context: a rising index during an open trend trade warns that directional persistence is fading, prompting tightened stops or partial exits.
- As a sizing modulator: systems sometimes scale trend-trade size down as CHOP rises, on the logic that entries taken inside congestion carry worse odds than the same signals in an efficient tape.
- As a timeframe selector: a high daily reading with a low intraday reading argues for range tactics at swing scale and trend tactics only inside the day, keeping strategy and regime matched per timeframe.

## Choppiness Index vs similar gauges

- **ADX / DMI System** (https://www.luxalgo.com/library/concept/adx-dmi-system/): ADX rises with persistent directional movement and ships with +DI/-DI direction lines; CHOP rises with congestion and is direction-blind. They answer near-opposite questions and are sometimes read together, low CHOP plus rising ADX being the stronger trend vote.
- **Kaufman Efficiency Ratio** (https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/): The efficiency ratio divides net change by the sum of absolute bar-to-bar changes, running from 0 (pure chop) to 1 (perfect trend), the mirror of CHOP's orientation. It is mostly consumed inside adaptive moving averages rather than plotted as a standalone regime dial.
- **BandWidth** (https://www.luxalgo.com/library/concept/bandwidth/): BandWidth measures how wide the Bollinger envelope is, a volatility level. CHOP measures how tangled the path inside the envelope is, an efficiency read. A market can be violent and trending (low CHOP, high BandWidth) or quiet and tangled (high CHOP, low BandWidth).

## FAQ

### What do the 61.8 and 38.2 levels on the Choppiness Index mean?

They are conventional cutoffs borrowed from Fibonacci ratios: above 61.8 is read as consolidation, below 38.2 as trending, and the middle band as ambiguous. Nothing is magical about the exact numbers. Some traders substitute 60/40 or percentile cutoffs calibrated to the instrument, which is reasonable since choppiness baselines differ across markets and timeframes.

### Is the Choppiness Index the same as ADX?

No. Both gauge trend strength, but ADX is built from smoothed directional movement and rises as a trend persists, while CHOP measures how tangled the price path is and rises in congestion. They often move inversely. CHOP is also normalized to a 0-100 scale by construction, whereas ADX rarely visits its theoretical extremes.

### Does the Choppiness Index tell you which way price will break?

No, and it does not try. The index only grades how efficient the recent path has been. A high reading says energy is coiling, but the resolution direction has to come from somewhere else: structure, order flow, or a directional indicator. Treating a CHOP rollover as a directional signal is one of the common misuses of the tool.

### What are the best settings for the Choppiness Index?

The 14-period default is standard and reasonable for most timeframes. Shorter lookbacks make the index twitchy and better at catching brief pauses; longer ones smooth it into a slow regime dial. Because the normalization already adjusts for window length, changing the lookback changes responsiveness rather than the scale, so tune it to the holding period you trade.

### Can the index stay pinned high or low for a long time?

Yes. Persistent ranges hold it above the upper band for dozens of bars, and strong trends hold it low equally long, so extreme readings are states, not signals. The information is in the combination of level and change: a mature high reading beginning to fall is the classic pre-expansion read, while a low reading curling up warns the trend is losing efficiency.

### How is CHOP different from Bollinger BandWidth?

BandWidth gauges volatility level, the spread of the bands around their basis, while CHOP gauges path efficiency, how much of the window's travel produced net progress. They frequently disagree in useful ways: a fast, one-way collapse prints low CHOP with exploding BandWidth, while a tight, whippy range prints high CHOP with contracting BandWidth. Squeeze setups typically read both.

## Implementations in the Library

- Choppiness Index (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/choppiness-index/

## Related concepts

- Range Expansion/contraction: https://www.luxalgo.com/library/concept/range-expansion-contraction/
- NR4/NR7 Narrow-range Bars: https://www.luxalgo.com/library/concept/nr4-nr7-narrow-range-bars/
- Volatility Contraction Pattern: https://www.luxalgo.com/library/concept/volatility-contraction-pattern/
- Gap-volatility Relation: https://www.luxalgo.com/library/concept/gap-volatility-relation/
- Damiani Volatmeter: https://www.luxalgo.com/library/concept/damiani-volatmeter/
- Waddah Attar Explosion: https://www.luxalgo.com/library/concept/waddah-attar-explosion/
- Volatility Switch: https://www.luxalgo.com/library/concept/volatility-switch/
- Volatility Regime Classification: https://www.luxalgo.com/library/concept/volatility-regime-classification/
- Weekend/overnight Volatility Profile: https://www.luxalgo.com/library/concept/weekend-overnight-volatility-profile/
- Event-driven Volatility: https://www.luxalgo.com/library/concept/event-driven-volatility/

---

Source: https://www.luxalgo.com/library/concept/choppiness-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/