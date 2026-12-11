# Morning Star

Also known as: morning doji star.
A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Morning Star?

A morning star is a three-candle bullish reversal pattern from Japanese candlestick tradition, printed at the bottom of a decline: a long bearish candle, then a small-bodied star that ideally gaps below it (a doji there makes it a morning doji star), then a long bullish candle closing well into the first candle's body, commonly above its midpoint. The sequence reads as momentum, indecision, reversal: sellers in control, then a stall, then buyers taking the session back.

The pattern belongs to the candlestick canon that Japanese technicians developed over centuries of rice and equity trading and that Steve Nison's early-1990s books carried into Western practice, where the morning star has ranked among the most cited bottom patterns since. The name is the tradition's own: the star that precedes sunrise, indecision before the turn.

The star is the hinge. Its small body records the moment the decline stopped making progress, and the third candle's depth into the first body is the common gauge of how decisively control changed. In 24-hour markets true gaps are rare, so most modern definitions relax the gap requirement and accept a small body near the first candle's close. Its bearish mirror at tops is the [evening star](https://www.luxalgo.com/library/concept/evening-star/).

Candlestick arithmetic explains why the pattern reads as it does: merge the three candles into one and a proper morning star collapses into a [hammer](https://www.luxalgo.com/library/concept/hammer/)-like bar, long lower rejection and a close near the top. That crosswalk is a practical quality check, and it also locates the morning star inside the wider family of [candlestick patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/): it is the three-act staging of the same failed-decline event that the hammer compresses into one act and the [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) plays in two.

## How to identify a morning star on a chart

All three acts must be present; two long candles around an ordinary pullback bar do not qualify.

1. Require a decline into the pattern: the first candle should extend an established down leg with a long bearish body.
2. Find the star: a small real body (either color) positioned at or below the first candle's close, ideally gapped in markets that still gap; a doji upgrades the read.
3. Demand the third act: a long bullish candle closing well into the first candle's body, with the midpoint as the common minimum standard.
4. Prefer supporting context: a tested [support level](https://www.luxalgo.com/library/concept/support-level/), oversold conditions, or expanding volume on the third candle all raise the pattern's grade.
5. Set the reference points: the star's low is the pattern's invalidation, and the third candle's close or high is the conventional trigger.
6. Cross-check by merging: the three candles combined should resemble a hammer; if the merged bar shows no lower rejection, the pattern is weaker than it looks.

## How traders use it

- As a bottom-reversal trigger with location: the pattern carries more weight after an extended decline into a tested [support level](https://www.luxalgo.com/library/concept/support-level/) or demand zone than in the middle of a range, where the same three candles are usually noise.
- With entry and stop conventions: common triggers are the third candle's close or a break above its high, with the stop below the star's low, the natural invalidation point since that is where the market rejected lower prices.
- With confirmation stacked on: expanding volume on the third candle, [oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) oscillator readings, or bullish divergence are typical filters; the pattern nominates a reversal candidate, it is not a standalone system.
- In multi-timeframe form: a daily morning star often prints as a single [hammer](https://www.luxalgo.com/library/concept/hammer/) on a higher timeframe and as a full sweep-and-reclaim sequence on a lower one, so traders check that the readings agree before weighting the pattern.
- In scanners: the three-candle geometry codes cleanly (body sizes, star position, third-candle penetration), with location and trend filters doing the real work of separating tradable prints from the many mid-range false positives.

## Morning Star vs related reversal patterns

- **Two-bar Reversal** (https://www.luxalgo.com/library/concept/two-bar-reversal/): The two-bar reversal is the abrupt version: full bearish commitment answered immediately by full bullish commitment. The morning star inserts the indecision candle between them, a gentler three-step turn that many read as the more mature bottoming sequence.
- **Hammer** (https://www.luxalgo.com/library/concept/hammer/): The hammer compresses the same event into one candle: probe lower, rejection, close near the top. A morning star merged across its three candles typically produces a hammer shape, which is why the two patterns often mark the same low on different timeframes.
- **Engulfing Bar** (https://www.luxalgo.com/library/concept/engulfing-bar/): The bullish engulfing skips the pause: the second candle swallows the first outright. It is the two-candle aggression play, while the morning star documents hesitation first, so the engulfing tends to fire earlier and the star to filter harder.

## FAQ

### Does a morning star have to contain a doji?

No. The classical star only needs a small real body of either color; when the middle candle is a doji, the pattern is called a morning doji star and is often read as a slightly stronger statement of indecision. The gap between the first candle and the star is also widely relaxed in markets that rarely gap.

### What is the difference between a morning star and an evening star?

They are mirror images. A morning star forms after a decline and argues the bullish case: long bearish candle, small star, strong bullish close back into the first body. An evening star forms after an advance and argues the bearish case with the roles reversed. Neither guarantees the turn; location and confirmation carry most of the weight.

### How far into the first candle must the third candle close?

The common standard is beyond the first candle's midpoint, borrowed from the piercing-line convention; stricter readings want a close near or beyond the first body's top. The deeper the penetration, the more decisively control changed hands, and third candles that stall below the midpoint leave the pattern incomplete by most definitions, whatever the first two candles looked like.

### Does the morning star work in markets that never gap?

Yes, with the definition modern practice already uses: the star's body simply sits near or below the first candle's close rather than gapping under it. Around-the-clock markets rarely print true gaps, so insisting on one would define the pattern out of existence there. The essential content, a stall between two committed candles, survives the relaxation intact.

### Which timeframes do morning stars work on?

The geometry is timeframe-agnostic, printing on five-minute and monthly charts alike. Higher-timeframe versions summarize more participation and are conventionally weighted more, while intraday prints are frequent and need stricter location filters. Whatever the timeframe, the same rule applies: the pattern is a candidate nomination, and context plus confirmation decide whether it deserves a trade.

### Is a morning star stronger than a hammer?

They encode the same rejection at different resolutions, so strength comparisons mostly reflect definitional strictness. The star demands three qualifying candles and therefore fires less often, which functions as a built-in filter; the hammer fires more and leans harder on location for quality. When both appear together across timeframes, the agreement itself is the stronger evidence.

## Implementations in the Library

- Morning Star (LuxAlgo): https://www.luxalgo.com/library/indicator/morning-star/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/

---

Source: https://www.luxalgo.com/library/concept/morning-star/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/