# MA Ribbon

Also known as: MA fan, ribbon compression/expansion.
A Trend concept (MA applications) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is an MA Ribbon?

An MA ribbon (or MA fan) plots one moving average many times at stepped lengths, for example eight [EMAs](https://www.luxalgo.com/library/concept/ema/) from 20 to 55, and reads them as a single band. The individual lines matter less than three collective properties: their order (which lengths sit on top), their spread (how far apart they run), and their twists (when the stack reorders). Together those encode trend direction, strength, and transition in one glance.

A fully stacked ribbon, fastest average on top down to slowest, is the signature of an established uptrend; the mirrored stack marks a downtrend. Expansion says the trend is accelerating, compression says it is stalling into balance, and a knot where the lines braid together is what a trendless market looks like. The best-known formalization is Daryl Guppy's [GMMA](https://www.luxalgo.com/library/concept/guppy-gmma/), which splits the ribbon into a fast trader group and a slow investor group and reads the interaction between them.

The ribbon matters because it converts dozens of pairwise [moving average crossovers](https://www.luxalgo.com/library/concept/moving-average-crossovers/) into a continuous picture. A single cross is a binary event that whipsaws; a ribbon shows the whole transition, compression first, then the twist, then re-expansion the other way, so a decaying trend can be told apart from a healthy one before any single crossover fires. Nothing in the ribbon predicts; it summarizes.

## How to read an MA Ribbon

Ribbon reading is the same three checks in sequence: stack order, spread, and how price interacts with the band.

1. Check the stack: note the averages from fastest to slowest. Fully ordered with the fastest nearest price means an aligned trend; a scrambled order means transition or range.
2. Check the spread: a widening ribbon confirms momentum behind the trend, while converging lines warn the move is losing slope even if price still edges to new extremes.
3. Locate price relative to the band: in trends, [pullbacks](https://www.luxalgo.com/library/concept/pullback/) that hold inside or at the ribbon are continuation behavior, while a decisive close through the entire ribbon is the stronger caution.
4. Watch the twist: when the short end braids through the long end and the stack reorders, treat the prior trend as suspended and wait for the ribbon to re-form before trusting direction again.

## How it's calculated

A set of moving averages of increasing length plotted together and read through their ordering and spacing.

```
MA_j,t = MA(C, n_j) for j = 1..m, with n_1 < n_2 < ... < n_m
Bullish stack: MA_1,t > MA_2,t > ... > MA_m,t
Bearish stack: MA_1,t < MA_2,t < ... < MA_m,t
Width_t = max_j(MA_j,t) - min_j(MA_j,t), taken over j = 1..m
WidthPct_t = 100 × Width_t / C_t

  t: bar index
  C: close price series (C_t is the close of bar t)
  MA(x, n): a moving average of series x with length n (SMA or EMA by platform)
  j: position of an average within the ribbon
  m: number of averages (commonly 4 to 10)
  n_j: length of the j-th average (common sets are 10, 20, ..., 80 or 20/50/100/200)
  MA_j,t: value of the j-th average at bar t
  Width_t: ribbon spread in price units
  WidthPct_t: ribbon spread as a percent of price
```

A full stack in either direction marks an established trend; falling WidthPct_t (compression) often precedes a directional move, but the threshold is a user setting, not a standard.

The Guppy GMMA variant uses two EMA groups, 3/5/8/10/12/15 and 30/35/40/45/50/60, and reads the gap between the groups.

## How traders use it

- As a regime filter: taking longs only while the ribbon is bullishly stacked, effectively a graded [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/) rather than a binary one.
- As a pullback map: in a trending market the ribbon acts as a zone of [dynamic support or resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/), and entries are staged where a pullback holds the band.
- As a compression watch: a tightly knotted ribbon flags contraction that often precedes [range expansion](https://www.luxalgo.com/library/concept/range-expansion-contraction/), so breakout traders use the knot as a precondition rather than a signal.
- As a trailing reference: positions are held until price closes through the full ribbon or the stack breaks, one of the smoother options in the [trailing-method taxonomy](https://www.luxalgo.com/library/concept/trailing-method-taxonomy/).

## MA Ribbon vs neighboring constructions

- **Guppy GMMA** (https://www.luxalgo.com/library/concept/guppy-gmma/): The GMMA is a specific ribbon: two fixed groups of six EMAs (3 to 15 and 30 to 60) with a defined dialogue between trader and investor activity. MA ribbon is the general construction, with any average type, count, and spacing.
- **Moving Average Crossovers** (https://www.luxalgo.com/library/concept/moving-average-crossovers/): A crossover system reduces two averages to a binary event. The ribbon generalizes it: reordering happens gradually across many lines, so transitions read as a process instead of a single late signal.
- **Rainbow MA Stack** (https://www.luxalgo.com/library/concept/rainbow-ma-stack/): A rainbow stack is a close cousin built by repeatedly smoothing the same average or stepping lengths across a wide span, used mostly as a visual trend backdrop. The ribbon readings of stack, spread, and twist apply to both.
- **MA Envelope** (https://www.luxalgo.com/library/concept/ma-envelope/): An envelope is one average shifted up and down by a fixed percentage, so its band width is set by the user. A ribbon's width comes from genuine disagreement between lookback horizons, which is why its compression carries information.

## FAQ

### How many moving averages should a ribbon use?

There is no standard. Common builds run six to sixteen averages, such as eight EMAs stepped from 20 to 55, or the GMMA's two groups of six. More lines smooth the picture but add little new information past a point, since neighboring lengths are highly correlated. The stack, spread, and twist readings work at any sensible count.

### Should a ribbon use EMAs or SMAs?

EMAs are the more common choice because they turn faster and make twists appear earlier; SMA ribbons run smoother and reorder later. The type shifts timing, not meaning: order, spread, and twists read the same way. Pick one type, keep it fixed, and learn its rhythm rather than switching between them.

### What does it mean when the ribbon compresses?

The averages converging means recent price has moved sideways enough that lookbacks of different lengths agree, which is what consolidation looks like arithmetically. Compression often precedes a directional expansion, but it does not say which way. Direction comes from the eventual break and re-stacking, not from the squeeze itself.

### Do MA ribbons work in ranging markets?

Poorly. In a range the averages braid continuously, stack order flips without follow-through, and pullback entries at the band get run over. That failure mode is at least visible: a knotted, flat ribbon is itself the signal to stand down or switch to range tactics until the stack re-forms.

## Implementations in the Library

- Directional Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/directional-matrix/
- Moving Averages Proximity Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/moving-averages-proximity-oscillator/

## Related concepts

- Moving Average Crossovers: https://www.luxalgo.com/library/concept/moving-average-crossovers/
- MA Slope Filter: https://www.luxalgo.com/library/concept/ma-slope-filter/
- Dynamic S/R Via MA: https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/
- Golden Cross: https://www.luxalgo.com/library/concept/golden-cross/
- Death Cross: https://www.luxalgo.com/library/concept/death-cross/
- Guppy GMMA: https://www.luxalgo.com/library/concept/guppy-gmma/
- Displaced MA: https://www.luxalgo.com/library/concept/displaced-ma/
- Anchored MA: https://www.luxalgo.com/library/concept/anchored-ma/
- MA of MA: https://www.luxalgo.com/library/concept/ma-of-ma/

---

Source: https://www.luxalgo.com/library/concept/ma-ribbon/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/