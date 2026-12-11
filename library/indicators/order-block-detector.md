**Order Block Detector** finds the footprints that phased, large-scale order execution leaves on lower timeframes, plotting order blocks around confirmed volume peaks. Because every zone is anchored to a volume pivot rather than a visual guess, the blocks mark prices where orders demonstrably concentrated, natural support and resistance for entries and exits.

Zone construction follows a deliberate take on order block anatomy: bullish blocks, detected in uptrends, span the price low to the median; bearish blocks, detected in downtrends, span the median to the high, with an average level plotted through each zone. Mitigated blocks are hidden automatically so only live zones remain.

## How to Trade the Order Block Detector?

- **Bullish order block below price**: treat the zone as support and watch for longs on a return into it.
- **Bearish order block above price**: a resistance zone for shorts or profit-taking.
- **Average level**: the median of each block acts as its balance point. Reactions there carry extra weight.
- **Alerts**: notifications are available for the creation and mitigation of both bullish and bearish blocks.

Keep in mind that detection is retrospective: a volume peak only confirms after *Volume Pivot Length* bars, so blocks are drawn in hindsight by design.

## Order Block Detector Settings

- **Volume Pivot Length**: lookback of the volume pivot detection; lower values confirm peaks sooner and surface more order blocks.
- **Bullish OB**: how many recent unmitigated bullish blocks stay visible.
- **Bearish OB**: the same display cap for bearish blocks.
- **Mitigation Methods**: "Wick" retires a block when a wick trades beyond it; "Close" waits for a close beyond the zone.
- **Average Line Style & Width**: appearance of the average level.

## Frequently Asked Questions

### Should I use Wick or Close mitigation?
"Wick" reacts to any excursion through the zone, retiring blocks aggressively, while "Close" tolerates wicks and only invalidates on a decisive close beyond. Pick by how you treat wicks in your own analysis: strict invalidation or stop-hunt tolerance.

### How is this different from Order Blocks & Breaker Blocks?
This build anchors zones to volume pivots and clears them at mitigation. [Order Blocks & Breaker Blocks](/library/indicator/order-blocks-breaker-blocks/) detects blocks from swing points instead and keeps a broken zone on the chart as a breaker, so the two suit different workflows.

### Is the Order Block Detector free?
Yes. It's a free LuxAlgo indicator. You can load it into Quant, our coding agent, straight from this page to test how its zones behave on your market. You can also copy the source code from this page and run it anywhere Pine Script® runs.