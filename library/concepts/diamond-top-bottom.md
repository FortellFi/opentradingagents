# Diamond Top/bottom

A Chart & Candlestick Patterns concept (Reversal chart patterns) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Diamond Tops and Bottoms?

A diamond is a reversal pattern in which price first broadens, making higher highs and lower lows, and then contracts, making lower highs and higher lows, so that the boundary lines trace a four-sided diamond shape. A diamond top forms after an advance and resolves downward through the lower right edge; a diamond bottom mirrors it after a decline. The pattern is effectively a [broadening formation](https://www.luxalgo.com/library/concept/broadening-formation/) that morphs into a symmetrical [triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/).

The sequence tells a story about participation. The broadening half records a volatile, emotional market where each swing overshoots the last, common after a fast run-up or a news-driven spike. The contracting half records the exhaustion of that emotion: rotations shrink, volume tends to fade, and the market coils around a consensus price before breaking. Because the widest point sits in the middle rather than at the start, diamonds are notoriously hard to see while forming and are usually recognized only in their second half.

Diamonds are among the rarer classical patterns, and the literature has treated them mainly as top formations after steep advances, where they often precede fast declines. Their rarity cuts both ways: they are distinctive when genuine, but the temptation to force diamond boundaries onto ordinary chop produces many false identifications.

## How to identify a diamond top or bottom

The defining feature is the sequence: expansion first, contraction second, with real touches on all four boundary segments.

1. Start with a sharp prior move; diamonds after steep advances or declines are the classical setting.
2. Confirm the broadening half: at least two higher highs and two lower lows that let you draw diverging upper and lower lines.
3. Confirm the contracting half: subsequent swings make lower highs and higher lows, letting you draw converging lines that meet the diverging pair at the widest point.
4. Check volume: it often expands through the broadening half and contracts through the narrowing half, though this signature is not universal.
5. Measure the pattern height at the widest point for the [measure rule](https://www.luxalgo.com/library/concept/measure-rule/) objective.
6. Trade only the resolution: a decisive close through a converging boundary completes the pattern, and acceptance back inside negates it.

## How traders use it

- Reversal entry on the boundary break: for a diamond top, short a decisive close below the lower right edge, stop above the most recent lower high, and project the pattern height downward from the break.
- Fast-move anticipation: because diamond tops often follow near-vertical rallies, some traders treat a completed diamond as a signal that the preceding spike may be retraced quickly, and manage targets accordingly rather than holding for a slow trend.
- Filtering out impostors: requiring genuine alternating touches on all four edges, rather than two lines forced over noise, removes most false diamonds; if the widest point is at the start, the structure is a triangle, not a diamond.
- Managing failure: diamonds resolve against the expected direction often enough that a [false breakout](https://www.luxalgo.com/library/concept/false-breakout/) plan, exiting on acceptance back inside the boundary, is part of the trade rather than an afterthought.

## Diamonds vs. adjacent consolidations

- **Broadening Formation** (https://www.luxalgo.com/library/concept/broadening-formation/): A broadening formation keeps expanding until it resolves; a diamond is a broadening phase that folds into a contraction, moving its widest point to the middle.
- **Symmetrical triangle** (https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/): A symmetrical triangle contracts from the start, with its widest point at the left edge; a diamond reaches its widest point mid-pattern after first expanding.
- **Head and Shoulders** (https://www.luxalgo.com/library/concept/head-and-shoulders/): Sloppy head and shoulders tops are sometimes redrawable as diamonds, since both center a dominant middle peak; the diamond read uses four boundary lines instead of a neckline.

## FAQ

### Are diamond patterns reliable?

They are rare, so published statistics rest on small samples and should be held loosely. Pattern researchers have generally reported respectable results for genuine diamonds, but misidentification is the dominant practical risk.

### Are diamonds always reversal patterns?

Mostly they are described as reversals, especially tops after sharp rallies, but continuation resolutions occur. The safer stance is to trade the direction of the actual break rather than assume one.

### Why are diamonds so hard to spot in real time?

During the broadening half the pattern looks like disorderly volatility, and the diamond only becomes drawable once the contraction is underway. Most identifications happen in the second half or after completion.

### What is the price objective from a diamond?

The common convention projects the height at the widest point from the breakout level. Diamond tops after vertical rallies sometimes retrace much of the prior spike, but no objective is dependable.

## Implementations in the Library

- Diamond Top/bottom (LuxAlgo): https://www.luxalgo.com/library/indicator/diamond-top-bottom/

## Related concepts

- Head & Shoulders: https://www.luxalgo.com/library/concept/head-and-shoulders/
- Inverse Head & Shoulders: https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/
- Double Top/bottom: https://www.luxalgo.com/library/concept/double-top-bottom/
- Rounding Top/bottom: https://www.luxalgo.com/library/concept/rounding-top-bottom/
- V-top/V-bottom: https://www.luxalgo.com/library/concept/v-top-v-bottom/
- Island Reversal: https://www.luxalgo.com/library/concept/island-reversal/
- Key Reversal: https://www.luxalgo.com/library/concept/key-reversal/
- Wolfe Waves: https://www.luxalgo.com/library/concept/wolfe-waves/
- Bart Pattern: https://www.luxalgo.com/library/concept/bart-pattern/
- Rare Reversal Patterns: https://www.luxalgo.com/library/concept/rare-reversal-patterns/

---

Source: https://www.luxalgo.com/library/concept/diamond-top-bottom/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/