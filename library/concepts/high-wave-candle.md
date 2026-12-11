# High-wave Candle

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a high-wave candle?

A high-wave candle is a single candle with unusually long shadows on both sides and a small real body near the middle of the range. The session traveled far above and far below its open, and closed near where it started. The name comes from the Japanese image of a market tossed by high waves: enormous intrasession range, no net progress.

The candle is the loud sibling of the [spinning top](https://www.luxalgo.com/library/concept/spinning-top/). A spinning top shows mild two-sided trade with modest shadows; a high-wave candle shows violent two-sided trade, with both an upward excursion and a downward excursion that were each fully rejected. When the body shrinks to nothing the candle becomes a long-legged [doji](https://www.luxalgo.com/library/concept/doji/), and in practice the three labels form a continuum of indecision measured by shadow length and body size.

Traders care because high-wave candles mark a collapse of consensus at high energy. After a sustained trend they often accompany climactic conditions, where late participants chase, early participants exit, and price whips both ways; at those locations they are watched as possible exhaustion. Inside a range they mostly record event noise, news sessions, or thin liquidity, and carry less directional information. Like everything in the [candlestick catalog](https://www.luxalgo.com/library/concept/candlestick-patterns/), the candle describes what happened, not what happens next.

## How to identify a high-wave candle on a chart

The defining features are relative, so recent bars set the yardstick.

1. Look for shadows that are long on both sides of the body, each typically well over the body's height and large relative to recent bars' ranges.
2. Require a small real body positioned somewhere near the middle of the total range; color is essentially irrelevant.
3. Distinguish it from one-sided rejection candles: a hammer or shooting-star shape has one dominant shadow, while the high wave has two.
4. Weigh context: after an extended trend or into a key level, the candle suggests exhaustion or a fight for control; mid-range or on news, it is often just volatility.
5. Check volume: high volume with no net progress strengthens the reading that large opposing flows met and neutralized each other.

## How traders use it

- As an exhaustion flag: a high-wave candle after a long directional run warns trend followers that two-sided trade has arrived, a common cue to tighten stops or reduce size rather than to reverse outright.
- As a volatility alert: the expanded range itself is information, often preceding further wide-range sessions, so short-term traders widen stops or stand aside until direction resolves.
- As a breakout reference: some traders treat the high-wave candle's extremes as a bracket and trade the eventual close beyond one side, on the logic that the fight recorded inside the bar has then been decided.
- With honest limits: the candle is common around news and in thin sessions, where it means little, and it gives no directional edge by itself. Its role is to mark where conviction failed, not to say which side wins.

## High-wave candle vs neighboring indecision candles

- **Spinning top** (https://www.luxalgo.com/library/concept/spinning-top/): Both have small bodies and shadows on both sides, but the spinning top's shadows are modest while the high wave's are exceptionally long; the difference is the amount of energy spent achieving nothing.
- **Doji** (https://www.luxalgo.com/library/concept/doji/): A doji is defined by open and close being essentially equal, regardless of shadow length; a high-wave candle keeps a small body. A long-legged doji is effectively a high-wave candle with the body squeezed to zero.
- **Wide range bar** (https://www.luxalgo.com/library/concept/wide-range-bar/): A wide range bar shares the expanded range but typically closes near one extreme, expressing resolution; the high-wave candle closes near the middle, expressing stalemate.

## FAQ

### What does a high-wave candle tell you?

That the session traded far in both directions and settled near its open: heavy two-sided activity with no winner. After a trend it can flag exhaustion; elsewhere it mostly records volatility or event noise.

### Is a high-wave candle bullish or bearish?

Neither by itself. It is an indecision candle. Direction comes from context and from how the following sessions resolve the range the candle established, not from the candle's color.

### What is the difference between a high-wave candle and a long-legged doji?

Body size. The long-legged doji's open and close are essentially equal, while the high-wave candle retains a small body. Practically they are read the same way, as high-energy indecision.

### How do traders act on a high-wave candle?

Mostly defensively: tightening stops after extended trends, standing aside until the candle's range breaks, or treating its extremes as a short-term bracket. Few traders take directional entries from the candle alone, and its frequency around news argues for caution.

## Implementations in the Library

- High-wave Candle (LuxAlgo): https://www.luxalgo.com/library/indicator/high-wave-candle/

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

Source: https://www.luxalgo.com/library/concept/high-wave-candle/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/