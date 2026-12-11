# MTF Alignment & Confluence Scoring

Also known as: timeframe matrices.
A Meta & Composition concept (Multi-timeframe) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is MTF Alignment & Confluence Scoring?

MTF (multi-timeframe) alignment is the practice of evaluating the same condition, such as trend direction, momentum state, or structure bias, on several timeframes at once and reading how many agree. A confluence score or timeframe matrix formalizes it: each row is a timeframe, each cell a bullish or bearish state, and the aggregate (5 of 6 bullish, say) becomes a single tradable reading.

Any per-timeframe condition can feed the matrix: price relative to an [EMA](https://www.luxalgo.com/library/concept/ema/), [RSI](https://www.luxalgo.com/library/concept/rsi/) above or below 50, [Supertrend](https://www.luxalgo.com/library/concept/supertrend/) direction, or swing-structure bias. The design detail that matters most is spacing. Adjacent timeframes sample nearly the same price path, so a 1m/3m/5m stack agreeing is close to one observation repeated; frames spaced by roughly three to six times (15m/1h/4h/daily) contribute more independent information. Scored alignment quantifies the older discretionary workflow of [top-down analysis](https://www.luxalgo.com/library/concept/top-down-analysis/), where the higher frame sets bias and the lower frame times entries.

It matters because fighting higher-timeframe flow is a common and expensive habit, and an alignment score makes that flow explicit before entry. The honest caveat: alignment is most complete when a trend is mature, so a perfect score can arrive late. Score deterioration is information too, often flagging transition earlier than the highest timeframe's own flip.

## How to calculate an MTF alignment score

The same recipe underlies most timeframe matrices and multi-timeframe dashboards.

1. Pick one condition and a ladder of three to five timeframes spaced by roughly three to six times each, anchored to your holding period; frames that sit next to each other mostly double-count.
2. Evaluate the condition per timeframe using closed higher-timeframe bars, or accept that live HTF values can change until their bar closes; repaint-safe handling decides whether the score is stable.
3. Aggregate into a score: a simple count of agreeing frames, or a weighted sum if higher frames deserve more say. Display it as a number (4 of 5 bullish) or as a matrix of per-frame states.
4. Define behavior at each reading: full alignment permits trend-following entries, mixed readings mean stand aside or reduce size, and a falling score tightens management on open trades.

## How traders use it

- As a directional gate: longs are only taken when the frames above the execution timeframe agree, a graded generalization of a single [higher-timeframe trend filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/).
- As a screener: the same matrix computed across a watchlist surfaces which symbols currently have stacked agreement, so attention goes where alignment already exists.
- As transition detection: a score decaying from 6 of 6 toward 3 of 6 flags a possible [regime change](https://www.luxalgo.com/library/concept/trend-regime-label/) earlier than waiting for the highest chart itself to turn.
- As an execution split: the score sets bias while a lower-timeframe signal times the entry, keeping analysis and trigger on separate frames as in classic top-down workflows.

## MTF alignment vs. related concepts

- **Top-down Analysis** (https://www.luxalgo.com/library/concept/top-down-analysis/): Top-down is the discretionary workflow: start at the weekly, walk down, form a narrative. MTF alignment scoring compresses the same agreement check into a computed number or matrix that can gate signals automatically.
- **Higher-timeframe Trend Filter** (https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/): An HTF trend filter is one binary gate from one higher frame. Alignment scoring generalizes it to many frames and returns a graded reading instead of pass/fail.
- **Multi-timeframe Structure Alignment** (https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/): Structure alignment tracks swing structure specifically (higher highs and lows, breaks of structure) across frames. MTF confluence scoring is condition-agnostic: any indicator or state can fill the matrix.
- **HTF-level Proximity Filters** (https://www.luxalgo.com/library/concept/htf-level-proximity-filters/): Proximity filters gate signals by location, distance to a higher-timeframe level. Alignment scoring gates by state, directional agreement across frames. One asks where price is, the other asks which way everything points.

## FAQ

### Which timeframes should an MTF alignment matrix use?

Anchor to your holding period, then space frames by roughly three to six times: a day trader might use 5m/15m/1h/4h, a swing trader 1h/4h/daily/weekly. Spacing is the point; adjacent frames agree almost by construction, so they add rows to the matrix without adding evidence.

### Does full timeframe alignment mean the trend will continue?

No. Alignment describes current agreement, not future persistence, and complete alignment is typical late in a move, after every frame has had time to turn. Some of the strongest readings print near exhaustion. Treat a full score as permission to trade with the flow, not as a prediction.

### Should multi-timeframe indicators use closed or live higher-timeframe bars?

Live HTF values update until the higher-timeframe bar closes, so a 4h cell in the matrix can flip mid-bar and un-flip a score or alert. Closed-bar readings lag by up to one HTF bar but are stable. Know which your tool uses, and match any backtesting to the same choice.

### How many timeframes make an alignment score meaningful?

Three or four well-spaced frames usually capture the structure; beyond that, new frames land close to existing ones and mostly duplicate them. A ten-row matrix looks rigorous but often reduces to just a few independent observations. Fewer, deliberately spaced frames give a score whose changes actually mean something.

### Can an MTF alignment score be used for exits?

Yes, as a management input. A deteriorating score, frames flipping against the position one by one, is a common cue to tighten stops or scale out, on the logic that the agreement that justified the entry is dissolving. Because the reading is graded, it supports graded responses rather than all-or-nothing exits.

## Implementations in the Library

- SMA Directional Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/sma-directional-matrix/
- Higher Timeframe Stochastic Buckets (LuxAlgo): https://www.luxalgo.com/library/indicator/higher-timeframe-stochastic-buckets/

## Related concepts

- Top-down Analysis: https://www.luxalgo.com/library/concept/top-down-analysis/
- HTF-level Proximity Filters: https://www.luxalgo.com/library/concept/htf-level-proximity-filters/
- HTF Candle Overlay: https://www.luxalgo.com/library/concept/htf-candle-overlay/

---

Source: https://www.luxalgo.com/library/concept/mtf-alignment-and-confluence-scoring/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/