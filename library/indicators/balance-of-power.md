**Balance of Power** grades which side controlled each candle, dividing the close-minus-open distance by the bar's full high-low range for a bounded reading between -1 and +1. A bar that runs open-at-low to close-at-high prints +1; one finishing back at its open prints 0 however far it ranged. Grading each bar against its own range keeps the scale steady across volatility regimes, using nothing but price. The build plots the standard raw series by default, with an optional simple moving average for regime reading, nothing more.

## How to Trade the Balance of Power?

- **Smoothed BOP holding above zero**: buyers keep winning the closes bar after bar, a persistent-control regime favoring the long side. Below zero, the mirror read.
- **Zero-line crossings of the smoothed series**: control changing hands; expect whipsaw whenever the line hovers near zero in rotational conditions.
- **Raw BOP near +1 on a breakout bar**: the session finished at full strength instead of fading into a wick, a useful entry-bar filter, though it says nothing about follow-through.
- **New price highs while smoothed BOP sinks toward zero**: each push is being won by a thinner margin, a divergence worth respecting.

The raw series changes character bar to bar, so regimes are read on the smoothed line while the raw value serves as a per-bar filter. The Zero Cross Up and Zero Cross Down alert conditions track whichever series is plotted, raw or smoothed.

## Balance of Power Settings

- **Smoothing** (default disabled): replaces the raw single-bar value with a simple moving average of it, from who won each bar to which side has been winning lately.
- **Length** (default 14): the averaging window when smoothing is enabled. Shorter flips regimes quickly and noisily, longer holds a steadier but later verdict.

## Frequently Asked Questions

### Should I read the raw or the smoothed line?

Both, for different jobs. The raw value is a bar-quality check: demanding a strongly positive reading on an entry bar keeps signals pointed at decisive closes instead of hollow, wick-heavy prints. The smoothed line is the regime tool, read against zero; the default plots the raw series.

### How does Balance of Power differ from volume-based pressure tools?

It needs no volume input, so it works where volume data is missing or unreliable, and where volume exists it gives a second opinion from entirely different raw material, free to agree or disagree with flow-based measures.

### What is the indicator's blind spot?

It measures control, not importance: a decisive close on a tiny inside bar and one on a huge breakout bar both print near +1, because each bar is normalized against itself. Significance has to come from context: structure, location, or a volatility measure read alongside.