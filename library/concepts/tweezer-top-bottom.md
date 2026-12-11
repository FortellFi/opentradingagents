# Tweezer Top/bottom

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Tweezer Tops and Bottoms?

Tweezers are two-candle reversal patterns in which consecutive candles print matching extremes: a tweezer top puts two highs at essentially the same price after an advance, and a tweezer bottom puts two lows at the same price after a decline. The name comes from the Japanese candlestick tradition, where the twin prongs of the pattern were likened to tweezers, and the pattern reads as price probing the same level twice and being rejected both times.

The mechanism is a fast retest. The first candle pushes to an extreme; the second returns to that exact price and fails again, often with the opposite body color. Two rejections at one price in immediate succession suggest resting supply at a top or demand at a bottom that the trend could not absorb. It is the two-bar miniature of a [double top or bottom](https://www.luxalgo.com/library/concept/double-top-bottom/), without the intervening swing.

Candlestick literature treats tweezers as a minor signal on their own, and honest practitioners agree: matching extremes occur constantly by chance, especially on lower timeframes and at round prices. The pattern earns attention mainly when the matched level coincides with something independently meaningful, such as a prior high or low, a moving average, or a zone where [equal highs or lows](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/) mark visible resting orders.

## How to identify tweezers on a chart

The defining feature is the matched extreme; body shapes and colors vary widely across valid examples.

1. Require a preceding directional move; matched highs inside a flat range are routine noise.
2. Find two consecutive candles whose highs (top) or lows (bottom) match to within a small tolerance for the instrument's tick size and volatility.
3. Prefer versions where the second candle closes against the prior trend, for example a strong up candle followed by a bearish close at a tweezer top.
4. Give extra weight when the candles also form another rejection shape, such as a [shooting star](https://www.luxalgo.com/library/concept/shooting-star/) at the top or [hammer](https://www.luxalgo.com/library/concept/hammer/)-like wicks at the bottom.
5. Check the location: tweezers at a tested support or resistance level, or a higher-timeframe level, carry more meaning than tweezers in open space.
6. Treat a close beyond the matched extreme as invalidation; the level the pattern is built on has failed.

## How traders use it

- As a location-dependent reversal trigger: traders who already expect a turn at a level use the tweezer as the timing signal, entering on the close of the second candle or on a break of its body, with a stop just beyond the matched extreme.
- The matched extreme doubles as a clean risk anchor, since the trade thesis is precisely that this price holds; that makes position sizing straightforward.
- Some traders read failed tweezers as information: when price later runs through matched highs or lows, the move can sweep the stops resting there, a dynamic covered under [liquidity sweeps](https://www.luxalgo.com/library/concept/liquidity-sweep/).
- Standalone reliability is modest. Backtests of two-bar candlestick reversals generally show weak edges without context filters, so tweezers are best treated as confirmation rather than thesis.

## Tweezers vs. neighboring patterns

- **Matching Low/High** (https://www.luxalgo.com/library/concept/matching-low-high/): The classical matching low/high requires two candles closing at the same price; tweezers match the wick extremes, which is the more commonly traded form.
- **Double Top/Bottom** (https://www.luxalgo.com/library/concept/double-top-bottom/): A double top or bottom is the same twice-rejected-level logic played out over two separate swings with a reaction between them; tweezers compress it into adjacent bars.
- **Pin Bar** (https://www.luxalgo.com/library/concept/pin-bar/): A pin bar shows one rejection through a long wick on a single candle; tweezers show two rejections at one price across two candles, and the strongest setups often combine both.

## FAQ

### Do tweezer highs or lows need to match exactly?

In practice, no. A tolerance of a tick or two, scaled to the instrument's volatility, is standard; demanding exact matches mostly filters out otherwise valid rejections.

### Do the two candles need opposite colors?

The classical presentation shows opposite colors, but the defining element is the matched extreme. Opposite colors simply make the rejection more explicit and are preferred by many traders.

### Are tweezers reliable on their own?

Not particularly. Matched extremes occur frequently by chance, so the pattern tends to work only where independent support or resistance already justifies expecting a turn.

### Can tweezers span more than two candles?

Some traders accept a candle or two between the matched extremes and still call it a tweezer. That looser form shades into a small double top or bottom, and the trading logic is the same.

## Implementations in the Library

- Tweezer Top/bottom (LuxAlgo): https://www.luxalgo.com/library/indicator/tweezer-top-bottom/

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

Source: https://www.luxalgo.com/library/concept/tweezer-top-bottom/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/