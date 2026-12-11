# Bar Counting H1/H2

Also known as: H1/H2, L1/L2, High 2, Low 2, second entries.
A Market Structure concept (Structure events) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Bar Counting (High 1/High 2, Low 1/Low 2)?

Bar counting is Al Brooks' method of numbering the attempts a pullback makes to end. In a bull trend pullback, each bar whose high rises above the prior bar's high is an attempt to resume the trend: the first is a High 1 (H1), and if the pullback continues lower and a later bar again trades above its prior bar's high, that is a High 2 (H2). Rallies in a bear trend are counted the same way with lows, as Low 1 (L1) and Low 2 (L2). The bar that sets up an attempt is the signal bar, and the standard entry is a stop order one tick beyond it.

The count exists because pullbacks often come in two legs. Brooks teaches that the first attempt to resume a trend frequently fails, so the second attempt (an H2 in a bull trend, an L2 in a bear trend) is commonly the better entry: the correction has had both legs, often an ABC shape, and traders who bet against the trend on the failed first attempt are trapped when the second one triggers. In strong trends, pullbacks are shallow and H1 or L1 entries work; in weaker trends and in [trading ranges](https://www.luxalgo.com/library/concept/trading-range/), traders wait for the second entry.

The count extends and resets. A third attempt is a High 3 or Low 3, which Brooks associates with wedge flags ([three pushes](https://www.luxalgo.com/library/concept/three-drives/)); by a fourth, the pullback has lasted long enough to question the trend itself. The count restarts when the trend makes a new extreme, and a failed H2 or L2 (triggered, then broken through the signal bar's other end) is information in its own right, often a sign of a range or a reversal. The method runs through Brooks' Reading Price Charts Bar by Bar (Wiley, 2009) and his three-volume Trading Price Action series.

## How to count H1 and H2 in a bull pullback

Count bars, not swings; the L1/L2 count in a bear rally mirrors every step using lows.

1. Start in a bull trend: higher highs, with price holding above a rising moving average (Brooks uses the 20-bar exponential moving average).
2. Wait for the pullback: one or more bars with lower highs.
3. The first bar whose high exceeds the prior bar's high is the High 1. If the pullback then resumes with lower highs, keep counting.
4. The next bar whose high exceeds the prior bar's high is the High 2. The entry is a buy stop one tick above the H2 signal bar, with the protective stop below that bar or below the pullback low.
5. Continue to H3 and H4 if needed, and reset the count when price makes a new trend high.

## How traders use it

- As second-entry timing: in a pullback to the moving average, traders skip the H1 and wait for the H2, accepting a later entry in exchange for a completed two-legged correction.
- As a strength gauge: a trend in which H1s keep working is strong; one that needs H2s, H3s and wedges to resume is weakening.
- Inside trading ranges: H2 buys near the range low and L2 sells near the range high are standard setups, because ranges reward second attempts at their extremes and punish breakouts.
- With the rest of Brooks' vocabulary: counts are read alongside spikes, channels and [final flags](https://www.luxalgo.com/library/concept/final-flag/), where a late-trend second entry that fails can mark the end of the trend.

## Bar counting vs related concepts

- **Pullback** (https://www.luxalgo.com/library/concept/pullback/): A pullback is the counter-trend move itself. Bar counting is a way of timing its end, numbering the bar-by-bar attempts to resume the trend.
- **Corrective Leg** (https://www.luxalgo.com/library/concept/corrective-leg/): The corrective leg is the structural segment between impulses. Bar counting subdivides it into attempts and treats the second as the common end of a two-legged correction.
- **Two-bar Reversal** (https://www.luxalgo.com/library/concept/two-bar-reversal/): A two-bar reversal is a specific reversal shape. An H2 or L2 can form from many bar shapes; it is defined by its place in the count, not by its own anatomy, though a strong reversal bar makes a better signal bar.

## FAQ

### What is a High 2 in trading?

In Al Brooks' terminology, a High 2 is the second attempt, during a bull trend pullback or near a range low, for a bar to trade above the prior bar's high. It marks a two-legged pullback and is a classic buy setup, entered with a stop one tick above the signal bar. The bearish mirror is a Low 2.

### Why is the second entry considered better than the first?

Brooks teaches that many pullbacks need two legs, so the first attempt to resume often fails and traps traders, while the second comes after both legs are complete. That is a tendency taught from chart reading, not a published statistic, and in strong trends the first entry is often the one that works.

### Which bar gets the H1 or H2 label?

Usage varies. Some traders label the bar that trades above the prior bar's high; others label the signal bar before it, where the entry order is placed. Either works if applied consistently, because the trade is the same: a stop one tick beyond the signal bar.

### Does bar counting work on any timeframe?

The rules only compare each bar with the one before, so they apply to any timeframe. Brooks teaches mostly from the 5-minute E-mini S&P 500 chart; lower timeframes print more counts and more noise, higher ones fewer, slower setups.

## Implementations in the Library

- Bar Counting H1/H2 (LuxAlgo): https://www.luxalgo.com/library/indicator/bar-counting-h1-h2/

## Related concepts

- Break of Structure: https://www.luxalgo.com/library/concept/break-of-structure/
- Change of Character: https://www.luxalgo.com/library/concept/change-of-character/
- Swing Failure Pattern: https://www.luxalgo.com/library/concept/swing-failure-pattern/
- Internal vs External Structure: https://www.luxalgo.com/library/concept/internal-vs-external-structure/
- Strong vs Weak Swings: https://www.luxalgo.com/library/concept/strong-vs-weak-swings/
- Structure Invalidation: https://www.luxalgo.com/library/concept/structure-invalidation/
- Impulse Leg: https://www.luxalgo.com/library/concept/impulse-leg/
- Corrective Leg: https://www.luxalgo.com/library/concept/corrective-leg/
- Expansion → Retracement → Consolidation Cycle: https://www.luxalgo.com/library/concept/expansion-retracement-consolidation-cycle/
- Measured Move: https://www.luxalgo.com/library/concept/measured-move/

---

Source: https://www.luxalgo.com/library/concept/bar-counting-h1-h2/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/