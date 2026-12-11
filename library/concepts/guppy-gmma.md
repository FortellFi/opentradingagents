# Guppy GMMA

A Trend concept (MA applications) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Guppy GMMA?

The Guppy Multiple Moving Average, developed by Australian trader Daryl Guppy, plots two groups of six [EMAs](https://www.luxalgo.com/library/concept/ema/): a short-term group (traditionally 3, 5, 8, 10, 12 and 15 periods) standing in for traders, and a long-term group (30, 35, 40, 45, 50 and 60) standing in for longer-horizon investors. Twelve lines print on the chart, but the analysis is about the behavior of the two groups, not any individual average.

Guppy developed and taught the technique from the 1990s onward across his trading books and columns, and its premise is behavioral rather than mathematical: the short cohort approximates fast money's consensus, the long cohort approximates committed money's, and the distance and interplay between them display agreement or conflict between the two populations. The exponential weighting keeps each cohort responsive to its own horizon.

The reading is relational. Wide, orderly separation within the long-term group is taken as investor commitment behind the trend; compression within either group signals agreement dissolving and a possible regime change; and the short-term group repeatedly pulling away from, then returning to, a well-separated long-term group maps the rhythm of traders probing while investors absorb. A full crossover of one group through the other is the slow, structural trend-change signal.

The taxonomy of states is small enough to learn quickly. Both groups separated and parallel is the healthy trend; short group compressing into a still-separated long group is the pullback under way; both groups compressed and braided is the range, where GMMA reads are explicitly unreliable; and the long group compressing while the short group whips through it is the regime change in progress. Most GMMA mistakes are range trades taken in the third state, which the tool itself was flagging.

## How to read the GMMA on a chart

Read groups, not lines: the information is in separation, compression, and the space between cohorts.

1. Plot the twelve EMAs in their two color-coded groups (3-15 and 30-60) on your timeframe.
2. Grade the long-term group first: wide, orderly separation marks investor commitment; compression marks a fragile or ending trend.
3. Read the short-term group against it: pullbacks into a separated long group that bounce are the continuation rhythm; slicing straight through argues character change.
4. Treat mutual compression and braiding as the range state, where group logic goes quiet and trend entries are shelved.
5. Reserve the full group-through-group crossover for what it is: a slow structural signal that arrives late and is usually confirmed by structure elsewhere.

## How it's calculated

The GMMA plots twelve EMAs as two ribbons, a short-term group tracking trader activity and a long-term group tracking investor activity.

```
EMA(C, n)_t = alpha × C_t + (1 - alpha) × EMA(C, n)_{t-1}
alpha = 2 / (n + 1)
Short-term group: n = 3, 5, 8, 10, 12, 15
Long-term group: n = 30, 35, 40, 45, 50, 60

  C_t: close of bar t
  t: bar index
  EMA(C, n)_t: n-bar exponential moving average of close, at bar t (EMA(C, n)_{t-1} is the prior value)
  alpha: EMA smoothing factor for length n
  n: EMA length (short group 3, 5, 8, 10, 12, 15; long group 30, 35, 40, 45, 50, 60)
```

There is no single output value; the reading comes from the separation, compression, and crossovers of the two EMA groups.

Platforms seed the EMAs differently (from the first close or an initial simple average), so early history can differ slightly across charts.

## How traders use it

- As a trend-health dashboard: expansion and compression of the investor group are watched continuously, and a compressing long-term group is treated as a fragile trend regardless of what price itself is doing.
- For pullback entries: the classic GMMA continuation setup is the trader group dipping into a separated investor group and bouncing, an MA-stack version of buying tested [dynamic support](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/).
- As a slow regime signal: the entire short group crossing the long group is read like a broad [moving average crossover](https://www.luxalgo.com/library/concept/moving-average-crossovers/), intended to be harder to whipsaw than a two-line cross, though sideways markets still generate false group crosses.
- As an exit manager: trend riders trail against the long group's integrity, tightening or exiting when it compresses or when short-group bounces stop reaching new ground, an earlier tell than any single-line [reversal](https://www.luxalgo.com/library/concept/reversal/) signal.
- As a screening texture: scans for well-ordered stacks (every short EMA above every long EMA, both groups separated) shortlist instruments in the healthy-trend state, the GMMA version of a [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/).

## Guppy GMMA vs other MA stacks

- **MA Ribbon** (https://www.luxalgo.com/library/concept/ma-ribbon/): A ribbon is any stack of moving averages at stepped lengths, read for ordering, fanning and compression. The GMMA is a specific, opinionated ribbon: two fixed six-EMA cohorts and an explicit trader-versus-investor interpretation of the gap between the groups.
- **Rainbow MA Stack** (https://www.luxalgo.com/library/concept/rainbow-ma-stack/): The rainbow builds its lines by recursively smoothing the same average (an MA-of-MA chain), so its bands are mathematically dependent on one another. GMMA lines are each computed independently from price, and the analysis hinges on the two-group structure rather than the full spectrum.
- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Supertrend compresses trend state into one line and one flip. The GMMA deliberately goes the other way, spreading the state across twelve lines so that the texture, separation, compression, and rhythm remain visible instead of being collapsed into a binary.

## FAQ

### What are the standard Guppy GMMA settings?

Guppy's published groups are EMAs of 3, 5, 8, 10, 12 and 15 for the short-term set and 30, 35, 40, 45, 50 and 60 for the long-term set, applied on any timeframe. Traders do vary the lengths, but the two-cohort structure carries the logic; changing periods mostly shifts timing rather than meaning.

### Is the Guppy GMMA a buy and sell signal system?

Not as designed. Guppy framed it as a way to read the relationship between short-term speculation and longer-term commitment, and full group crossovers arrive late by construction. Most users treat the GMMA as context for trend health and pullback quality, timing entries with separate triggers. Like any trend tool, it produces false reads in ranges.

### Why six EMAs in each group?

So each cohort has internal texture. A single average per horizon shows position but not agreement; six closely spaced averages fan out when their horizon's holders disagree and compress when consensus forms, which is the behavior the method actually reads. The exact count is convention from Guppy's design; the requirement is enough lines per group to display expansion and compression.

### What does compression in the GMMA mean?

Consensus dissolving. Compression of the short group marks fast money going flat; compression of the long group is the serious signal, committed money losing agreement, which precedes many regime changes. Compression of both groups into a braid is the range state. The classic sequence into a top is long-group compression, failed short-group bounces, then the group crossover.

### Which timeframes does the GMMA work on?

The construction is timeframe-agnostic, and Guppy himself applied it from intraday to weekly charts. Higher timeframes give the cohort metaphor more literal truth, since the long group genuinely spans investor horizons. Intraday, the groups still measure fast against slow consensus; users just relabel the story: momentum traders versus session position holders rather than traders versus investors.

### How is the GMMA different from a two-MA crossover system?

A two-line cross reports one event: fast consensus passed slow consensus. The GMMA reports a continuous state, how strongly each cohort agrees internally and how the cohorts relate, of which the group crossover is only the terminal event. In exchange for the richer read, it demands interpretation; a two-line cross can be coded in one line, while GMMA analysis is genuinely visual.

## Implementations in the Library

- GMMA / MA Ribbon (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/gmma-ma-ribbon/

## Related concepts

- Moving Average Crossovers: https://www.luxalgo.com/library/concept/moving-average-crossovers/
- MA Slope Filter: https://www.luxalgo.com/library/concept/ma-slope-filter/
- Dynamic S/R Via MA: https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/
- MA Ribbon: https://www.luxalgo.com/library/concept/ma-ribbon/
- Golden Cross: https://www.luxalgo.com/library/concept/golden-cross/
- Death Cross: https://www.luxalgo.com/library/concept/death-cross/
- Displaced MA: https://www.luxalgo.com/library/concept/displaced-ma/
- Anchored MA: https://www.luxalgo.com/library/concept/anchored-ma/
- MA of MA: https://www.luxalgo.com/library/concept/ma-of-ma/

---

Source: https://www.luxalgo.com/library/concept/guppy-gmma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/