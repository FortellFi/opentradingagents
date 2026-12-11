# Top-down Analysis

Also known as: HTF bias + LTF trigger, fractal transposition.
A Meta & Composition concept (Multi-timeframe) in the LuxAlgo Library, with 7 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Top-down Analysis?

Top-down analysis is a workflow: establish context on higher timeframes first, then descend to lower timeframes to time the trade. The higher-timeframe pass sets directional bias, marks the levels that matter (prior swing highs and lows, [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/), untested zones), and locates where price sits within the larger range. The lower-timeframe pass then hunts for entries only in the direction of, and at the locations dictated by, that context. The shorthand "HTF bias, LTF trigger" captures the whole discipline.

The workflow leans on the fractal character of markets: swing structure repeats at every degree, so a full trend on the 5-minute chart is often a single [pullback](https://www.luxalgo.com/library/concept/pullback/) on the 4-hour ([fractal nesting](https://www.luxalgo.com/library/concept/fractal-nesting/) makes this precise). Reading top-down prevents the classic error of shorting what is, one degree higher, a routine dip in an uptrend. The best-known codification is Alexander Elder's triple screen: one timeframe for the tide, one for the wave, one for the entry. None of it guarantees direction; it stacks the context, then lets the lower timeframe define a tight invalidation.

## How to run a top-down pass

The order of operations is the method: context is settled before the execution chart is ever opened.

1. Start two or more degrees above your execution timeframe and record the basics: trend direction, the governing range's boundaries, and where current price sits inside it.
2. Mark the levels that survive scrutiny: prior period highs and lows, untested zones, and the structural swings whose break would change the higher-timeframe story.
3. Drop one degree and check agreement: is the intermediate timeframe trending with the bias, correcting against it, or contradicting it outright? Contradiction means wait or stand aside.
4. Only then open the execution timeframe, and only near the marked levels, hunting a trigger in the bias direction with the stop behind the local invalidation.

## How traders use it

- As a bias gate: the higher timeframe's trend and structure decide long-only or short-only, and lower-timeframe triggers such as a [break of structure](https://www.luxalgo.com/library/concept/break-of-structure/) are taken solely in that direction.
- As level transposition: levels marked on the weekly or daily are carried down, and the execution chart is consulted only when price actually trades into one of them; HTF-level proximity filters automate the same patience.
- As risk geometry: entering on the lower timeframe puts the stop behind a small, local invalidation while targeting the higher-timeframe objective, which is where the approach's reward-to-risk arithmetic comes from. The win rate is a separate question it does not promise.
- In systematic form: agreement across the ladder is scored rather than eyeballed, so bias becomes a number a strategy can gate on; multi-timeframe alignment scoring is that formalization.

## Top-down Analysis vs other multi-timeframe methods

- **Higher-timeframe Trend Filter** (https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/): The filter is one rule extracted from the workflow: trade only with the higher timeframe's trend, usually via a moving average or regime test. Top-down analysis is the full pass, covering bias, levels, structure, and location, not just the trend's sign.
- **MTF Alignment & Confluence Scoring** (https://www.luxalgo.com/library/concept/mtf-alignment-and-confluence-scoring/): Alignment scoring systematizes the same instinct: measure agreement across timeframes and emit a score. Top-down analysis is sequential and discretionary, and the higher timeframe holds veto power rather than casting one vote among several.
- **Multi-timeframe Structure Alignment** (https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/): Structure alignment asks a narrower question: do swing patterns agree across degrees? Top-down analysis also weighs levels, ranges, and targets, and prescribes an explicit order of operations from high to low.

## FAQ

### Which timeframes should you use for top-down analysis?

A common rule of thumb spaces adjacent timeframes by a factor of roughly four to six: weekly, daily, and 4-hour for swing trading, or 1-hour, 15-minute, and 3- to 5-minute intraday. Closer spacing makes the views redundant; wider spacing leaves gaps where moves hide. No specific ladder is magic. Picking one and applying it consistently matters more than the exact numbers.

### Can a lower-timeframe signal override the higher-timeframe bias?

Every higher-timeframe reversal begins as a lower-timeframe break, so counter-bias signals are early information, not noise. They also fight the prevailing trend, which makes them the lower-probability context in most playbooks. A common compromise is to take counter-bias trades only after the higher timeframe itself prints a [change of character](https://www.luxalgo.com/library/concept/change-of-character/), and to size them smaller until it does.

### Is top-down analysis only for day traders?

No. The workflow is scale-free: a position trader can run monthly to weekly to daily, while a scalper runs hourly down to minutes. What changes is only which degree counts as "higher." The requirement is the same everywhere: the timeframe you execute on is never the timeframe that decided the bias, so every trade answers to a context larger than its own chart.

## Implementations in the Library

- HTF PO3 (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-po3/
- HTF Candle Projections (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-candle-projections/
- HTF Candle Dynamics (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-candle-dynamics/
- HTF Candle Consistency (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-candle-consistency/
- HTF Reversal Divergences (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-reversal-divergences/
- HTF Sweep Signals (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-sweep-signals/
- Multi-Chart Widget (LuxAlgo): https://www.luxalgo.com/library/indicator/multi-chart-widget/

## Related concepts

- MTF Alignment & Confluence Scoring: https://www.luxalgo.com/library/concept/mtf-alignment-and-confluence-scoring/
- HTF-level Proximity Filters: https://www.luxalgo.com/library/concept/htf-level-proximity-filters/
- HTF Candle Overlay: https://www.luxalgo.com/library/concept/htf-candle-overlay/

---

Source: https://www.luxalgo.com/library/concept/top-down-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/