**DTFX Algo Zones** draws Fibonacci retracements automatically wherever market structure shifts, anchoring each zone between the broken swing point and the origin of the leg that broke it, fixed on the bar of the break. Zones appear only after a Break of Structure or Change of Character, so every level marks a place where a fresh trend leg may pull back and react: no hand-picked anchors, no stale drawings.

## How to Trade the DTFX Algo Zones?

- **Retrace holds inside the zone**: a bounce from a fib level backs the structure shift and the direction it implies.
- **Price slices straight through**: cutting the zone warns of weakness in the move (or simple noise), so demand further confirmation before committing.
- **Zone orientation**: bullish zones read 0 at the bottom and 1 at the top; bearish zones invert, keeping every level consistent with the direction of the shift.

Swing points that trigger shifts are marked with shapes on the chart, and each zone extends as a candidate reversal or continuation area. On busy charts, showing only recent zones and cleaning up overlap keeps the picture decisive rather than cluttered.

## DTFX Algo Zones Settings

- **Structure Length**: the swing length used to detect the market structure shifts that spawn zones.
- **Show Last**: how many recent retracement zones stay plotted (requires Display All Zones to be off).
- **Display All Zones**: overrides Show Last and keeps the full zone history for review.
- **Zone Display**: focus on bullish zones, bearish zones, or both.
- **Clean-Up Level Overlap**: reduces overlap between adjacent zones and levels.
- **Fib Levels**: up to five levels per zone, each with configurable value, style, and display.

## Frequently Asked Questions

### What creates a new zone?

A confirmed market structure shift: when price breaks above or below a key swing point, the script draws a retracement spanning the leg that produced the break, from its origin to the broken swing, fixed on the bar of the break. That filter keeps levels tied to meaningful structural events instead of every minor swing.

### Can I see the structure calls themselves?

Yes. Pair it with the [Market Structure CHoCH/BOS Fractal](/library/indicator/market-structure-choch-bos-fractal/) build, which labels the underlying events directly. Watching the label and the resulting zone together makes the sequence easy to audit.

### How do I access DTFX Algo Zones?

It is free on the LuxAlgo Library, and you can experiment with it in Quant, our coding agent, directly from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.