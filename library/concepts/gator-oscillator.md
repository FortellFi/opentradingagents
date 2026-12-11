# Gator Oscillator

A Momentum & Oscillators concept (Classic single-name oscillators) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Gator Oscillator?

The Gator Oscillator is Bill Williams' histogram view of his own [Alligator](https://www.luxalgo.com/library/concept/alligator/) indicator. Instead of plotting the Alligator's three smoothed moving averages (jaw, teeth, lips) on price, it plots the distances between them as two mirrored histograms around a zero line: the absolute spread between jaw and teeth above zero, and the negative absolute spread between teeth and lips below zero. Each bar is colored green when it is larger than the previous bar and red when it is smaller, so color encodes whether the averages are spreading apart or converging.

Williams framed markets as spending most of their time ranging and only a minority trending, and the Alligator's lines braid together when nothing is happening. The Gator makes that state machine explicit without reading three overlapping lines: shrinking bars on both sides mean the averages are converging and the market is quiet, expanding bars mean a trend is stretching the lines apart. Williams described the sequence with a feeding metaphor: the Gator sleeps, awakens, eats, and gets sated, and each phase has a specific two-color signature.

Reading the phases is a color exercise. Sleeping: both sides print red, typically small, bars, meaning the lines are braided and the market is ranging; Williams' method avoids new entries here. Awakening: one side turns green while the other stays red, the first sign the averages are starting to separate. Eating: both sides print green bars and the trend phase is considered fully underway. Sated: after an eating run, one side flips back to red, warning the move is losing steam and that exits or tightened stops deserve attention.

Because every input is a smoothed, forward-shifted moving average of median price, the Gator is a lagging trend-phase gauge, not a directional signal. It says nothing about whether the trend is up or down; direction has to come from price, the Alligator lines themselves, or a companion tool. Its value is timing participation: staying out while the histograms shrink, and staying with a position while both sides keep printing expanding bars.

## How it's calculated

The Gator is built directly from the Alligator's three smoothed moving averages (SMMAs) of median price, each shifted forward.

```
median price = (high + low) / 2
Jaw = SMMA(median price, 13), shifted 8 bars forward
Teeth = SMMA(median price, 8), shifted 5 bars forward
Lips = SMMA(median price, 5), shifted 3 bars forward
Upper histogram = abs(Jaw - Teeth)
Lower histogram = -abs(Teeth - Lips)

  SMMA: smoothed (Wilder-style) moving average
  shift: number of bars the plotted line is displaced to the right
```

Bars are colored by comparison with the previous bar on the same side: green if larger in absolute size, red if smaller.

Some platforms substitute simple or exponential averages; spreads and phases then differ slightly from the original SMMA version.

## How traders use it

- As a participation filter: traders wait out the sleeping phase and only take Alligator or [fractal](https://www.luxalgo.com/library/concept/williams-fractal/) breakout entries once the Gator is awakening or eating.
- As a trend-maturity gauge for exits: a sated print after a long eating phase is used to tighten stops or scale out rather than to reverse position.
- As a convergence warning: a long run of shrinking red bars often precedes a volatility expansion, so some traders treat deep sleep as a signal to prepare breakout orders in both directions.
- Alongside directional tools such as [Awesome Oscillator](https://www.luxalgo.com/library/concept/awesome-oscillator/) or the [Accelerator](https://www.luxalgo.com/library/concept/accelerator-oscillator/) readings from the same toolkit, since the Gator itself is direction-blind.
- With realistic expectations: because the inputs are shifted, smoothed averages, phase changes arrive late, and in choppy markets awakening signals frequently fail back into sleep.

## Gator Oscillator vs related tools

- **Alligator** (https://www.luxalgo.com/library/concept/alligator/): The Alligator plots the three averages on price; the Gator plots the spreads between them as histograms. Same information, different rendering: the Gator makes convergence and expansion easier to see, the Alligator keeps the directional context.
- **ADX / DMI** (https://www.luxalgo.com/library/concept/adx-dmi-system/): ADX also measures trend strength without direction, but from smoothed directional movement rather than moving-average spreads, and it pairs with the DI lines for direction. The Gator has no directional component at all.
- **Awesome Oscillator** (https://www.luxalgo.com/library/concept/awesome-oscillator/): The Awesome Oscillator is a signed spread of two averages and therefore carries direction. The Gator uses absolute spreads, so it only grades how stretched the structure is, never which way.

## FAQ

### Does the Gator Oscillator tell me which direction to trade?

No. Both histograms are absolute values, so the Gator only describes whether the Alligator's lines are spreading or converging. Direction comes from price structure or the Alligator lines themselves.

### What do green and red bars mean on the Gator Oscillator?

Color compares each bar with the previous one on the same side: green means the spread grew, red means it shrank. The four phase labels (sleeping, awakening, eating, sated) are just combinations of those colors on the two sides.

### Is the Gator Oscillator a standalone system?

No. Williams used it as the phase gauge inside a broader method that supplied entries from fractal breakouts and direction from the Alligator. On its own it lags and gives no price levels.

### Why does the Gator stay flat for long stretches?

Because ranging markets keep the three averages braided together, both spreads sit near zero. Williams considered that the market's normal state; the flat stretches are the design working, not a defect.

## Implementations in the Library

- Gator Oscillator (LuxAlgo): https://www.luxalgo.com/library/indicator/gator-oscillator/

## Related concepts

- Bill Williams Profitunity: https://www.luxalgo.com/library/concept/bill-williams-profitunity/
- Balance of Power: https://www.luxalgo.com/library/concept/balance-of-power/
- CCI: https://www.luxalgo.com/library/concept/cci/
- Williams %R: https://www.luxalgo.com/library/concept/williams-percent-r/
- Ultimate Oscillator: https://www.luxalgo.com/library/concept/ultimate-oscillator/
- True Strength Index: https://www.luxalgo.com/library/concept/true-strength-index/
- Relative Vigor Index: https://www.luxalgo.com/library/concept/relative-vigor-index/
- Awesome Oscillator: https://www.luxalgo.com/library/concept/awesome-oscillator/
- Accelerator Oscillator: https://www.luxalgo.com/library/concept/accelerator-oscillator/
- Elder Ray: https://www.luxalgo.com/library/concept/elder-ray/

---

Source: https://www.luxalgo.com/library/concept/gator-oscillator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/