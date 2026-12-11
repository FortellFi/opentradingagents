# Balance of Power

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Balance of Power?

Balance of Power (BOP) is a bar-anatomy oscillator that scores who won each candle. The formula, usually credited to Igor Livshin, is (close - open) divided by (high - low): the signed candle body as a fraction of the full range. Readings live between -1 and +1. A bar that opens at its low and closes at its high scores +1, a bullish [Marubozu](https://www.luxalgo.com/library/concept/marubozu/); a close back at the open scores 0 no matter how wide the range was.

Livshin presented the concept in the technical press around the turn of the millennium, and it spread because it packages an old tape-reading instinct, who controlled the session, into one bounded number per bar. The normalization is the design: dividing by the bar's own range makes a quiet day's decisive close count the same as a wild day's, which is exactly what a control measure (as opposed to a movement measure) should do.

Because every bar is normalized by its own range, BOP is comparable across quiet and volatile conditions and across instruments. The raw series is extremely noisy, changing completely with every bar, so most uses smooth it with a moving average and read the smoothed line against zero (a [centerline regime](https://www.luxalgo.com/library/concept/centerline-regime/) read): persistently above zero means buyers keep closing bars strong, below zero means sellers do.

Its practical niche is price-only pressure reading. On markets without trustworthy volume, spot FX, some crypto feeds, synthetic spreads, BOP stands in for flow measures that need volume data, and even where volume exists it adds an independent, anatomy-based vote. The limits are equally structural: wickless scoring of control ignores where the bar sat in the larger structure, so BOP says who won the bar, never whether the bar mattered.

## How to read Balance of Power

Raw BOP is per-bar noise; the reading lives in the smoothed line and its zero line.

1. Add BOP with a smoothing average (14 periods is a common choice); the raw series is rarely readable directly.
2. Read the centerline regime: the smoothed line persistently above zero means buyers keep winning the closes, below zero the sellers.
3. Watch the zero crossings as regime shifts, expecting whipsaw when the line hovers near zero in rotational tape.
4. Check divergences at price extremes: new highs with a fading smoothed BOP mean bodies are shrinking relative to ranges, conviction thinning behind the push.
5. Use single-bar readings only as filters: a strongly positive BOP on a breakout bar certifies the close, not the follow-through.
6. Where volume data exists, pair the anatomy read with a flow measure so control and participation are scored independently.

## How it's calculated

Scores each bar from -1 to +1 by comparing the close-to-open move against the bar's full high-low range, gauging buying versus selling strength.

```
BOP_t = (C_t - O_t) / (H_t - L_t)
Optional smoothing: SMA_n(BOP)_t = (1 / n) × Σ over i = 0..n-1 of BOP_(t-i)

  BOP_t: Balance of Power of bar t, between -1 and +1
  O_t: open of bar t
  C_t: close of bar t
  H_t: high of bar t
  L_t: low of bar t
  SMA_n(BOP)_t: n-bar simple moving average of BOP
  BOP_(t-i): BOP value i bars before t
  n: smoothing length (commonly 14 when smoothing is applied)
  i: bar offset within the averaging window
  t: bar index
```

Introduced by Igor Livshin; some platforms plot the raw single-bar value, others smooth it with an SMA.

When H_t = L_t the denominator is zero; implementations typically output 0 for that bar.

+1 means the bar opened at the low and closed at the high; -1 is the reverse.

## How traders use it

- As a price-only pressure gauge: a smoothed BOP holding one side of zero tracks which side keeps winning the close, a rough cousin of [volume delta](https://www.luxalgo.com/library/concept/volume-delta/) that works on markets without reliable volume data.
- As a divergence input: price grinding to new highs while smoothed BOP sinks toward zero shows candle bodies shrinking relative to their ranges, a warning that the advance is losing conviction rather than a sell signal by itself.
- As a bar-quality filter: requiring a strongly positive BOP on a breakout or signal bar biases entries toward bars that actually closed near their extreme instead of long-wick pokes.
- In standard divergence workflows: smoothed BOP swings compared against price pivots follow the same [regular divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) grammar as any oscillator, with confirmation demanded before the read becomes a trade.
- As raw material: the bounded series feeds composite machinery well, smoothed into other oscillators or normalized further, the same way [RSI-of-other-sources](https://www.luxalgo.com/library/concept/rsi-of-other-sources/) constructions repurpose any well-behaved input.

## Balance of Power vs related reads

- **Stochastic Oscillator** (https://www.luxalgo.com/library/concept/stochastic-oscillator/): The stochastic scores the close within the range of the last N bars; BOP scores the close against the open within each single bar. One measures position in the recent journey, the other control of the individual session.
- **Momentum** (https://www.luxalgo.com/library/concept/momentum/): Momentum measures how far price traveled between bars, in price units and unbounded. BOP ignores travel entirely and scores only the quality of each bar's close, bounded and range-normalized. A market can have strong momentum on weak bars and vice versa.
- **RSI** (https://www.luxalgo.com/library/concept/rsi/): RSI aggregates close-to-close gains and losses over a window into a saturating 0-100 line. BOP is built within bars, not between them, so the two are structurally independent, which is precisely what makes their agreement worth something.

## FAQ

### Is Balance of Power a volume indicator?

No. Despite the name it is computed from open, high, low, and close only: the candle body divided by the candle range. It infers buying or selling pressure from where price closed within the bar, not from traded volume, which makes it usable on markets with missing or unreliable volume and complementary to true order-flow measures like volume delta.

### What does a Balance of Power reading of +1 or -1 mean?

A reading of +1 means the bar opened exactly at its low and closed exactly at its high, a full bullish marubozu; -1 is the bearish mirror. Those are the scale's hard limits and they are rare. Most bars land well inside them, and single-bar readings are noisy, which is why BOP is normally smoothed before anyone reads it.

### What smoothing should Balance of Power use?

A 14-period simple average is the common default, with shorter smoothing for signal work and longer for regime reads. The choice is the usual trade: less smoothing preserves responsiveness and noise together, more smoothing cleans the centerline read and delays it. Since the raw series re-rolls every bar, some smoothing is effectively part of the indicator.

### How does BOP differ from volume delta?

Delta measures executed aggression, buy-market versus sell-market volume from actual trades, and needs tick or order-flow data. BOP infers control from bar shape alone and needs nothing but OHLC. Delta sees the auction inside the bar; BOP sees only its outcome. They usually agree; their disagreements (strong close on weak delta, or the reverse) flag bars where shape and flow tell different stories.

### Why is raw Balance of Power so noisy?

Because each reading depends only on one bar's anatomy, and anatomy re-rolls completely every bar: a marubozu followed by a doji swings the series from +1 to 0 with no smoothing memory in between. That per-bar independence is what makes BOP honest as a bar-quality filter and unreadable as a raw line, hence the standing convention of smoothing before interpretation.

### On which markets is BOP most useful?

Wherever bar data is trustworthy and volume is not: spot forex with its venue-dependent tick counts, fragmented or thin crypto feeds, synthetic instruments and spreads. There it provides a pressure read that volume tools cannot honestly offer. On liquid, centrally traded markets it remains a legitimate second opinion, valued precisely because it derives from different raw material than the volume-based flow measures.

## Implementations in the Library

- Internal Candle Strength (LuxAlgo): https://www.luxalgo.com/library/indicator/internal-candle-strength/
- Balance of Power (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/balance-of-power/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/
- Elder Ray: https://www.luxalgo.com/library/concept/elder-ray/

---

Source: https://www.luxalgo.com/library/concept/balance-of-power/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/