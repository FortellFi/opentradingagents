**ICT Implied Fair Value Gap (IFVG)** auto-detects the implied fair value gap: a three-candle pattern whose oversized central body and pronounced flanking shadows betray an imbalance that never shows up as actual empty space on the chart. Where standard fair value gaps are read straight off candle extremes, the implied version is measured from the average of the two adjacent candles' shadows, and this build can extend that average forward until the next equivalent formation appears, turning every detection into a dynamic support or resistance level.

## How to Trade the ICT Implied Fair Value Gap (IFVG)?

- **Bullish IFVG**: the highlighted zone gives returning price a place to find support, a reference area for planning longs.
- **Bearish IFVG**: within a downtrend the zone acts as potential resistance, framing short entries on the retest.
- **Extended averages**: with the average projected forward, older IFVGs become longer-term support/resistance lines that stay live until a new formation replaces them.

Detection is rule-based on both sides: the central candle body must exceed its neighbors, the wicks of the first and third candles must overlap, so no regular gap exists, and both flanking shadows must exceed a user-set percentage of the latest candle's range.

## ICT Implied Fair Value Gap (IFVG) Settings

- **Shadow Threshold %**: the minimum size of each flanking shadow as a percentage of the latest candle's range (default 30). Raise it to keep only the most pronounced imbalances; lower it to catch more formations.
- **IFVG Extension**: how many bars each highlighted area extends to the right of its formation.
- **Extend Averages**: keeps projecting a zone's average until the next corresponding IFVG is detected, the option to enable for longer-term support/resistance work.

## Frequently Asked Questions

### How is an implied fair value gap different from a regular FVG?
A regular gap needs the first and third candles' extremes to leave genuinely untraded space; an implied one has overlapping wicks, with long opposing shadows pointing into a dominant central body. For classic gap coverage, including opening gaps and volume imbalances, the [Imbalance Detector](/library/indicator/imbalance-detector/) handles those detections.

### Does the indicator include alerts?
Yes. Alerts are available for both bullish and bearish IFVG formations, so new imbalances can flag themselves without you watching the chart bar by bar.

### How can I access the ICT Implied Fair Value Gap (IFVG)?
It is free in the LuxAlgo Library. You can also load it into Quant, our coding agent, straight from this page to test it on your own markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.