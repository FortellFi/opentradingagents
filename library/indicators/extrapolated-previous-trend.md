**Extrapolated Previous Trend** fits a linear regression to the last completed interval and extends that line across the current one. The bet is persistence: if trend sign and slope tend to carry from one interval to the next, the projection becomes a usable forecast, and because every coefficient is computed on an already-closed interval, the model is immune to lookahead bias by construction.

## How to Trade the Extrapolated Previous Trend?

- **Projected line as forecast**: when persistence runs high, trade in the direction of the extrapolated slope and let the line define the expected path.
- **Line as support or resistance**: even when the new interval disagrees with the old one, the projection often behaves like a pre-drawn trendline where reversals and continuations resolve.
- **Persistence dashboard**: separate readings for uptrends and downtrends. High values mean successive intervals keep reinforcing each other, while low values warn that projections are flipping and a reversal mindset pays better.

Under the hood the indicator is a segmented linear model, a(n)t + b(n) for each interval n, whose coefficients come strictly from the previous segment. The steadier those coefficients stay over time, the more literally the projection can be taken.

## Extrapolated Previous Trend Settings

- **Timeframe**: the interval each trend is fitted on and projected from. Larger intervals track slow structural trends; smaller ones re-anchor the projection more frequently for faster tactical reads.

## Frequently Asked Questions

### What does the persistence value actually measure?

It scores how consistently segmented trends repeat between intervals, tracked separately for up and down moves. A high reading supports trading the projection as continuation; a low one says recent projections have been failing and reversals deserve more respect.

### How does this differ from an ordinary regression fit?

A standard segmented regression fits the data you are currently watching, so its line adjusts as the segment evolves. This tool freezes the previous interval's fit and projects it forward, related in spirit to [Periodic Linear Regressions](/library/indicator/periodic-linear-regressions/), but built to forecast rather than describe.

### Is the Extrapolated Previous Trend free?

Yes. It lives in the free LuxAlgo Library, and this page can open it directly in Quant, our coding agent, for testing across intervals and markets. You can also copy the source code from this page and run it anywhere Pine Script® runs.