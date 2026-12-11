**QQE Weighted Oscillator** is LuxAlgo's build of QQE, a smoothed RSI paired with a trailing stop derived from that same RSI, plus a weighting stage that raises the effort required for the oscillator to cross its stop. With the RSI above the trailing stop, a higher Weight demands a more significant negative price fluctuation before a bearish cross prints; the output turns smoother and more cyclic as a result.

## How to Trade the QQE Weighted Oscillator?

- **Overbought / oversold reads**: stretch in the smoothed RSI flags conditions ripe for a turn, with the leading character of the oscillator giving early warning of potential reversals.
- **Trailing stop crosses**: the oscillator crossing its trailing stop marks a momentum shift. The weighting filters out the casual crosses.
- **Divergences**: as with a regular RSI, disagreement between price and oscillator can precede reversals.
- **Higher Factor values**: configure a longer-term trailing stop suited to medium- and long-horizon reads.

Because weighting suppresses marginal crossings, the line spends longer stretches on one side of its stop, useful for traders whose strategies favor consistency over reaction speed.

## QQE Weighted Oscillator Settings

- **Length**: the period of the RSI oscillator.
- **Factor**: multiplicative factor in the trailing stop calculation. Higher values track longer-term.
- **Smooth**: the smoothing level applied to the RSI.
- **Weight**: how heavily the RSI is weighted. More weight means crossings require larger moves.

## Frequently Asked Questions

### What does the weighting add over a classic QQE?
It scales the effort needed for the RSI to cross the trailing stop, so shallow wobbles no longer flip the signal. The trade-off is later confirmation in exchange for smoother, more cyclic output.

### What markets and settings should I start with?
It runs on stocks, forex, cryptocurrencies, and commodities alike. Defaults are a reasonable baseline; adjust Length and Weight to your market and style rather than hunting a universal number.

### Is it free, and what related oscillator should I know?
Yes, the QQE Weighted Oscillator is one of the Library's free tools, and it runs in Quant, our coding agent, right on this page. For an RSI that adapts its input rather than weighting its crossings, see the [Rainbow Adaptive RSI](/library/indicator/rainbow-adaptive-rsi/). You can also copy the source code from this page and run it anywhere Pine Script® runs.