**Rolling Segment** plots a segmented trend line that deliberately refuses to behave like a moving average: it fixes a linear slope (the ATR divided by the active slope length) and holds it frozen until the market state changes. Green segments mark bullish conditions, red segments bearish, and a gradient fill between price and the line shows how far the move has stretched from its reference path.

State means two things: trend direction and speed mode. The ATR scaling the slope refreshes only when a reversal confirms, when a speed-mode change triggers, or on the initial calculation, which is why segments stay straight and readable.

## How to Trade the Rolling Segment?

- **Segment color**: green for bullish, red for bearish, the simplest trend-bias filter available.
- **Triangle markers**: a bullish triangle prints below the segment when a new uptrend begins, a bearish one above it when a downtrend takes over, each confirmed by an ATR-scaled move against the prior trend.
- **Fast mode engaging**: price stretching past the Fast Threshold flips the line steeper, evidence momentum is genuinely expanding.
- **Persistent overextension**: if price keeps pulling away even after Fast mode engages, the move may be overheating; watch for pullback or mean-reversion risk.

A shallower segment means Slow mode is active or the ATR was low when the slope last reset, a cue to stand down on trend entries until expansion returns.

## Rolling Segment Settings

- **Fast Slope Length**: slope speed during strong trends; lower values track momentum more aggressively.
- **Slow Slope Length**: slope in normal conditions; higher values keep the line flatter and calmer.
- **ATR Length**: lookback for the ATR that scales both the slope and the thresholds.
- **Fast Slope Threshold (ATR Multiplier)**: how far price must run from the segment before Fast mode engages.
- **Reverse Threshold (ATR Multiplier)**: how far price must move against the trend before a reversal confirms.

## Frequently Asked Questions

### Is the Rolling Segment just a disguised moving average?

No. A moving average recalculates every bar and continually reshapes; this line freezes its slope between state changes, advancing at a constant volatility-scaled pace until a reversal or speed switch resets it.

### How does it compare with the Rolling Trendline?

[Rolling Trendline](/library/indicator/rolling-trendline/) projects a regression slope inside ATR zones and re-anchors on statistical breaks, while Rolling Segment switches between two fixed slopes and marks reversals with triangles. Both are adaptive trend lines; this one favors readability, that one favors structure.

### Do I need a subscription to use it?

No. Rolling Segment is free on the LuxAlgo Library. You can also copy the source code from this page and run it anywhere Pine Script® runs.