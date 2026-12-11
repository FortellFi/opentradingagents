# Williams A/D

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Williams A/D?

Williams A/D (Williams Accumulation/Distribution) is a cumulative running line developed by trader Larry Williams that adds a measure of buying pressure on up-closes and subtracts a measure of selling pressure on down-closes. Despite the accumulation/distribution name, the classic construction uses no volume at all: it is built purely from price, crediting each bar with the distance the close travels from a true low on up days and debiting the distance from a true high on down days. The result is a single line whose slope summarizes whether closes are consistently winning ground from the lows or losing ground from the highs.

The indicator exists to answer a Wyckoff-flavored question: is the instrument being quietly accumulated or distributed even while price looks range-bound? Because the line accumulates bar by bar, persistent one-sided pressure shows up as a steady slope, while a churning market produces a flat, choppy line. Its absolute value is meaningless; only direction, slope, and divergence against price carry information.

Traders care about Williams A/D almost entirely for divergence. When price prints a new high but the A/D line does not, the up-closes are no longer gaining ground from their lows, which is read as fading accumulation. The same logic applies in reverse at new lows. Like every cumulative line, it drifts with long trends and is not comparable across instruments, so it works as a confirmation and divergence tool rather than a standalone signal.

## How it's calculated

Williams A/D is a cumulative line updated once per bar based on the direction of the close-to-close change.

```
if close > close_prev: WAD = WAD_prev + (close - true_low)
if close < close_prev: WAD = WAD_prev + (close - true_high)
if close = close_prev: WAD = WAD_prev
true_low = min(low, close_prev)
true_high = max(high, close_prev)

  close: current bar close
  close_prev: prior bar close
  low, high: current bar low and high
  WAD_prev: prior value of the line (seed commonly 0)
  true_low, true_high: true range extremes, extended by the prior close when it gaps outside the bar
```

On down bars the added term (close - true_high) is negative, so the line falls.

Some platform implementations multiply the per-bar term by volume; the original Larry Williams form is price-only. Check your platform before comparing readings.

## How traders use it

- Divergence at extremes is the primary application: price makes a new high or low that the Williams A/D line fails to confirm, warning that the closes behind the move are losing force. Divergences can persist for a long time before price responds, so most traders pair them with a structural trigger.
- Trend confirmation: a rising line alongside rising price supports trend-following entries, while a flat line under a rising market suggests the advance rests on weak closes.
- Slope changes after long drifts are watched as early regime hints, similar to how [OBV](https://www.luxalgo.com/library/concept/obv/) turns are read, though both lines lag at fast reversals.
- Because the line is price-only, some practitioners run it beside a volume-based flow line such as the [Accumulation/Distribution Line](https://www.luxalgo.com/library/concept/accumulation-distribution-line/) and act only when both agree.
- The absolute level is not tradable information: the line has no bounds, no zero anchor of significance, and resets differently depending on chart history, so rules should reference slope and divergence only.

## Williams A/D vs other cumulative lines

- **Accumulation/Distribution Line** (https://www.luxalgo.com/library/concept/accumulation-distribution-line/): Chaikin's A/D Line weights each bar by volume and by where the close sits inside the bar's range. Williams A/D ignores volume and measures close progress against true range extremes, so the two can disagree sharply on high-volume churn days.
- **OBV** (https://www.luxalgo.com/library/concept/obv/): OBV adds or subtracts the entire bar's volume based on close direction alone. Williams A/D grades how far the close traveled but ignores how much traded, so OBV is volume-sensitive and Williams A/D is range-sensitive.
- **Accumulative Swing Index** (https://www.luxalgo.com/library/concept/accumulative-swing-index/): Wilder's ASI is another cumulative price-only line, but it scores each bar with a more elaborate open/close/limit-move formula intended for futures. Williams A/D is the simpler true-range-anchored version.

## FAQ

### Does Williams A/D use volume?

Not in its original form. It is built entirely from price, which surprises many traders given the name. Some platforms ship volume-weighted variants, so verify the formula before relying on it.

### How is it different from the Chaikin Accumulation/Distribution Line?

Chaikin's line multiplies a close-location factor by volume; Williams A/D accumulates the close's distance from a true low or true high with no volume term. They share a name but not a formula.

### What is the main signal traders take from it?

Divergence: price at a new extreme while the line refuses to confirm. It is a warning, not an entry, and it can stay divergent for extended stretches.

### Does the absolute value of the line matter?

No. The line is unbounded and depends on where the calculation started, so only its direction, slope, and relationship to price are meaningful.

## Implementations in the Library

- Williams A/D (LuxAlgo): https://www.luxalgo.com/library/indicator/williams-a-d/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/
- Price Volume Trend: https://www.luxalgo.com/library/concept/price-volume-trend/

---

Source: https://www.luxalgo.com/library/concept/williams-a-d/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/