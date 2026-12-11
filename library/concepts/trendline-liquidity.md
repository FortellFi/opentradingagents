# Trendline Liquidity

A Smart Money Concepts / ICT concept (Liquidity concepts) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is trendline liquidity?

Trendline liquidity is the pool of resting orders that accumulates around a widely drawn [trendline](https://www.luxalgo.com/library/concept/trendline/). Because trendlines are among the most popular tools in retail technical analysis, a clean, repeatedly touched line tends to attract predictable order flow: traders buying each touch of a rising support line commonly place stops just below it, and breakout traders place sell entries below the same line. The result is often a diagonal band of sell-side orders under a rising trendline, and the mirror image above a falling one, forming a diagonal [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/) rather than the horizontal pools formed by equal highs and lows.

The concept, emphasized in Smart Money Concepts and Inner Circle Trader (ICT) teaching, reframes the trendline from a barrier into a target. In this reading, the more obvious and more respected a trendline becomes, the more valuable it is to break, because the stops and pending orders stacked along it provide the counterparty volume a large participant needs. A frequent expression of this is the fake trendline break: price pierces the line, fills against the resting orders, and reverses, leaving breakout traders trapped in what is effectively a diagonal [false breakout](https://www.luxalgo.com/library/concept/false-breakout/).

Traders care because the idea inverts a common habit. Instead of joining the third touch of a textbook trendline, liquidity-focused traders ask who is positioned along that line and where their stops sit, then watch for the sweep of those orders as a potential entry in the opposite direction of the break.

## How to identify trendline liquidity on a chart

The liquidity is proportional to how obvious the line is, so look for the trendlines everyone else is drawing.

1. Find a clean line with three or more respected touches on a widely watched timeframe; obscure lines on odd timeframes attract little order flow.
2. Infer the resting orders: below a rising support line sit stops from trendline buyers plus breakout sell orders, forming a diagonal band of sell-side interest.
3. Note that each successive touch adds participants, so a mature, frequently touched line typically carries more liquidity than a fresh two-touch line.
4. Watch the break itself: a sharp poke through the line that stalls quickly and reclaims it suggests a sweep of trendline liquidity rather than a genuine trend change.
5. Confirm with what follows: displacement back through the line and a structural shift in the sweep's direction distinguish a completed sweep from an actual breakdown.

## How traders use it

- As a reversal setup: traders wait for the trendline to be broken, watch the move fail, and enter on the reclaim, targeting the opposite side of the recent range with stops beyond the sweep's extreme.
- As a stop-placement guide: traders who do buy trendline touches place stops well beyond the obvious band just under the line, accepting worse risk-reward to avoid the most crowded [stop pocket](https://www.luxalgo.com/library/concept/stop-placement-vs-liquidity-pools/).
- As a filter on breakout trades: knowing that obvious trendline breaks frequently sweep and reverse, breakout traders demand follow-through, such as acceptance beyond the line and a retest, before trusting the move.
- As part of a liquidity map: trendline liquidity is weighed alongside horizontal pools to judge which side of the market offers the larger [draw](https://www.luxalgo.com/library/concept/draw-on-liquidity/). The honest caveat is that many trendline breaks are real, and no reliable rule identifies in advance which break is a sweep.

## Trendline liquidity vs adjacent liquidity concepts

- **Equal highs and lows as liquidity** (https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/): Equal highs and lows form horizontal pools at a fixed price. Trendline liquidity is diagonal: the pool migrates with each new touch, so the sweep level depends on when the break occurs, not just where.
- **Inducement** (https://www.luxalgo.com/library/concept/inducement/): Inducement is the general concept of engineered order flow that entices traders into positions whose stops become fuel. An obvious trendline is one of the most common inducement structures, since every touch recruits new participants.
- **False breakout** (https://www.luxalgo.com/library/concept/false-breakout/): A false breakout describes the failed break from the pattern trader's perspective. Trendline liquidity offers the mechanism: the break succeeded at its actual job of filling orders against the stops beneath the line.

## FAQ

### Does trendline liquidity mean trendlines are useless?

No. It means obvious trendlines serve two functions at once: they can guide trend-following entries and they accumulate the orders that make sweeps attractive. The concept adds a question, not a prohibition.

### How do I tell a trendline liquidity sweep from a real break?

Only after the fact with confidence. Sweeps tend to fail fast, reclaim the line, and print displacement in the opposite direction; real breaks show acceptance beyond the line and follow-through. Waiting for the reclaim or the retest is the practical compromise.

### Which trendlines carry the most liquidity?

The most visible ones: multi-touch lines on daily or 4-hour charts of liquid instruments, drawn the way most participants would draw them. A line only you can see holds only your orders.

### Is trendline liquidity an ICT concept?

The framing of trendlines as engineered liquidity is popularized by Inner Circle Trader (ICT) teaching and the broader Smart Money Concepts vocabulary, though traders have observed stop-runs through obvious trendlines for far longer.

## Implementations in the Library

- Trendline Liquidity (LuxAlgo): https://www.luxalgo.com/library/indicator/trendline-liquidity/

## Related concepts

- Liquidity Sweep: https://www.luxalgo.com/library/concept/liquidity-sweep/
- Liquidity Pool: https://www.luxalgo.com/library/concept/liquidity-pool/
- Session Liquidity: https://www.luxalgo.com/library/concept/session-liquidity/
- Buy-side Liquidity: https://www.luxalgo.com/library/concept/buy-side-liquidity/
- Sell-side Liquidity: https://www.luxalgo.com/library/concept/sell-side-liquidity/
- Inducement: https://www.luxalgo.com/library/concept/inducement/
- Equal Highs/lows As Liquidity: https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/
- Judas Swing: https://www.luxalgo.com/library/concept/judas-swing/
- Low-resistance vs High-resistance Liquidity Runs: https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/
- Draw on Liquidity: https://www.luxalgo.com/library/concept/draw-on-liquidity/

---

Source: https://www.luxalgo.com/library/concept/trendline-liquidity/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/