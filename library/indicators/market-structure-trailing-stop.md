The **Market Structure Trailing Stop** hands exit management to the market's own skeleton. Within the wider family of trailing methods, it is a structure-driven design: whenever a change of character (CHoCH) or, optionally, any break of structure (BOS) is detected from pivot-based swing points, the stop resets to the prior trend's high or low, then converges toward price at a pace you control. Structure lines can be drawn alongside, keeping the logic visible on the chart.

## How to Trade the Market Structure Trailing Stop?

- **Ride trends on structure**: in uptrends the stop rises by the Increment Factor % of each new trailing-maximum extension; downtrends mirror the logic on trailing minimums.
- **Secondary exits and S/R**: if structure times your entries, the trailing level doubles as an exit trigger or a support/resistance reference.
- **Cut premature stop-outs**: lower the Increment Factor % so the stop converges more slowly and gives volatile pullbacks room to breathe.
- **Read the lines**: CHoCH lines are dashed and BOS lines dotted, so you always know which event reset the stop.

## Market Structure Trailing Stop Settings

- **Pivot Lookback**: length used to detect the swing points the structure (and therefore the stop) is built from.
- **Increment Factor %**: convergence speed toward price; smaller values trail looser, larger values tighten faster.
- **Reset Stop On**: reset on CHoCH only, or on both CHoCH and BOS occurrences.
- **Show Structures**: toggles the market structure lines on the chart.

## Frequently Asked Questions

### How is this different from a classic structure stop?

A classic structure stop sits behind one confirmed swing until the next one forms. This build also converges toward price between structure events, moving by the Increment Factor % of each new trailing extreme of the close, so protection tightens as the trend extends and holds flat while the market pauses.

### What should I pair it with for targets?

The [Market Structure Targets Model](/library/indicator/market-structure-targets-model/) projects objectives from the same CHoCH/BOS vocabulary. Run together, one defines where to take profit while the other guards the open trade, both ends of structure-based management covered.

### How can I access the Market Structure Trailing Stop?

It is free to use through the LuxAlgo Library. If you want to pressure-test structure-based exits, you can load it straight into Quant, our coding agent, from the indicator page. You can also copy the source code from this page and run it anywhere Pine Script® runs.