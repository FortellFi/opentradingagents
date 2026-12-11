**Liquidity Delta Profiler** draws the liquidity map and then looks inside it. Swing highs seed buy-side liquidity (BSL) zones and swing lows seed sell-side (SSL) zones, where stops, breakout orders, and trapped positions cluster. Each zone is split into four quadrants, and a slice-by-slice delta profile colors every quadrant by who was more aggressive there, with opacity scaling to the imbalance.

## How to Trade the Liquidity Delta Profiler?

- **BSL/SSL zones**: anticipate sweeps and reactions where resting orders cluster; a breakout attempt that fails at a zone is the classic reversal setup.
- **Delta inside the zone**: price sweeping a BSL zone while strong sell delta builds near its top suggests sellers absorbing the move. A bearish reversal may be developing.
- **Reversal bubbles**: four sweep-signal types (absorption, exhaustion, divergence, and snapback rejection) print as bubbles with hoverable tooltips.
- **Zone Health**: the label estimates remaining liquidity as volume is consumed; a fresh zone carries more potential impact than a nearly spent one.

The dashboard scores each signal type over time: a win reverses within the Eval Window and holds onside for the Hold Time, filtering out sweeps that only leave a wick.

## Liquidity Delta Profiler Settings

- **Pivot Length**: the lookback/lookforward for swing detection. Shorter surfaces more zones, longer sticks to major structure.
- **Max Zones per Type**: caps active and historical zones kept on the chart.
- **Show Swept Zones / Filter Overlapping Zones**: keep breached zones visible (dashed) and, when zones overlap, keep only the most extreme one (the highest for BSL, the lowest for SSL).
- **Zone Volume Capacity**: average-volume multiplier for how much a zone can absorb before reading as consumed.
- **Enable Reversal Detection / Show Zone Decay**: toggle the signal bubbles and the health labels.
- **Eval Window (Bars)** and **Hold Time (Bars)**: the dashboard's reversal wait and required in-profit hold.

## Frequently Asked Questions

### What do ABS, EXH, DIV, and REJ mean?

ABS is absorption: aggressive orders at the zone's edge soaked up by opposing limit orders. EXH is a dry sweep, where the zone's outer quadrant holds under 10% of the zone's accumulated absolute delta; DIV is high volume into the edge without a close beyond it; REJ is a sweep closing back inside with delta pointing the other way.

### How does it differ from a simpler swing-liquidity tool?

[Liquidity Swings](/library/indicator/liquidity-swings/) concentrates on marking the levels themselves. The Delta Profiler keeps the levels but adds what happened inside them: quadrant delta, sweep-reversal signals, zone health, and the scoring dashboard.

### How can I get the Liquidity Delta Profiler?

It's free in the LuxAlgo Library. It also opens in Quant, our coding agent, from this page for testing. You can also copy the source code from this page and run it anywhere Pine Script® runs.