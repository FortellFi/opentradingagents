The **Swing Breakout Sequence** indicator detects a five-point pattern in which two failed breakouts from a swing zone load pressure for a successful third attempt. The sequence turns on a [liquidity sweep](/library/concept/liquidity-sweep/): after the second failed attempt, price pulls back into the zone to take out the liquidity resting at the first pullback, and a reversal pattern forming there completes the setup. Points, paths, and zones are drawn directly on the chart, built for traders scalping directional price action.

## How to Trade the Swing Breakout Sequence?

- **Point 1**: the first breakout attempt outside the swing zone, where early entrants are often trapped.
- **Point 2**: the pullback that follows, back inside the zone.
- **Point 3**: a second attempt beyond Point 1 that also fails.
- **Point 4**: a deeper pullback targeting the liquidity at Point 2.
- **Point 5**: a reversal pattern, such as a double top or bottom, printing at Point 4 completes the sequence.

A completed sequence anticipates the third attempt: traders caught offside at Points 1 and 3 tend to flip their positions, and that unwinding can drive the final [break of structure](/library/concept/break-of-structure/) out of the zone.

## Swing Breakout Sequence Settings

- **Swing Length**: candles needed to confirm a swing high or low; larger values build zones from more substantial swings.
- **Internal Length**: candle count for internal highs and lows; keep it at or below Swing Length, with smaller values tracking the minor swings inside the zone.
- **Point 4 Beyond Point 2**: keeps only sequences where Point 4 extends past Point 2.
- **Show Point 5** and **Require Equal H/L at Point 5**: toggle final-stage detection and tune the double top/bottom threshold, where higher values admit more sequences.
- **Show Sequence Path**, **Show Boxes**, **Show Lines**: control the connecting path, color-coded boxes, and per-point horizontal lines.

## Frequently Asked Questions

### Can it flag setups before they complete?

Partly. Point 4 is always required, but turning off **Show Point 5** lets the indicator surface sequences that have reached Point 4 without the final double top or bottom, so a zone can be monitored while its last stage is still forming.

### What separates this from a swing failure signal?

A swing failure is a single rejection: one wick poking through a level before settling back within range. The Swing Breakout Sequence tracks a five-point campaign of two failures and a reversal, describing the whole battle for a zone; run it beside the [Swing Failure Pattern (SFP)](/library/indicator/swing-failure-pattern-sfp/) when you want both reads.

### Is the Swing Breakout Sequence free to use?

Yes, it is part of the free LuxAlgo Library. You can also run and backtest it in Quant, our coding agent, directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.