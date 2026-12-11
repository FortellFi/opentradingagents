# Three White Soldiers

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Three White Soldiers?

Three white soldiers is a three-candle bullish reversal pattern from the Japanese candlestick catalog. After a decline or a period of weakness, three consecutive long white candles print, each opening within the prior candle's real body and each closing near its own high at a progressively higher level. The staircase of strong closes shows demand being renewed on every small dip: buyers accept slightly worse prices session after session and still finish each one in control. It is the bullish mirror of [three black crows](https://www.luxalgo.com/library/concept/three-black-crows/).

The details of the definition carry the logic. Opens inside the prior body mean each session began with a modest pullback that failed, evidence of buyers waiting below rather than chasing. Closes near the highs, with short upper shadows, mean sellers could not claw back the gains into the close. Bodies of similar substantial size distinguish steady accumulation from a single emotional bar followed by drift.

Traders care because the pattern marks a potential character change at the end of a decline with more persistence than any one-candle or two-candle signal. Its structural weakness is the same as its mirror's: three long candles consume a lot of price, so the completed signal often arrives short-term stretched with a distant logical stop. The traditional literature also names two deteriorated variants, the advance block and the stalled (deliberation) pattern, where shrinking bodies or growing upper shadows on the second and third candles warn that the advance is tiring rather than starting.

## How to identify three white soldiers

Each of the three candles has to qualify individually; the pattern is strict on purpose.

1. Confirm the context: a preceding decline or basing area; three white candles inside an established uptrend are just the trend continuing.
2. Require three consecutive long white bodies with progressively higher closes.
3. Check the opens: each candle should open within the prior candle's real body, showing dips that were bought.
4. Check the closes: each should finish at or near its high with short upper shadows; long upper wicks indicate supply and downgrade the pattern.
5. Watch for the deteriorated variants: shrinking bodies or growing upper shadows across the three candles suggest advance block or stalling, which are warnings rather than buy signals.

## How traders use it

- As a bottoming confirmation: the pattern is often used to confirm that a base or a [morning star](https://www.luxalgo.com/library/concept/morning-star/)-type turn has real follow-through, shifting bias from counter-trend scalps to holding longs.
- As a delayed entry setup: because the third soldier frequently leaves price extended, many traders wait for a [pullback](https://www.luxalgo.com/library/concept/pullback/) toward the pattern's midpoint or the first candle's close rather than buying the third close.
- As a structure signal in combination with levels: the pattern carries more weight when the soldiers reclaim a broken [support level](https://www.luxalgo.com/library/concept/support-level/) or clear a prior swing high, adding structural confirmation to the candle evidence.
- As a quality filter in scanners: implementations differ on minimum body size, shadow tolerance, and open placement; loose settings produce many marginal hits, so the parameter choices matter as much as the pattern name.
- As a caution about extension: pattern researchers note that strong versions of this pattern can mark short-term exhaustion precisely because of the extension it requires, so chasing the third candle is the pattern's most common misuse.

## Three white soldiers vs related patterns

- **Three black crows** (https://www.luxalgo.com/library/concept/three-black-crows/): The exact bearish mirror at the end of an advance: three long dark candles, opens inside prior bodies, closes near lows. Same logic, same late-arrival trade-off.
- **Three outside up/down** (https://www.luxalgo.com/library/concept/three-outside-up-down/): Three outside up also spans three candles at a low, but it is built on an engulfing plus confirmation; the soldiers require three independently strong candles with no engulfing relationship.
- **Marubozu** (https://www.luxalgo.com/library/concept/marubozu/): A marubozu is a single candle with no shadows, the ideal building block of a soldier; three near-marubozu candles in sequence form the textbook version of this pattern.

## FAQ

### Are three white soldiers a reliable buy signal?

The pattern grades relatively well in published candlestick testing, but results vary by market and period and the completed signal often arrives extended. Reliability of direction and quality of entry are separate questions here.

### Should I buy the close of the third soldier?

Often not immediately. The stop below the pattern is far away by then, and short-term mean reversion is common after three long candles. Waiting for a partial retracement usually improves the reward-to-risk, at the cost of missing runaway cases.

### What are the advance block and stalled patterns?

Deteriorated versions of the soldiers described in the traditional literature: the advance block shows shrinking bodies and lengthening upper shadows, and the stalled pattern ends with a small third candle. Both warn that the advance is losing force.

### Do upper shadows invalidate the pattern?

Short upper shadows are acceptable; prominent ones contradict the requirement of closes near the highs and shade the pattern toward advance block territory. Most scanners cap shadow length as a fraction of the body for this reason.

## Implementations in the Library

- Three White Soldiers (LuxAlgo): https://www.luxalgo.com/library/indicator/three-white-soldiers/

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

Source: https://www.luxalgo.com/library/concept/three-white-soldiers/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/