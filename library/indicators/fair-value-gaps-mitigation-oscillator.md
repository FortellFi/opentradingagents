**Fair Value Gaps Mitigation Oscillator** condenses the state of recent fair value gaps into normalized Bullish, Bearish and Net lines. Instead of boxing imbalances on the price panel, it tracks a user-defined number of bullish and bearish gaps, measures how much of each remains unfilled, and scales the running total between +1 and -1, a direct reading of whether the market is defending its imbalances or repairing them.

## How to Trade the Fair Value Gaps Mitigation Oscillator?

- **Sustained high values**: bullish gap area is staying open. Demand keeps lifting price away from its inefficiencies, typical of a robust uptrend.
- **Deep negative values**: bearish gaps dominate and remain unfilled, the signature of an intensifying downtrend.
- **Readings near +1 or -1**: the entire lookback is either fully unmitigated in one direction or entirely mitigated in the opposite one: one-sided conditions at their most stretched.
- **Histogram bars**: each new gap prints a bar sized as its share of total outstanding gap width, with a 50% hash mark for reference. An outsized bar means a single displacement now dominates the picture.

Mitigation starts when price closes over, under, or within a gap, and the total falls by the mitigated percentage. Reading the line alongside the standard FVG behavior rules helps separate continuation conditions from a market busy repairing itself.

## Fair Value Gaps Mitigation Oscillator Settings

- **FVG Lookback**: how many bullish and bearish gap pairs stay in memory. Raise it to profile longer-term trend structure; lower it for a faster, more local read of gap behavior.

## Frequently Asked Questions

### What changes when I raise the FVG Lookback?

More gaps enter the calculation, so the oscillator leans toward the longer-term trend and any single gap matters less. Smaller values make it snap to recent displacement, at the cost of stability.

### How does this differ from the absorption indicator?

The [Fair Value Gap Absorption Indicator](/library/indicator/fair-value-gap-absorption-indicator/) follows one gap at a time on the price chart and reports its fill percentage. The oscillator aggregates a whole lookback of gaps into normalized Bullish, Bearish and Net lines, so each tool answers a different question: zone quality versus market state.

### How can I get the oscillator?

It is free in the LuxAlgo Library, and this page can launch it inside Quant, our coding agent, if you want to backtest how its readings line up with your entries. You can also copy the source code from this page and run it anywhere Pine Script® runs.