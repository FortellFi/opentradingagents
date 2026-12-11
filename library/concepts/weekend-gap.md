# Weekend Gap

A Chart & Candlestick Patterns reference entry (Gap taxonomy) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is a Weekend Gap?

A weekend gap is the difference between where a market closes before the weekend and where it reopens after it. In spot foreign exchange, trading halts around 5 p.m. New York time on Friday and resumes around the same hour on Sunday, so any news, order flow, or repricing that accumulates over roughly two days appears at the Sunday open as a jump. The gap is not a pattern a market draws; it is a mechanical consequence of the trading calendar meeting a world that does not pause.

The concept matters most in FX and in crypto derivatives. Spot cryptocurrency trades continuously, so it has no weekend gap of its own, but regulated venues that close for the weekend, notably CME bitcoin futures, reopen at a level that can differ sharply from where spot has traded in the interim. The resulting untraded zone on the futures chart, widely called the CME gap, has become a reference level that crypto traders track, with a popular belief that these gaps tend to fill. Studies of that tendency show many gaps do eventually trade back through, though the timing is unreliable and some never do.

Traders care for two practical reasons. First, risk: positions held over the weekend can reopen through stop levels, and stops execute at the reopening price, not the intended one, so weekend exposure carries slippage risk that intraweek trading does not. Second, opportunity: weekend gaps in FX show some tendency to retrace early in the week, which has spawned a family of Monday [gap fill](https://www.luxalgo.com/library/concept/gap-fill/) tactics, best treated as a modest statistical lean rather than a dependable edge.

## How to identify a weekend gap on a chart

The gap lives between Friday's close and the first prints of the new week.

1. Mark the final traded price before the weekend close, Friday's close in FX or the venue's last session for weekend-closing futures.
2. Compare it with the first price of the new session; any difference is the weekend gap, visible as empty space between the candles on intraday charts.
3. Note the gap's size relative to normal volatility; a gap larger than a typical day's range usually reflects genuine weekend news rather than routine spread widening.
4. Draw the gap zone from Friday's close to the reopen and watch whether early-week trade rotates back through it.
5. Be aware that thin Sunday liquidity exaggerates the initial print; the first minutes often show wide spreads that partially correct on their own.

## How traders use it

- Weekend risk management: many FX and futures traders flatten or reduce positions before the close, or widen stops deliberately, because a gap can reopen beyond a stop and fill it with slippage.
- Gap-fill tactics: fading the Sunday open toward Friday's close is a known FX approach; it works often enough to persist but fails badly when the gap reflects real news, so size and news context matter.
- CME gap tracking in crypto: traders note the untraded futures zone left over the weekend and treat it as a magnet-like level; the fill tendency is real but unscheduled, making it a context tool rather than a signal.
- Level for the new week: the gap zone often interacts with the [Monday range](https://www.luxalgo.com/library/concept/monday-range/) and early-week rotations, so its edges serve as intraday reference levels alongside the [new week opening gap](https://www.luxalgo.com/library/concept/new-week-opening-gap/).
- Reading weekend information: a large gap that does not fill signals that the market accepted the repricing, useful context alongside the broader [weekend and overnight volatility profile](https://www.luxalgo.com/library/concept/weekend-overnight-volatility-profile/).

## Weekend gaps vs. related gap concepts

- **New Week Opening Gap** (https://www.luxalgo.com/library/concept/new-week-opening-gap/): The new week opening gap is a specific framework's named level built from the weekly transition; the weekend gap is the general market phenomenon any calendar-closing market produces.
- **Opening Gap** (https://www.luxalgo.com/library/concept/opening-gap/): An opening gap arises at any daily open in markets with session closes; the weekend gap is its larger cousin, fed by two-plus days of accumulated information.
- **Common Gap** (https://www.luxalgo.com/library/concept/common-gap/): The classical gap taxonomy sorts gaps by trend position; a weekend gap is defined by the calendar instead, and can behave like any classical type depending on context.

## FAQ

### Do weekend gaps in forex usually fill?

There is a documented tendency for FX weekend gaps to retrace toward Friday's close early in the week, but it is a lean, not a rule; gaps driven by significant weekend news often extend instead.

### Why does bitcoin have weekend gaps if crypto trades 24/7?

Spot crypto does not gap, but CME futures close for the weekend while spot keeps moving, so the futures chart reopens with an untraded zone. That CME gap is what crypto traders usually mean.

### Are stops safe over the weekend?

No. A stop order executes at the first available price after the reopen, which can be far through the stop level. That slippage risk is the main reason many traders cut size before the close.

### Is trading the Sunday open a good idea?

Liquidity is thin, spreads are wide, and the first prints are unreliable. Most practitioners wait for the market to settle before acting on the gap.

## Related concepts

- Gap Fill: https://www.luxalgo.com/library/concept/gap-fill/
- Common Gap: https://www.luxalgo.com/library/concept/common-gap/
- Breakaway Gap: https://www.luxalgo.com/library/concept/breakaway-gap/
- Runaway Gap: https://www.luxalgo.com/library/concept/runaway-gap/
- Exhaustion Gap: https://www.luxalgo.com/library/concept/exhaustion-gap/
- Gap-and-go: https://www.luxalgo.com/library/concept/gap-and-go/

---

Source: https://www.luxalgo.com/library/concept/weekend-gap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/