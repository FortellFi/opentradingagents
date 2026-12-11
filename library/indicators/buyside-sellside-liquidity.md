**Buyside & Sellside Liquidity** maps the resting-order geography at the heart of ICT trading: buy-side liquidity pooled above prior highs where short sellers' stops accumulate, and sell-side liquidity beneath prior lows where long stops rest. The indicator marks these levels, shades configurable zones around them, and detects liquidity voids (optional, off by default): stretches price leapt through in a three-bar gap wider than the 200-bar ATR, which tend to get filled eventually.

## How to Trade the Buyside & Sellside Liquidity?

- **Reversal at liquidity**: price reaching a level often takes the resting orders and retreats toward the opposite extreme, the sweep-and-fade read.
- **Continuation on breach**: once a zone is decisively traded through, the market may keep running in the breakout's direction.
- **Voids as magnets**: bullish and bearish voids mark one-sided displacement, and a return to fill them is a common target idea.
- **Alerts**: notifications for newly detected levels and for breaches keep the map working while you are away.

These readings follow ICT concepts by Michael J. Huddleston, which do not always coincide with other methodologies. Treat the levels as context feeding your own execution rules.

## Buyside & Sellside Liquidity Settings

- **Detection Length**: the lookback used to qualify liquidity levels.
- **Margin**: controls detection sensitivity.
- **Buyside / Sellside Liquidity Zones**: zone display with adjustable margins and colors for each side.
- **Mode**: *Present* covers the last 500 bars, *Historical* processes all available data.
- **Visible Levels**: caps how many levels and zones remain on the chart.

## Frequently Asked Questions

### What actually sits at these levels?

Concentrations of resting orders: the stops of short sellers above old highs and of longs below old lows. The indicator's job is making those pools visible in advance, so you can anticipate which one price is drawing toward instead of discovering it after the sweep.

### What are liquidity voids?

Abrupt one-directional runs that leave a stretch of price barely traded, shaded in separate bullish and bearish colors on the chart. If imbalances are your primary interest, [Liquidity Voids (FVG)](/library/indicator/liquidity-voids-fvg/) devotes an entire display to them, while this build keeps voids alongside the liquidity levels.

### How do I access Buyside & Sellside Liquidity?

Free, from this LuxAlgo Library page. No subscription needed. The same page lets you run it inside Quant, our coding agent, to explore how the levels behave on your instrument. You can also copy the source code from this page and run it anywhere Pine Script® runs.