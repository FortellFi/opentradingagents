**Sequencer** organizes price action into counted sequences: it tallies how many times price closes beyond the close of a set number of bars ago, and arranges those counts into two phases. The Preparation phase completes when N consecutive closes print below (bullish) or above (bearish) the close from the Comparison Period; that arms the Lead-Up phase, whose counts - not necessarily consecutive - must clear the corresponding prior lows or highs to finish the sequence.

## How to Trade the Sequencer?

- **Completed preparations (green/red)**: green highlights mark bullish preparations, red bearish. Completion stages the Lead-Up, though a reversal directly off a finished preparation is not uncommon.
- **Completed lead-ups (blue/orange)**: a finished bullish Lead-Up (blue) points to a potential reversal higher; a bearish one (orange) hints at a turn lower. The counts exist to flag trend exhaustion, not to confirm trends.
- **Completion levels**: the Preparation/Lead-Up Completion Levels setting plots the final step's price as a reference level, with Show Last capping how many stay visible.

Longer phase lengths target larger, more sustained reversals.

## Sequencer Settings

- **Preparation Phase Length / Lead-Up Phase Length**: how many qualifying closes each phase requires.
- **Comparison Period**: how many bars back each close is measured against.
- **Preparation Type**: Standard or Refined, with **Refined Preparation Steps** choosing the steps checked in refined mode.
- **Suspension / Steps**: when enabled, the final Lead-Up step only completes if its low (high for bearish) reaches the lowest (highest) close among the designated steps.
- **Apply Cancellation**: removes lead-ups invalidated by an opposing preparation.
- **Bullish / Bearish Preparation Levels + Show Last**: display completed preparation levels and cap how many appear.

## Frequently Asked Questions

### What does a completed Lead-Up actually tell me?
That price has pushed beyond its reference lows or highs enough times for the sequence to deem the move stretched. It is a heads-up for a possible reversal, strongest when read alongside your own structure or confirmation tools.

### Why use Refined preparations or Suspension?
Both tighten the count so fewer sequences qualify. Refined preparations only complete when the final step's low moves below the lowest low of the chosen steps (high above the highest high for bearish), and suspension only completes a Lead-Up when its final step's low reaches the lowest close of the designated steps (high reaches the highest close for bearish).

### How do I start using the Sequencer?
Access is free through the LuxAlgo Library, and Quant, our coding agent, can run and backtest it straight from this page. If you prefer a signal-first take on exhaustion counting, see [Reversal Signals](/library/indicator/reversal-signals/). You can also copy the source code from this page and run it anywhere Pine Script® runs.