# Dragonfly Doji

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a dragonfly doji?

The dragonfly doji is a single candle shaped like a capital T: open, close, and high all sit at or very near the same price at the top of the range, with a long lower shadow beneath. It is the [doji](https://www.luxalgo.com/library/concept/doji/) variant in which the entire session's trading happened below the open, was rejected, and returned, so the candle records a full round trip to lower prices that ended where it began.

The information is in the failed excursion. During the session, sellers drove price substantially lower; by the close, buyers had recovered every tick of the decline. After a downtrend, that reads as a demand response at lower prices and is watched as a potential bottoming signal. After an advance, some treatments read a dragonfly as a warning of the probing, indecisive trade that can precede a top, though the bullish-reversal reading at lows is the common one.

Like all doji, the dragonfly says more about the failure of one side than about the intentions of the other. A long lower shadow shows sellers lost the session, not that buyers will win the next one, which is why practitioners across the [candlestick catalog](https://www.luxalgo.com/library/concept/candlestick-patterns/) treat it as an alert requiring confirmation rather than an entry in itself.

## How to identify a dragonfly doji on a chart

The shape is distinctive, but the qualifying checks matter.

1. Require open and close to be equal or nearly equal, placed at or very near the high of the bar, so there is no meaningful body and little or no upper shadow.
2. Require a long lower shadow, commonly at least two to three times any body height, and long relative to recent bars.
3. Weigh context: after a decline into support, the candle reads as rejection of lower prices; in the middle of a range it is mostly noise.
4. Prefer sessions with elevated volume on the recovery, which supports the demand-response reading.
5. Wait for confirmation, typically a following close above the dragonfly's body, before treating it as a reversal signal.

## How traders use it

- As a bottoming alert: a dragonfly printing at prior support or after an extended decline flags active demand below the market, prompting traders to watch for a confirming up-close before entering.
- For risk definition: the low of the shadow is the natural stop location, since trade back below it means the rejected prices have been accepted after all.
- As an exit or tightening cue for shorts: sellers holding positions into a dragonfly at support often reduce or tighten, because the candle documents absorption of their pressure.
- With honest limits: the same shape prints routinely on low-volume sessions and inside ranges where it carries little information, and even in good locations a single candle reverses trend far less often than continuation resumes. Confirmation and location filters are not optional.

## Dragonfly doji vs neighboring candles

- **Hammer** (https://www.luxalgo.com/library/concept/hammer/): The hammer has a small but real body at the top of its range, while the dragonfly's open and close coincide. In practice they encode the same lower-shadow rejection, and many scanners treat the dragonfly as the limiting case of the hammer.
- **Gravestone doji** (https://www.luxalgo.com/library/concept/gravestone-doji/): The gravestone is the mirror image: open and close at the low with a long upper shadow, recording a failed excursion higher rather than lower.
- **Doji** (https://www.luxalgo.com/library/concept/doji/): A standard doji has shadows on both sides with the tiny body near the middle, expressing balanced indecision; the dragonfly places the body at the extreme, expressing a one-sided rejection instead.

## FAQ

### Is a dragonfly doji bullish?

Contextually. After a decline into support, the long lower shadow documents rejection of lower prices and is watched as a bottoming signal. The same candle in a range or after low-volume drift carries little meaning, and most traders demand a confirming up-close.

### What is the difference between a dragonfly doji and a hammer?

The body. A hammer has a small real body near the top of the range; a dragonfly's open and close are essentially equal. The rejection logic is the same, and the practical distinction is minor compared with location and confirmation.

### Where should the stop go when trading a dragonfly doji?

Below the low of the shadow. The pattern's claim is that prices below the market were offered and refused; a close back beneath the shadow low contradicts that claim and invalidates the trade.

### How reliable is the dragonfly doji?

Alone, not very. Single-candle signals have weak standalone statistics in most pattern studies. Its value comes from where it prints, whether volume supports the rejection, and whether the next session confirms.

## Implementations in the Library

- Dragonfly Doji (LuxAlgo): https://www.luxalgo.com/library/indicator/dragonfly-doji/

## Related concepts

- Hammer: https://www.luxalgo.com/library/concept/hammer/
- Bullish/bearish Engulfing: https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/
- Shooting Star: https://www.luxalgo.com/library/concept/shooting-star/
- Doji: https://www.luxalgo.com/library/concept/doji/
- Gravestone Doji: https://www.luxalgo.com/library/concept/gravestone-doji/
- Spinning Top: https://www.luxalgo.com/library/concept/spinning-top/
- Marubozu: https://www.luxalgo.com/library/concept/marubozu/
- Hanging Man: https://www.luxalgo.com/library/concept/hanging-man/
- Inverted Hammer: https://www.luxalgo.com/library/concept/inverted-hammer/
- Harami: https://www.luxalgo.com/library/concept/harami/

---

Source: https://www.luxalgo.com/library/concept/dragonfly-doji/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/