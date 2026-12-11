# Kagi

A Meta & Composition concept (Chart transforms) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Kagi Chart?

A Kagi chart is a Japanese price-only chart that ignores time entirely: the line extends vertically while price moves in the current direction and turns only when price reverses by a predefined amount. The result is a series of connected vertical lines and short horizontal shoulders whose spacing reflects how price moved, not when. Sessions with no meaningful movement add nothing to the chart, while a volatile day can add several turns.

Kagi's distinctive feature is line thickness. The line is drawn thick (traditionally called yang) after price exceeds the prior swing high and thin (yin) after it breaks the prior swing low. Thickness changes therefore mark the moments when the market takes out a previous extreme, embedding a simple structure-break signal directly into the chart's appearance rather than requiring separate analysis of [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/).

Traders use Kagi for the same reason they use other time-independent transforms: filtering. By requiring a minimum reversal (a fixed amount, a percentage, or an ATR multiple in modern implementations) before the line turns, Kagi suppresses noise that candlestick charts render faithfully, making trends and their genuine interruptions easier to see. The cost is the usual one for such transforms: intrabar detail, gaps, and time-based context such as [session behavior](https://www.luxalgo.com/library/concept/trading-sessions/) are discarded, and the chart's character depends heavily on the chosen reversal size.

## How to read a Kagi chart

Kagi charts are read from line direction, thickness changes, and the pattern of shoulders and waists.

1. Note the reversal setting first: a fixed amount, percentage, or ATR multiple. Every structure on the chart is conditional on this choice, and different settings can tell different stories.
2. Follow the vertical lines for direction: the line rises while price advances and only turns after a full reversal-sized move against it, drawn as a short horizontal connector to a new vertical line.
3. Watch thickness changes: the line turns thick when price exceeds the previous Kagi high (a shoulder) and thin when it breaks the previous Kagi low (a waist). These are the chart's built-in breakout markers.
4. Track the sequence of shoulders and waists: rising waists and rising shoulders describe an uptrend in Kagi terms; a series of falling shoulders warns the advance is failing.
5. The classic signal set is thickness-based: thin turning thick is the traditional buy indication, thick turning thin the traditional sell indication, typically confirmed against higher-timeframe context rather than traded blind.

## How traders use it

- As a trend filter: many traders take directional bias from the Kagi line's thickness and direction, then execute entries on a conventional chart, keeping the noise-filtering benefit without giving up execution detail.
- As a structure-break detector: because thickness flips exactly when a prior extreme is taken out, Kagi automates a piece of swing analysis that is otherwise done by eye or with a [zigzag](https://www.luxalgo.com/library/concept/zigzag/) overlay.
- For support and resistance clarity: repeated shoulders or waists near the same level stand out sharply on a Kagi chart, since all sideways noise between tests has been compressed away.
- With volatility-adaptive settings: ATR-based reversal amounts keep the chart's sensitivity roughly constant across regimes, whereas fixed amounts make the chart hyperactive in volatile periods and inert in quiet ones.
- Honest limitation: signals arrive only after a full reversal-sized move has already happened, so Kagi entries and exits are structurally late, and no backfilled time axis exists for aligning it with time-based indicators.

## Kagi vs related chart transforms

- **Renko** (https://www.luxalgo.com/library/concept/renko/): Renko builds uniform bricks of fixed size, so every advance is quantized into equal steps. Kagi draws continuous lines of arbitrary length and adds the thickness signal tied to prior extremes, which Renko lacks.
- **Point & Figure** (https://www.luxalgo.com/library/concept/point-and-figure/): Point and figure also uses a reversal filter but stacks Xs and Os in columns with a box size, supporting its own counting methods. Kagi has no box quantization and encodes breakouts through line thickness instead of column patterns.
- **Line Break** (https://www.luxalgo.com/library/concept/line-break/): Line break charts reverse based on closes exceeding the extreme of the prior n lines, so the filter is self-scaling from recent lines. Kagi uses an explicit user-chosen reversal amount, making its sensitivity a direct parameter.

## FAQ

### What reversal amount should a Kagi chart use?

There is no canonical value. Traditional descriptions used fixed amounts, while modern implementations often use a percentage or an ATR multiple so sensitivity adapts to the instrument. The setting should be chosen per instrument and tested, since it defines every structure on the chart.

### What do yin and yang lines mean on a Kagi chart?

They are the thin and thick line states. The line becomes thick (yang) when price exceeds the prior Kagi high and thin (yin) when it breaks the prior Kagi low, so thickness flips mark breaks of the previous swing extreme.

### Are Kagi charts good for intraday trading?

They can be, since they compress quiet periods and highlight movement, but the reversal filter makes signals late by construction and the missing time axis removes session context. Many intraday traders use Kagi for bias and a time-based chart for execution.

### Do Kagi charts repaint?

The current line updates while price moves, and a pending turn only becomes fixed once the reversal threshold is met, so the last segment is mutable in real time. Completed lines do not change.

## Implementations in the Library

- Kagi (LuxAlgo): https://www.luxalgo.com/library/indicator/kagi/

## Related concepts

- Renko: https://www.luxalgo.com/library/concept/renko/
- Point & Figure: https://www.luxalgo.com/library/concept/point-and-figure/
- Line Break: https://www.luxalgo.com/library/concept/line-break/
- Alternative Bar Types: https://www.luxalgo.com/library/concept/alternative-bar-types/
- Custom Indices/baskets: https://www.luxalgo.com/library/concept/custom-indices-baskets/
- Chart Scales: https://www.luxalgo.com/library/concept/chart-scales/
- Volume-adjusted Time: https://www.luxalgo.com/library/concept/volume-adjusted-time/
- EquiVolume: https://www.luxalgo.com/library/concept/equivolume/
- Heikin Ashi: https://www.luxalgo.com/library/concept/heikin-ashi/
- Ratio/spread Charts: https://www.luxalgo.com/library/concept/ratio-spread-charts/

---

Source: https://www.luxalgo.com/library/concept/kagi/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/