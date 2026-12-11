**Pure Price Action ICT Tools** detects the working set of PD arrays (market structures, order and breaker blocks, buyside and sellside liquidity, liquidity voids, and swing points) from price patterns alone. No length inputs to tune: short-term swings come straight from the surrounding highs and lows, intermediate and long-term swings are built recursively from them, and every module keys off that hierarchy. Two traders on the same chart get the same map.

## How to Trade the Pure Price Action ICT Tools?

- **MSS labels**: a market structure shift (this script's label for a change of character) prints when price turns against an established trend, early notice of a possible sentiment shift.
- **BOS events**: a break of structure past a prior swing reinforces the prevailing trend.
- **Order and breaker blocks**: zones of concentrated buying or selling, references for support, resistance, and reversal reads.
- **Liquidity levels and voids**: buyside and sellside levels mark where orders cluster; voids are thin stretches price tends to cross quickly.

No single event is conclusive: a structure label can just as easily resolve into a liquidity grab or consolidation, so confirm with additional context before acting.

## Pure Price Action ICT Tools Settings

- **Detection** (per module): the swing significance driving each feature (short-term, intermediate-term, or long-term).
- **Last Bullish Blocks / Last Bearish Blocks**: how many recent order/breaker blocks stay on the chart.
- **Use Candle Body**: build block zones from candle bodies instead of full ranges.
- **Margin** and **Visible Levels**: sensitivity and count for liquidity levels.
- **Threshold Multiplier** and **Mode**: liquidity-void detection against a 200-period ATR, over recent bars or full history.
- **Display**: per-module visibility, labels, line styles, and label sizes.

## Frequently Asked Questions

### Why are there no numeric length settings?
Every detection is pattern-based: swing points are defined by the highs and lows around them, and higher ranks derive from lower ones. That removes subjective tuning and anchors the analysis to market dynamics rather than user bias.

### Can I trade MSS and BOS labels on their own?
Treat them as context rather than triggers. Both can mark liquidity zones or consolidation instead of clean reversals or continuations, so pair them with the blocks, liquidity levels, and your own confirmation before executing.

### How do I access it, and is there a lighter version?
It is free to add from the LuxAlgo Library, and from this page Quant, our coding agent, puts it straight to work. If you only need structure labels, [Pure Price Action Structures](/library/indicator/pure-price-action-structures/) carries that module alone. You can also copy the source code from this page and run it anywhere Pine Script® runs.