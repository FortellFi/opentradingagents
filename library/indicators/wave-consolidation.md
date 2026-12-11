**Wave Consolidation** turns raw swings into a market-profile view: whenever a move establishes a higher-high or lower-low, the indicator runs a market profile over that move (a volume profile when Volume-Based Calculations is on) and builds a zone that behaves like a compact trading range, anchored on the profile's point of control. Zone width expands from the POC until profile rows fall below the profile's average, and overlapping zones merge into one so range-bound stretches stay readable instead of piling up.

## How to Trade the Wave Consolidation?

- **Rejection**: a swift retreat from a zone suggests price found the area over- or under-valued, raw material for reversal setups.
- **Breakthrough**: acceptance through a zone can start fresh momentum; in strong trends, zones left by minor swings become natural profit-taking targets.
- **Consolidation**: price holding inside a zone signals balance, opening range plays between its edges.

Each zone marks historical interaction, so retests treat them as support and resistance zones. When price mitigates a zone by crossing it against its bias, the zone collapses to a single dotted line at the edge price closed beyond and remains until the next higher-high or lower-low swing builds a zone, a last look at the level before deletion.

## Wave Consolidation Settings

- **Display Structure**: toggles visibility of the swing structure behind the zones.
- **Structure Length**: the length used to identify swings; higher values favor larger, slower structures.
- **Volume-Based Calculations**: switches the underlying profile to a volume-oriented calculation.
- **Display Count**: how many bullish and bearish zones stay on the chart.
- **Multiplier** (default 0): places the threshold that sets zone edges this many standard deviations above the profile's average. Raise it for tighter zones.
- **Display Average Lines**: shows or hides each zone's mid-line.

## Frequently Asked Questions

### Are these the same as volume profile value areas?
Related, but not identical. Each zone spreads outward from its point of control, stopping where row values dip below the profile's average (a fixed inclusion threshold) rather than targeting a set percentage of total volume, so they hug concentration more tightly than a classic value area.

### How does it differ from a range detection tool?
The [Range Detector](/library/indicator/range-detector/) hunts for sideways containment itself, while Wave Consolidation profiles each directional move and highlights where its volume clustered. Use the former to find balance, this tool to see the levels a trend leaves behind.

### How can I start using Wave Consolidation?
It is free on the LuxAlgo Library. Add it to a chart straight from this page. Free tools can also be loaded into Quant, our coding agent, if you want to study zone behavior systematically. You can also copy the source code from this page and run it anywhere Pine Script® runs.