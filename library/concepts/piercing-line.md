# Piercing Line

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Piercing Line?

A piercing line is a two-candle bullish reversal pattern from the Japanese candlestick catalog. After a decline, the first candle is a long bearish body; the second opens below the first candle's close (the strict classical form asks for an open below its low) and then closes inside the first body, above its midpoint but below its open. The mechanism is the recovery: sellers get the weak open they positioned for, and buyers reclaim more than half of the prior session's loss anyway.

Depth is the grading criterion. A close short of the midpoint downgrades the pattern to weaker relatives (the thrusting and on-neck lines of the traditional taxonomy), while a close above the first candle's open upgrades it to a [bullish engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/). Its bearish mirror image at the top of an advance is the [dark cloud cover](https://www.luxalgo.com/library/concept/dark-cloud-cover/).

The pattern reached Western charts through Steve Nison's work translating Japanese candlestick technique in the early 1990s, and it sits inside a graded family the tradition spells out precisely. An on-neck line closes only back at the prior low, an in-neck line barely inside the body, a thrusting line into the body but short of the midpoint, and the piercing line above it; each step of penetration converts more of the seller's win into a draw. The midpoint rule is what makes the piercing line special: reclaiming most of a [wide-range](https://www.luxalgo.com/library/concept/wide-range-bar/) down candle in one session is a measurable statement of absorption, part of the broader [two-bar reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) family.

The honest performance picture is modest. Published candlestick statistics generally place the piercing line mid-pack among reversal patterns, with results that depend heavily on the trend context and on demanding real confirmation afterward; in continuously traded markets the required gap-down open barely exists, so scanners accept an open below the prior close and the pattern loses part of its original trap logic. Detection tools, like TradingFinder's paired dark-cloud and piercing detector, handle the geometry; the location work, whether the pattern printed at a level that matters, stays with the trader.

## How to identify a piercing line

The definition is strict enough to code, which also makes it strict enough to check by hand in a few steps.

1. Require a preceding decline: the pattern is a bottom-reversal candidate, and the same two candles inside a range or an uptrend carry no message.
2. First candle: a long bearish real body, evidence the sellers were in control into the close.
3. Second candle: an open below the first candle's close, ideally below its low in the strict form, giving sellers their follow-through moment.
4. The close must land above the midpoint of the first candle's body but below its open; deeper is stronger, and above the open becomes an engulfing instead.
5. Grade and confirm: heavier volume on the recovery candle strengthens the absorption read, and most traders demand the next candle close higher before acting.

## How traders use it

- As a reversal trigger at support or after an extended decline, usually with confirmation from the next candle closing higher before acting on it.
- As a strength gauge: the deeper the second candle pierces the first body, the more of the prior selling has been absorbed, so piercing lines are often ranked by penetration depth.
- As a screener condition: the midpoint rule is objective enough to code, which is why the pattern appears in most [candlestick pattern](https://www.luxalgo.com/library/concept/candlestick-patterns/) scanners.
- As location confirmation: a piercing line printing at a mapped support zone, a prior low, or an oversold extreme is treated as the level answering, while the same candles in open space are routinely skipped.
- For risk framing: the pattern low, the second candle's open or the first candle's low, gives a natural invalidation, with stops beneath it and first targets at the nearest overhead structure.

## Piercing line vs related reversal patterns

- **Bullish Engulfing** (https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/): Same two-candle logic, different finish line: the engulfing closes above the first candle's open, erasing the whole down day, while the piercing line stops between the midpoint and the open. Engulfing is the stronger single statement; the piercing line fires earlier in the recovery.
- **Hammer** (https://www.luxalgo.com/library/concept/hammer/): The hammer compresses rejection into one candle, a long lower wick showing an intrabar failure of the sellers. The piercing line spreads the same story across two sessions, with the recovery confirmed by a close rather than a wick. Wick evidence is faster; close evidence is firmer.
- **Morning Star** (https://www.luxalgo.com/library/concept/morning-star/): The morning star adds a pause: a long down candle, a small indecision body, then a strong recovery close into the first body. The piercing line is the compressed version without the middle candle. The three-candle form maps the turn in more detail but needs an extra session.

## FAQ

### What is the difference between a piercing line and a bullish engulfing?

The second candle's close. A piercing line closes above the midpoint of the first bearish body but below its open; a bullish engulfing closes above that open, wrapping the entire prior body. Engulfing is the stronger statement because the recovery is complete, but both carry the same failed-continuation logic and both still require follow-through before they mean much.

### Does a piercing line require a gap-down open?

In the classic stock-market definition, yes: the second candle should open below the prior close, and the strictest reading wants an open below the prior low. In markets that trade nearly continuously, opens rarely gap, so most scanners relax the requirement to an open at or below the prior close, which makes the pattern more common but looser, since the failed gap-down open is part of the classical pattern's logic.

### What are the on-neck, in-neck, and thrusting lines?

The piercing line's weaker siblings, graded by how far the second candle recovers into the first body. On-neck closes only back at the prior candle's low, in-neck just inside the body, and thrusting into the body but short of the midpoint. The tradition reads all three as continuation-leaning in a downtrend, because the recovery failed before reclaiming half; only the close above the midpoint earns the reversal label.

### How reliable is the piercing line?

Mid-pack at best in published pattern statistics, and heavily dependent on context. The measurable edge, where one exists, concentrates in patterns that print at genuine support after extended declines and that receive confirmation from the next session. Traded as a standalone anywhere it appears, the pattern approximates noise; traded as a trigger at pre-mapped levels, it earns its place in the toolkit.

### Does volume matter for a piercing line?

It sharpens the read. The pattern's story is absorption, sellers unloading into a weak open and buyers taking everything offered, and that story is more credible when the recovery candle carries expanded volume. Quiet-volume piercing lines still count by the letter of the definition, but the deeper the penetration and the heavier the participation, the more the candle pair looks like real accumulation rather than a bounce.

### On what timeframes does the pattern apply?

The classical definition assumes session-based candles with real opening gaps, so daily charts of gapping markets are its native habitat. On intraday and around-the-clock charts the relaxed version still identifies two-candle recoveries through the midpoint, which retains meaning as an absorption read, just without the trapped-gap component. Expect more occurrences and weaker average signal the further you move from the daily-gap context.

## Implementations in the Library

- Piercing Line (LuxAlgo): https://www.luxalgo.com/library/indicator/piercing-line/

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

Source: https://www.luxalgo.com/library/concept/piercing-line/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/