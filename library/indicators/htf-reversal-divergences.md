**HTF Reversal Divergences** hunts turning points by checking three things at once: higher timeframe reversal candles, regular bullish and bearish divergences on RSI, and a live projection of the developing HTF candle. Engulfing patterns and pin bars detected on your chosen higher timeframe are boxed and labeled directly on the execution chart, so a five-minute entry can be weighed against what the hourly or four-hour candle is actually doing.

## How to Trade the HTF Reversal Divergences?

- **HTF engulfing candle**: one candle fully overlaps the prior body in the opposite direction, a possible shift in control.
- **HTF pin bar**: hammers and shooting stars, defined by a wick of at least 60% of the candle's range, marking rejection.
- **Bullish divergence**: price dips to a lower low but RSI bottoms higher, downside momentum fading.
- **Bearish divergence**: price stretches to a higher high but RSI tops lower, the upside push weakening.
- **PO3 projection**: the developing HTF candle with its OHLC levels, running delta, and dashed guides back to the bars that set each level.

The strongest setups stack several of these at once: a higher timeframe pattern, a matching divergence, and a projected candle that has already run its extreme. One signal alone is a prompt to pay attention; confluence is where a reversal trade gets its structure.

## HTF Reversal Divergences Settings

- **High Timeframe**: the timeframe used for pattern detection and the candle projection.
- **Show Engulfing Patterns** / **Show Pin Bars**: toggle each reversal pattern class.
- **Show RSI Divergences**: shows or hides the divergence lines and labels; detection itself keeps running.
- **RSI Length**: the calculation period behind the divergence engine.
- **Pivot Lookbacks**: pivot sensitivity, shorter for earlier signals, longer for cleaner ones.
- **Show HTF PO3**, **Candles to Show**, **Right Offset**: control the projection block and its history.

## Frequently Asked Questions

### When is a signal considered confirmed?

HTF patterns are evaluated only on completed higher timeframe candles and drawn as the next HTF candle opens, so there are no mid-bar pattern detections and a printed pattern does not change. RSI divergences are confirmed a set number of bars after the pivot (Pivot Right Lookback, 5 by default) and drawn back at the pivot bar; a divergence is final once that confirming bar closes.

### I only want the candle projection. Is there a dedicated tool?

Yes. [HTF PO3](/library/indicator/htf-po3/) is the standalone build of that module, with the same origin-line mapping and running delta but no pattern or divergence detection layered on top.

### How do I get HTF Reversal Divergences?

It is one of the free tools in the LuxAlgo Library. This page also pipes it through to Quant, our coding agent, when you want to experiment on live data right away. You can also copy the source code from this page and run it anywhere Pine Script® runs.