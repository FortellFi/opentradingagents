The **Structural Leg Profiler** connects market structure to the volume that built it. Its ATR-based swing detection confirms each bullish or bearish leg much as a zigzag confirms pivots, then constructs a volume profile for that specific move from lower-timeframe data. Every leg carries a net delta label, with its total volume and point of control (POC) in the label's tooltip, so you can see whether a swing was broadly supported or thin and vulnerable.

## How to Trade the Structural Leg Profiler?

- **Volume Gradient mode**: high-volume nodes stand out and the POC marks the leg's busiest price, a candidate pullback zone in bullish legs, resistance in bearish ones.
- **Delta mode**: green blocks show estimated net buying, red blocks net selling, split by where each lower-timeframe bar closed in its range, exposing who was in control inside the move.
- **Naked POC lines**: the two most recent untested POCs per leg direction project forward as dashed levels and terminate once price returns, ready-made levels without manual drawing.
- **Volume bubbles**: candles trading well above the 20-period average volume get flagged with a bubble sized by the spike, its volume and spike ratio shown on hover. Near a breakout they support continuation; at the end of an extended leg they can warn of exhaustion.

## Structural Leg Profiler Settings

- **ATR Period**: volatility lookback behind swing detection.
- **Swing Multiplier (ATR)**: leg sensitivity. Higher isolates major trend legs, lower captures micro-swings.
- **Max Profile Boxes**: vertical resolution of each profile.
- **Profile Alignment**: anchors profile bars Left, Right, or Center within the leg.
- **Extend Untested POCs**: projects the two most recent untested POCs of up legs and of down legs forward until price tests them.
- **Spike Threshold**: volume multiple of the 20-period average required to print a bubble.
- **Box Color Mode**: Volume Gradient or Delta coloring; **Show Volume Value Inside Boxes** prints each row's volume inside its profile box.

## Frequently Asked Questions

### What exactly is a naked POC?

It is the point of control of a completed leg that price has not yet revisited. The indicator extends it forward as a dashed line until the level is tested or crossed, at which point the line ends to keep the chart clean.

### How does it differ from Swing Volume Profiles?

Both anchor profiles to structure, but this build adds order-flow context: per-leg delta coloring, net delta labels, and volume-anomaly bubbles. If clean profiles on swings are all you need, [Swing Volume Profiles](/library/indicator/swing-volume-profiles/) is the leaner sibling.

### Does the Structural Leg Profiler cost anything?

No. It is a free LuxAlgo Library release. Add it to your chart from this page and everything, from delta profiles to naked POC projection, is included. You can also copy the source code from this page and run it anywhere Pine Script® runs.