# Volume Spike

A Volume & Order Flow concept (Volume behavior) in the LuxAlgo Library, with 4 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Volume Spike?

A volume spike is a bar that trades dramatically more volume than its recent norm. There is no fixed definition; common rules flag a bar whose volume exceeds a multiple of the trailing average (twice the 20-bar average is a popular default), sits in a high percentile of recent bars, or clears a z-score threshold. Whatever the rule, the object is the same: isolating moments when participation suddenly surged, because far more shares or contracts changed hands than the market had been printing.

What a spike means depends on where it happens and what price did with it. Heavy volume pushing through a level reads as participation behind a [breakout](https://www.luxalgo.com/library/concept/breakout/); an extreme-volume bar after a long advance, especially one closing off its high, is the raw material of [climactic action](https://www.luxalgo.com/library/concept/climactic-action/); and enormous volume that produces almost no progress suggests absorption, the classic [effort vs result](https://www.luxalgo.com/library/concept/effort-vs-result/) disagreement. Intraday, spikes must also be judged against the time of day, since opens, closes, and scheduled news are loud by default.

Spikes matter because volume is the most direct public record of participation: a spike certifies that something (news, forced liquidation, institutional repositioning) actually happened on that bar. It does not certify direction. The same burst of activity begins some trends and ends others, so the spike is a flag for attention, and price context does the interpreting.

## How to identify a Volume Spike

Spike detection is a comparison against normal, so defining normal is most of the work.

1. Build a baseline: an average or median of volume over the last N bars (20 is common), or, on intraday charts, the average for that same time slot across prior sessions.
2. Flag bars exceeding your threshold: a multiple such as 1.5x to 3x the baseline, or a percentile or z-score cutoff. Stricter thresholds trade frequency for significance.
3. Read the bar itself: its range, close location, and where it printed (at a level, mid-range, after an extended run). A spike on a wide breakout bar and a spike on a doji tell different stories.
4. Screen out routine inflation: session opens and closes, futures roll, options expiry, index rebalances, and scheduled releases all produce large volume that carries less incremental information.

## How traders use it

- To qualify breakouts: a level break accompanied by a spike is conventionally treated as more trustworthy than one on thin volume, which is why [volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) checks are built into many breakout systems and why quiet breaks are prime [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) candidates.
- To spot potential exhaustion: a volume spike late in an extended trend, particularly on a wide-range bar that closes poorly, raises the odds the move is climaxing rather than beginning. Confirmation from subsequent price action is still required.
- To detect absorption: repeated spikes into a level with little further progress imply resting orders are eating the aggression, a read formalized in concepts like [stopping volume](https://www.luxalgo.com/library/concept/stopping-volume/).
- To drive scans and alerts: unusual-volume filters shortlist symbols where something is happening right now, typically normalized as [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) so quiet names and liquid names compete fairly.

## Volume Spike vs neighboring volume concepts

- **Relative Volume** (https://www.luxalgo.com/library/concept/relative-volume/): Relative volume is a continuous, normalized ratio of current volume against typical volume for that time of day. A volume spike is the discrete event of that gauge going extreme on a single bar.
- **Volume at Breakout** (https://www.luxalgo.com/library/concept/volume-at-breakout/): Volume at breakout evaluates participation at one specific event, the level break. A volume spike is location-agnostic: it can print at a breakout, mid-range, or into support, and means something different at each.
- **Climactic Action** (https://www.luxalgo.com/library/concept/climactic-action/): Climactic action is a spike plus context: extreme volume and range arriving after an extended trend, suggesting terminal urgency. Every climax involves a volume spike; most volume spikes are not climaxes.
- **Pocket Pivot** (https://www.luxalgo.com/library/concept/pocket-pivot/): A pocket pivot is a specific rule: an up bar whose volume exceeds the largest down-day volume of the prior ten sessions, used in base-building stocks. A generic volume spike carries no such directional or positional requirement.

## FAQ

### How much volume counts as a volume spike?

There is no universal threshold. Common rules flag twice the 20-bar average volume, the top few percent of recent bars, or a z-score above 2, and intraday work should compare against the same time slot rather than the whole day. The right cutoff depends on the instrument's noise; calibrate so flagged bars are genuinely rare.

### Is a volume spike bullish or bearish?

Neither on its own. The spike proves participation, not direction: heavy volume launching a breakout is constructive, the same volume after a long run can mark a climax, and huge volume with no progress signals absorption. Direction comes from the bar's range, close, and location, and from what price does immediately afterward.

### Do volume spikes signal reversals?

Sometimes. Climactic spikes after extended trends precede reversals often enough that Wyckoff-school traders watch for them, but plenty of spikes are simply news repricing or the start of a new leg. A reversal read needs corroboration: failure to make further progress, a strong close the other way, or a break of structure.

### Why compare intraday volume to the same time of day?

Because intraday volume is U-shaped: the open and close are typically heavy and midday is typically light. A raw threshold flags almost every open as a spike and misses a genuinely unusual burst at lunch. Comparing each bar to its own time slot's average isolates what is abnormal rather than what is merely scheduled.

### What does a volume spike with a tiny range mean?

Maximum effort, minimum result. Someone traded heavily, yet price barely moved, which implies the aggression was absorbed by resting orders on the other side. Near highs that hints at distribution, near lows at accumulation, but the hint only becomes actionable once price confirms by failing to continue in the old direction.

## Implementations in the Library

- HTF Volume Spike & Imbalance Projection (LuxAlgo): https://www.luxalgo.com/library/indicator/htf-volume-spike-imbalance-projection/
- Volumetric Toolkit (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-toolkit/
- Volume Surprise (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-surprise/
- Volume Bubbles & Liquidity Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-bubbles-liquidity-heatmap/

## Related concepts

- Relative Volume: https://www.luxalgo.com/library/concept/relative-volume/
- Volume at Breakout: https://www.luxalgo.com/library/concept/volume-at-breakout/
- Volume Dry-up: https://www.luxalgo.com/library/concept/volume-dry-up/
- Volume Oscillator: https://www.luxalgo.com/library/concept/volume-oscillator/
- PVO: https://www.luxalgo.com/library/concept/pvo/
- Up/down Volume Ratio: https://www.luxalgo.com/library/concept/up-down-volume-ratio/
- Pocket Pivot: https://www.luxalgo.com/library/concept/pocket-pivot/
- Volume Divergence: https://www.luxalgo.com/library/concept/volume-divergence/
- Bill Williams Market Facilitation Index: https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/
- Better Volume Classifications: https://www.luxalgo.com/library/concept/better-volume-classifications/

---

Source: https://www.luxalgo.com/library/concept/volume-spike/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/