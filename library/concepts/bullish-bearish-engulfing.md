# Bullish/bearish Engulfing

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Bullish/bearish Engulfing?

A bullish engulfing is a two-candle reversal pattern that appears after a decline. The first candle has a bearish real body; the second is bullish, opens at or below the first candle's close, and closes above the first candle's open, so the second real body completely covers the first. The bearish engulfing is the mirror image after an advance: a bullish body swallowed by a larger bearish one. Under the classic Japanese candlestick definition only the bodies matter; the wicks do not need to be engulfed.

The pattern's logic is a one-bar shift in control. Everything the prior candle's side accomplished is retraced and exceeded within a single period, which closes beyond where the previous one opened. Definitions vary at the margins: some sources require the second candle to open strictly beyond the prior close, a condition that needs a gap and therefore rarely prints in 24-hour markets. Many traders relax the open requirement, or compare full high-low ranges instead, which is the related [outside bar](https://www.luxalgo.com/library/concept/outside-bar/) rather than the candlestick pattern proper.

Engulfing candles matter because they compress a lot of information into one objective test: direction, conviction, and a built-in invalidation level at the engulfing candle's extreme. They are among the most widely watched candlestick reversal signals, which also means they print constantly, and location does the sorting. An engulfing into a [support level](https://www.luxalgo.com/library/concept/support-level/) or after an extended swing carries different weight than one in the middle of a range, and it is a trigger to be confirmed, not a standalone system.

## How to identify a bullish or bearish engulfing

The test is mechanical, which is why it codes so cleanly into scanners; the judgment lies in the context around the print.

1. Establish the prior move. A bullish engulfing needs a preceding downswing and a bearish engulfing a preceding upswing; without something to reverse, the pattern is just a wide candle.
2. Check the first candle: its real body should point in the direction of that move (a bearish body in a decline, a bullish body in an advance). Its size matters less than what follows.
3. Check the second candle: an opposite-color body that opens at or beyond the prior close and closes beyond the prior open, so the first body is completely covered. Classic rules ignore the wicks.
4. Grade the print. A large second body closing near its extreme, elevated [relative volume](https://www.luxalgo.com/library/concept/relative-volume/), and a meaningful nearby level all strengthen the read; a marginal engulfment mid-range is usually noise.

## How traders use it

- As an entry trigger at pre-marked levels: rather than acting on every print, many traders only take an engulfing that forms into an [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/), a Fibonacci retracement, or a prior swing high or low, letting the level supply the location and the candle supply the timing.
- As confirmation for stretched-oscillator setups: an engulfing printing while [RSI](https://www.luxalgo.com/library/concept/rsi/) is at an extreme or diverging gives the mean-reversion idea a concrete trigger instead of an anticipatory entry.
- For risk placement: the engulfing candle's extreme is the natural invalidation, so stops commonly sit just beyond it and position size is derived from that distance. A close back inside the engulfed body is an early warning that the signal is failing.
- As a continuation trigger inside trends: an engulfing that fires in the direction of a [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) at the end of a [pullback](https://www.luxalgo.com/library/concept/pullback/) is read as resumption rather than reversal, and some systems only take that aligned side.

## Bullish/bearish engulfing vs similar patterns

- **Outside Bar** (https://www.luxalgo.com/library/concept/outside-bar/): An outside bar engulfs the entire prior range, wicks included, with no color requirement on either bar. The candlestick engulfing compares real bodies only and requires the second candle to oppose the first, so many outside bars fail the engulfing test and vice versa.
- **Engulfing Bar** (https://www.luxalgo.com/library/concept/engulfing-bar/): The price-action school's range-based reading: a bar that covers the prior bar's full high-low range and closes decisively in the engulfing direction. The candlestick version tests bodies; the bar version tests ranges, so the two overlap but are not interchangeable.
- **Harami** (https://www.luxalgo.com/library/concept/harami/): The reverse of the engulfing pattern: the second body sits inside the first instead of swallowing it. Engulfing shows expanding conviction against the prior move; harami shows contraction and indecision after it, and usually needs the next candle to resolve direction.
- **Piercing Line** (https://www.luxalgo.com/library/concept/piercing-line/): A partial version of the bullish engulfing: the second candle closes above the midpoint of the prior bearish body but not above its open. Full engulfment is the stronger statement; the piercing line, and its bearish twin dark cloud cover, stop short of it.

## FAQ

### How reliable is the bullish engulfing pattern?

No fixed reliability number would be honest: results depend on market, timeframe, and above all location. Engulfing candles print constantly, and most of them, taken in isolation, resolve randomly. The pattern earns its keep as a trigger at pre-selected levels or in the direction of an established trend, with a stop beyond its extreme. As a standalone signal it is not dependable.

### Does an engulfing candle have to engulf the previous candle's wicks?

Not under the classic Japanese candlestick definition, which compares real bodies only: the second body must cover the first, wicks ignored. A candle whose full range covers the prior range is an outside bar, a related but distinct pattern. Some traders add wick engulfment as an extra strictness filter, but that is a personal rule, not part of the standard definition.

### Do engulfing patterns work in forex and crypto markets?

The strict textbook version rarely prints there: in 24-hour markets each candle opens at or very near the prior close, so a gap open is mostly confined to the forex weekend break and, in round-the-clock crypto, hardly ever appears. Most forex and crypto traders therefore only require the close to exceed the prior open, or compare full ranges instead. The underlying logic, one bar retracing and exceeding the last, carries over unchanged.

### Is an engulfing candle the same as an order block?

Related, not identical. In Smart Money Concepts an [order block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) is typically the last opposite-direction candle before a displacing move, and the engulfing candle often is that displacement. The engulfed candle can become the marked zone while the engulfing candle is the evidence. Candlestick traders trade the pattern immediately; order-block traders usually wait for a later retest of the origin.

### Does volume matter on an engulfing candle?

The definition does not require it, but many traders treat elevated volume on the engulfing bar as supporting evidence: a wide opposite body on strong participation reads as genuine conviction rather than a thin drift. Comparing the bar's volume against its recent average is the usual test, and low-volume engulfments in overnight or holiday sessions deserve extra skepticism.

## Implementations in the Library

- Candlestick Channels (LuxAlgo): https://www.luxalgo.com/library/indicator/candlestick-channels/
- Candlestick Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/candlestick-structure/
- Reversal Candlestick Structure (LuxAlgo): https://www.luxalgo.com/library/indicator/reversal-candlestick-structure/
- Swing Highs/Lows & Candle Patterns (LuxAlgo): https://www.luxalgo.com/library/indicator/swing-highs-lows-candle-patterns/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Dragonfly Doji: https://www.luxalgo.com/library/concept/dragonfly-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/
- Harami: https://www.luxalgo.com/library/concept/harami/

---

Source: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/