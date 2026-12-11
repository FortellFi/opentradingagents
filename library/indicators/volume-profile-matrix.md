**Volume Profile Matrix** reworks the classic volume profile by adding calculation intervals: rather than one histogram spanning the whole window, the lookback is divided into columns, each carrying its own row-by-row volume reading. Cells are color-graded by activity: warmer hues flag heavier trade, red marks significant action, and the single busiest cell in the grid is highlighted yellow, so areas of interest can be watched moving through time instead of being flattened into one silhouette.

## How to Trade the Volume Profile Matrix?

- **Warm cells**: concentrations of trading activity that repeatedly attract price, frequent areas of interest for entries, exits, and reaction trades.
- **Per-column point of control**: each interval marks its estimated heaviest price level; a chain of these stepping directionally shows acceptance migrating with the move.
- **Projected level**: the grid's highest-volume level extends to the most recent bar, keeping the dominant reference visible where trading happens now.

Because intervals are recalculated as data arrives, the matrix may repaint and back-paint. Treat it as a liquidity map for locating recurring areas of interest rather than as a bar-by-bar trigger.

## Volume Profile Matrix Settings

- **Lookback**: how many recent bars feed the calculation. Short for tactical reads, long for structural context.
- **Columns**: the number of vertical intervals the window is split into.
- **Rows**: the number of horizontal intervals per column, setting the grid's price granularity.

## Frequently Asked Questions

### Why does the Volume Profile Matrix repaint?

The grid recalculates its intervals as new bars arrive, adjusting historical cells so the picture reflects the true volume dynamics over time. That honesty about history is also why it back-paints.

### How does it compare with a swing-anchored profile?

The matrix slices time evenly, which suits periodic, session-style analysis. [Swing Volume Profiles](/library/indicator/swing-volume-profiles/) instead build their distributions around market swings, following structure rather than the clock.

### How can I access the Volume Profile Matrix?

It's available free on the LuxAlgo Library, and from this page you can run it in Quant, our coding agent, with no subscription required. You can also copy the source code from this page and run it anywhere Pine Script® runs.