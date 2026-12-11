# O'Neil Base Analysis

Also known as: base count/stages, pivot buy point, base failure.
A Chart & Candlestick Patterns concept (O'Neil base taxonomy) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is O'Neil base analysis?

O'Neil base analysis is the chart-reading half of William O'Neil's growth-stock methodology, developed from his historical studies of leading stocks and taught through Investor's Business Daily and How to Make Money in Stocks. It holds that big winners launch their advances from recognizable consolidations called bases, and it supplies both a taxonomy of valid shapes and the rules for trading them: where the pivot buy point sits, what volume must do, and how base counting tracks how far an advance has progressed.

The taxonomy's main members are the [cup-with-handle base](https://www.luxalgo.com/library/concept/cup-with-handle-base/), the [double-bottom base](https://www.luxalgo.com/library/concept/double-bottom-base/), the [flat base](https://www.luxalgo.com/library/concept/flat-base/), the [ascending base](https://www.luxalgo.com/library/concept/ascending-base/), the [IPO base](https://www.luxalgo.com/library/concept/ipo-base/), and the rare [high tight flag](https://www.luxalgo.com/library/concept/high-tight-flag/). Each carries minimum durations, depth limits, and volume expectations distilled from past leaders. The unifying entry concept is the pivot buy point: a precise price a small margin above the structure's resistance, bought only as price moves through it on volume well above average, with a narrow buy zone above the pivot beyond which the entry is considered chased.

Base count, sometimes called base stages, adds a life-cycle dimension. The first base after a major low is stage one; each subsequent base that forms at least about 20 percent above the prior one increments the count, and a decline below a prior base's low resets it. IBD's studies found that later-stage bases, roughly the third and beyond, fail more often because the story is widely known by then. Base failure completes the framework: a breakout that reverses and falls a fixed 7 to 8 percent below the buy point is sold without debate, the methodology's signature loss rule.

## How to analyze a base O'Neil-style

The analysis is a checklist applied on weekly charts, not freeform pattern spotting.

1. Confirm the prerequisite uptrend, conventionally a prior advance of roughly 30 percent, since bases are continuation structures, not bottoms.
2. Classify the shape against the taxonomy and check its minimums: length in weeks, depth in percent, and structural details like handle position or an undercut second low.
3. Grade the character: tight weekly closes, volume dry-up in the quiet portions, and supportive volume on rallies mark accumulation; wide, loose action marks distribution.
4. Locate the pivot buy point and define the buy zone above it in advance.
5. Count the base's stage relative to the advance's history and downgrade late-stage structures.
6. On the breakout attempt, require volume around 40 percent or more above average, and predefine the failure exit 7 to 8 percent below the buy point.

## How traders use it

- Systematic entry timing: the pivot-plus-volume rule converts pattern recognition into a concrete trigger, replacing anticipation with breakout confirmation and a bounded buy zone.
- Campaign management: base counting tells a holder where an advance likely stands in its life cycle, supporting adds from early-stage bases and profit-taking or tighter risk on later-stage ones.
- Uniform loss control: the 7 to 8 percent maximum loss below any buy point standardizes risk across all base types, on the logic that properly bought breakouts from sound bases should not retreat that far.
- Quality filtering: combining base analysis with a rising relative strength line and a healthy general market, per the broader CAN SLIM approach, screens out technically valid bases in fundamentally weak names.
- With limits: the rules are distilled from historical winners and carry survivorship bias, breakout failure rates rise materially in weak markets, and the framework's popularity means obvious pivots attract shakeouts.

## O'Neil base analysis vs. related frameworks

- **Volatility Contraction Pattern** (https://www.luxalgo.com/library/concept/volatility-contraction-pattern/): Mark Minervini's VCP generalizes the same compression logic into successive tightening contractions without O'Neil's named shapes; the two frameworks share lineage and often mark the same charts.
- **Cup and Handle** (https://www.luxalgo.com/library/concept/cup-and-handle/): The classical cup and handle is a standalone pattern; base analysis embeds that shape in a larger system of stage counting, volume rules, and fixed loss limits.
- **Wyckoff Method** (https://www.luxalgo.com/library/concept/wyckoff-method/): Wyckoff reads accumulation through the intent of composite operators and phase logic; O'Neil reaches similar conclusions through measured pattern specifications and historical precedent studies.

## FAQ

### What is a pivot buy point?

The precise price a small margin above a base's resistance, such as a handle high or range high, bought only as price trades through it on volume well above average. A narrow zone above the pivot bounds acceptable entries.

### How does base counting work?

The first base after a significant low is stage one, and each new base forming meaningfully above the last increments the count. A decline that undercuts a prior base's low resets it. Later-stage bases historically fail more often.

### What counts as base failure?

A breakout that reverses and drops 7 to 8 percent below the buy point triggers an automatic sale under O'Neil's loss rule. A close back inside the base on heavy volume is an earlier warning many practitioners also act on.

### Does base analysis work outside US growth stocks?

The specifications were derived from historical US equity leaders, and the volume rules assume that kind of market. The compression logic travels reasonably well, but the exact depth and duration numbers may not.

### Is a valid base enough reason to buy?

Not in the original methodology; O'Neil gated purchases on fundamentals and general market direction as well. A perfect base in a bear market is, in his framework, still a pass.

## Implementations in the Library

- O'Neil Base Analysis (LuxAlgo): https://www.luxalgo.com/library/indicator/oneil-base-analysis/

## Related concepts

- Flat Base: https://www.luxalgo.com/library/concept/flat-base/
- Double-bottom Base: https://www.luxalgo.com/library/concept/double-bottom-base/
- Ascending Base: https://www.luxalgo.com/library/concept/ascending-base/
- IPO Base: https://www.luxalgo.com/library/concept/ipo-base/
- Cup-with-handle Base: https://www.luxalgo.com/library/concept/cup-with-handle-base/

---

Source: https://www.luxalgo.com/library/concept/oneil-base-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/