Volatility contracts before it expands, and **NR4 & NR7 with Breakouts** is built on exactly that rhythm. The indicator scans for NR4 and NR7 narrow-range bars (bars whose high-low span is tighter than the three or six bars before them) then boxes each one and extends its range with lines, so a coiled market is visible the moment it forms.

## How to Trade the NR4 & NR7 with Breakouts?

- **Marked zone and range lines**: a fresh narrow-range bar defines the exact levels to set limit orders and frame risk around.
- **Breakout signal**: fires when a candle closes outside the detected range, stamping the direction of the breakout; signals key off the most recent pattern until a new one appears.
- **Reset at the Range Mean**: after a signal, the logic pauses until price revisits the range's mean, preventing repeat triggers from a single pattern.

Every NR7 is by definition also an NR4, though not the reverse, so the pattern selection decides which bars set the range and its breakout levels: NR7 alone skips bars that are only NR4. These formations were historically studied on daily bars; the indicator can generate them from any timeframe above your chart's, and choosing that timeframe deliberately preserves the pattern's meaning.

## NR4 & NR7 with Breakouts Settings

- **Timeframe**: the timeframe scanned for NR4 and NR7 patterns. Set it higher than the chart's own.
- **Pattern Type**: choose which patterns to visualize, NR4, NR7, or both.

## Frequently Asked Questions

### Why did switching from NR7 to NR4 not change the detected range?

Because NR7 bars are a subset of NR4 bars: the narrowest bar of seven is automatically the narrowest of four. NR4 detects every NR7 bar plus the bars that are only NR4, so the range stays the same while the latest narrow-range bar is also an NR7, and moves, with its breakout levels, when a newer NR4-only bar appears. NR4 and NR4/NR7 detect the same bars; NR4/NR7 only colors NR7 boxes separately.

### What pairs well with the narrow-range setup?

The pattern set traces back to Toby Crabel, the same research lineage as the opening range breakout, and the [Ultimate Opening Range Breakout](/library/indicator/ultimate-opening-range-breakout/) applies a session-anchored take on the same contraction-then-resolution premise. Layering other market data over the signals for confirmation refines entries further.

### How can I access NR4 & NR7 with Breakouts?

It is free to everyone in the LuxAlgo Library. It also runs in Quant, our coding agent, so you can backtest the breakout logic straight from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.