**Triangular Momentum Oscillator & Real Time Divergences** exploits the smooth properties of a triangular moving average to do what noisier oscillators cannot: confirm divergences as they form. Because the output is smooth, a top or bottom registers the instant its first difference crosses zero (no waiting on pivot confirmation), and the indicator draws connecting lines whenever price and momentum disagree.

## How to Trade the Triangular Momentum Oscillator & Real Time Divergences?

- **Divergence lines**: consecutive oscillator tops or bottoms moving against price flag potential reversals while the setup is still forming.
- **Oscillator direction**: a rising value reads as an uptrend, a declining one as a downtrend, a trend gauge that works even when no divergence is present.
- **Correlation coloring**: with the correlation option enabled, red segments mark negative price/oscillator correlation, the spots where the two move in opposition and reversals tend to brew.

Longer settings filter out short-term variation and surface longer-term shifts. The trade-off is honest: the smoothness that makes divergences legible also introduces some lag, so treat signals as context for a decision rather than precision triggers.

## Triangular Momentum Oscillator & Real Time Divergences Settings

- **Length**: the oscillator period; higher values produce a smoother output.
- **Src**: the input source for the calculation.
- **Show Lines** (enabled by default): draws the lines connecting consecutive tops and bottoms when a divergence is detected.
- **Color Based On Price/Oscillator Correlation**: recolors the oscillator by its correlation with price, with red indicating negative correlation.

## Frequently Asked Questions

### How can divergences be detected in real time?

Most divergence tools wait several bars for a pivot to confirm. Here the oscillator is smooth enough that tops and bottoms are declared when the first difference crosses zero, so the divergence line appears while the move is still tradeable.

### Can I cross-check its signals?

A second, independent divergence source strengthens the case. The [OBV Divergence](/library/indicator/obv-divergence/) tool works from a volume stream, so agreement between the two means price and volume are telling the same reversal story.

### Does the Triangular Momentum Oscillator cost anything?

No. It is one of the free builds on the LuxAlgo Library. You can also hand it to Quant, our coding agent, straight from this page to see how its real-time divergence calls have stacked up historically. You can also copy the source code from this page and run it anywhere Pine Script® runs.