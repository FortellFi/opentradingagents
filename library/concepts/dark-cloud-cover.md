# Dark Cloud Cover

A Chart & Candlestick Patterns concept (Candlestick catalog) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Dark Cloud Cover?

Dark cloud cover is a two-candle bearish reversal pattern from Japanese candlestick charting, introduced to Western readers by Steve Nison. After an advance, a strong bullish candle is followed by a candle that opens above the prior high and then sells off to close deep inside the prior real body, below its midpoint but above its open. The failed push into new ground and the deep close are the point: buyers were handed new highs and could not hold them.

The pattern reached the West through Nison's 1991 book Japanese Candlestick Charting Techniques, which catalogued the vocabulary Japanese traders had refined over generations; the Japanese name, kabuse, roughly means covering: the dark cloud spreading over the prior session's white candle. Within that vocabulary it sits among the two-candle reversals, conventionally ranked below the full engulfing pattern in strength because the second candle retraces only part of the first.

Definitions vary at the edges. The strict form requires the open above the prior candle's high; a relaxed form common in 24-hour markets, where true gaps are rare, accepts an open above the prior close. Depth matters too: a close below the midpoint is the standard threshold, and a close below the first candle's open entirely upgrades the pattern to a [bearish engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/). The piercing line is its bullish mirror. Next-candle confirmation is standard practice before acting.

The two candles compress a complete shift in control. The higher open proves demand was strong enough to pay up for new highs; the deep close proves supply absorbed all of it and more, leaving late buyers trapped above the market, and their exits are the fuel for follow-through. Traders grade instances accordingly: a longer first body to invade, a deeper close, and heavier volume on the second candle all imply more meaningful distribution. Like the rest of the [candlestick pattern](https://www.luxalgo.com/library/concept/candlestick-patterns/) vocabulary, it is short-horizon evidence about two sessions rather than a trend forecast, which is why location and confirmation carry so much of the workload.

## How to identify Dark Cloud Cover

The pattern needs a prior advance and two candles with a specific relationship. Checking the criteria in order keeps lookalikes out.

1. Establish context: price should be in an uptrend or a clear multi-bar advance, with the first candle a strong bullish body, often a [wide-range bar](https://www.luxalgo.com/library/concept/wide-range-bar/), extending that move.
2. Check the second candle's open: strictly, above the first candle's high; the relaxed reading accepts an open above its close in markets that rarely gap.
3. Check the second candle's close: below the midpoint of the first candle's real body but above its open. Deeper is stronger, and a close below the open makes it an engulfing instead.
4. Weigh the supporting evidence: elevated volume on the second candle, or the pattern printing at prior structure rather than mid-range, upgrades the signal in most workflows.
5. Wait for confirmation: a bearish follow-through candle or a break of the pattern's low before treating the reversal as active.

## How traders use it

- As a fade trigger at a level: dark cloud cover printing into mapped resistance or after an extended run carries more weight than the same two candles mid-range.
- Entry and risk mechanics: common handling enters on downside follow-through or a break of the pattern's low, with the stop above the second candle's high (the failed new high).
- As one input in confluence: candlestick patterns are short-horizon evidence, so most workflows require trend context, a level, or volume agreement rather than trading every instance.
- As part of a scan family: screeners often group it with the [engulfing bar](https://www.luxalgo.com/library/concept/engulfing-bar/) and other [two-bar reversals](https://www.luxalgo.com/library/concept/two-bar-reversal/), then rank hits by trend context and depth of close so only the strongest instances get chart time.
- As a higher-timeframe trigger executed lower: a daily or weekly dark cloud cover defines the bearish scenario and its invalidation high, while intraday structure refines the entry to improve reward-to-risk on the same idea.

## Dark Cloud Cover vs. related patterns

- **Bullish/bearish Engulfing** (https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/): A bearish engulfing closes below the prior candle's open, wrapping the entire real body, while dark cloud cover stops partway down; the two share identical logic, with engulfing simply the deeper, stronger increment of the same selling.
- **Two-bar Reversal** (https://www.luxalgo.com/library/concept/two-bar-reversal/): The two-bar reversal is the generic frame, a strong bar answered by a strong opposite bar; dark cloud cover is the candlestick-specific case with named requirements for the open above the prior high and the close below the midpoint.
- **Pin Bar** (https://www.luxalgo.com/library/concept/pin-bar/): A pin bar compresses the failed probe higher into a single candle's long upper wick; dark cloud cover spreads the same rejected-high story across two candles, and on a doubled timeframe one often collapses into the other.

## FAQ

### How reliable is dark cloud cover?

No fixed success rate can honestly be quoted: outcomes depend on market, timeframe, and context. The pattern is taken more seriously after an extended advance and at resistance, and less seriously mid-range. Requiring next-candle confirmation filters some failures but gives up part of the move; failures remain routine either way.

### What is the difference between dark cloud cover and a bearish engulfing?

Depth of the second candle's close. Dark cloud cover closes below the midpoint of the prior bullish body but above its open; a bearish engulfing closes below that open, wrapping the entire body. Engulfing is therefore the stronger form of the two, and a deep dark cloud cover is one tick of extra selling away from becoming one.

### Does dark cloud cover need confirmation?

Convention says yes: a bearish follow-through candle, a close below the pattern's low, or at least an open that fails to reclaim the second candle's high. Confirmation filters a share of failures at the cost of a worse entry price. An indecisive [doji](https://www.luxalgo.com/library/concept/doji/) immediately after the pattern leaves the question open rather than answering it.

### Does dark cloud cover work in markets that rarely gap?

The strict form barely exists in 24-hour markets, since it requires an open above the prior high. The accepted adaptation is an open above the prior close, which preserves the failed-push logic without the gap. Relaxed instances are usually treated as slightly weaker evidence, and traders compensate by demanding better location or volume.

### Where does the stop go on a dark cloud cover trade?

The natural invalidation is the second candle's high, the failed new high; a trade above it says buyers were not actually rejected. Some traders add a volatility buffer above that level to survive noise. Whatever the placement, the pattern defines the risk, while targets come from structure below rather than from the candles themselves.

### What is the bullish opposite of dark cloud cover?

The piercing line: after a decline, a candle opens below the prior low and closes above the midpoint of the prior bearish body. The same grading applies in mirror image, with deeper closes stronger and a close above the prior open upgrading it to a bullish engulfing; three-candle turns like the [morning star](https://www.luxalgo.com/library/concept/morning-star/) tell a similar story with a pause in the middle.

### Is dark cloud cover useful on intraday charts?

The grammar applies to any timeframe, but true opening gaps are rare intraday outside session opens, so most intraday instances use the relaxed open-above-close reading and inherit more noise. Practitioners compensate by requiring the pattern at a mapped level and by favoring session-open windows where genuine gaps and volume actually occur.

## Implementations in the Library

- Dark Cloud Cover (LuxAlgo): https://www.luxalgo.com/library/indicator/dark-cloud-cover/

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

Source: https://www.luxalgo.com/library/concept/dark-cloud-cover/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/