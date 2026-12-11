**Liquidity Swings** turns swing points into a measured map of resting orders: every qualifying swing high and low becomes a zone labeled with the volume accumulated inside it, widening by one bar for each revisit. Prior extremes are natural gathering points for stops and pending entries (the market's liquidity pools), and this tool shows which of those zones actually attracted participation.

It is descriptive by design. Swing points confirm only after the lookback period completes, so every element draws in retrospect, ideal for framing levels and studying behavior rather than firing live signals.

## How to Trade the Liquidity Swings?

- **High-volume swing zone**: an accumulation or distribution area on lower timeframes; expect it to matter again as support or resistance.
- **Broken swing high (dashed line)**: the buy-side liquidity above it has been taken, a sign of potential bullish momentum.
- **Broken swing low (dashed line)**: sell-side liquidity consumed, hinting at bearish momentum ahead.
- **Filtered map**: raise the volume or count threshold so only the most significant zones survive on the chart.

## Liquidity Swings Settings

- **Pivot Lookback**: the period used to detect pivot points; swings confirm after this many bars.
- **Swing Area**: "Wick Extremity" measures from the wick to the nearer of close/open, while "Full Range" uses the entire candle range.
- **Intrabar Precision**: uses intrabar data so the volume accumulated inside each zone is measured more precisely.
- **Filter Areas By**: "Count" hides areas visited fewer times than your threshold; "Volume" hides areas below your volume threshold.
- **Swing High / Swing Low / Labels Size**: display toggles for each side plus label sizing.

## Frequently Asked Questions

### Can I use Liquidity Swings for real-time entries?

No. It is intended for analysis and strategy design. Because pivots are confirmed after the Pivot Lookback period, labels appear with delay, which makes the tool descriptive rather than a live signal generator.

### What should I pair it with for deeper volume context?

[Swing Volume Profiles](/library/indicator/swing-volume-profiles/) is the natural companion: rather than one accumulated total per zone, it details how volume is distributed across each swing range, helpful when judging the quality of a level.

### How do I get the Liquidity Swings indicator?

It's free through the LuxAlgo Library, no subscription needed. From this page you can also open it inside Quant, our coding agent, to study how your filtered swing zones behaved across history. You can also copy the source code from this page and run it anywhere Pine Script® runs.