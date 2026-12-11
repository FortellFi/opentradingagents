**Directional Matrix** condenses trend into a dashboard: it computes an SMA, TMA, WMA, and linear regression across a whole range of lengths and colors one cell per calculation: bullish when that average is rising, bearish when it is falling. Because the slope of a moving average is itself a trend condition, the grid amounts to dozens of trend votes cast at once, with the top-left cell reporting the bullish share.

## How to Trade the Directional Matrix?

- **Grid mostly bullish**: broad agreement across lengths and average types supports a trending long bias; a mostly bearish grid supports the opposite.
- **Top-left percentage**: the proportion of rising cells, a single consensus number to track as conditions shift.
- **Normalized Change Mode**: cells grade change intensity from 0 to 1 on a color gradient, separating decisive moves from drift.

The four columns corroborate each other in useful ways: a rising SMA means price exceeds its level from p bars ago, a rising WMA means price sits above an SMA of period p+1, and a rising REG means a WMA sits above an SMA of the same period. Read together, the matrix behaves like a moving average ribbon with the geometry stripped out: pure direction, no overlapping lines.

## Directional Matrix Settings

- **Maximum Length**: the top of the period range evaluated for all four indicators.
- **Minimum Length**: where the range starts.
- **Step**: the gap between consecutive periods. Smaller steps add rows and detail, larger steps keep the grid compact.
- **Src**: the data source feeding the calculations.
- **Normalized Change Mode**: replaces direction signs with normalized changes, scaled from 0 (lowest) to 1 (highest) within each column.
- A style block covers dashboard location and size, text/frame color, bullish and bearish cell colors, and cell transparency.

## Frequently Asked Questions

### How is this different from a moving average ribbon?

A ribbon such as the [GMMA MA Ribbon](/library/indicator/gmma-ma-ribbon/) draws its averages on the price chart so you read order and compression visually. Directional Matrix removes the lines entirely and reports each average's direction as a cell, which stays legible no matter how many lengths you track.

### What does Normalized Change Mode add?

Instead of a binary rising/falling cell, it shows the normalized first difference of each indicator, scaled 0 to 1 across the selected range. Values near 1 mark the strongest rise in that column and values near 0 the strongest fall (or the weakest rise when every length is rising), so you see how each length's change ranks against the others.

### How can I access the Directional Matrix?

The Directional Matrix is free to use, and Quant, our coding agent, can run it for you straight from its Library page. You can also copy the source code from this page and run it anywhere Pine Script® runs.