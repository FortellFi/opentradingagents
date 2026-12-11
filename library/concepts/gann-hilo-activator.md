# Gann HiLo Activator

A Trend concept (Trend-following systems) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Gann HiLo Activator?

The Gann HiLo Activator is a trailing trend line built from two simple moving averages: one of the highs and one of the lows, each over a short lookback (3 periods is the common default). While the market is in an up state, the indicator plots the smoothed lows beneath price as trailing support; a close below that line flips the state, and the indicator switches to plotting the smoothed highs above price as trailing resistance. The result is a stepped line that hugs one side of price at a time and swaps sides only on a close through it.

Despite the name, it does not come from W.D. Gann's own writings. Robert Krausz introduced it in the 1990s as part of his Gann-inspired swing-trading work, and it reached a wide audience through a 1998 feature in Technical Analysis of Stocks & Commodities, where the line served as the stop and confirmation layer of his New Gann Swing Chartist plan. It has since become a standard alternative to volatility-based trailers such as [Supertrend](https://www.luxalgo.com/library/concept/supertrend/): it keys off smoothed highs and lows rather than an ATR multiple, so its distance from price adapts to recent bar range instead of an explicit volatility term.

Mechanically it is a compact state machine layered on two short [SMAs](https://www.luxalgo.com/library/concept/sma/). Every bar has two candidate values, the average of recent highs and the average of recent lows, and the current state decides which one is active and visible. Because only a close can flip the state, intrabar pokes through the line do not change it, which filters some of the noise that a stop resting exactly at the line would absorb. The one-sided, stair-stepped plot also makes it a simple form of [dynamic support and resistance](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/): in an up state the low-side line marks where pullbacks should hold, and in a down state the high-side line marks where rallies should stall.

Its appeal is parsimony. One short lookback controls everything, there is no acceleration factor to tune, and the flip rule is unambiguous, which makes the indicator easy to test and hard to overfit compared with multi-parameter systems. The trade-off is the usual one for tight trailers: in a trending market the line rides the move and keeps a position in, while in a range it flips repeatedly and bleeds small losses. Variants substitute other average types, such as an [EMA](https://www.luxalgo.com/library/concept/ema/) or [VWMA](https://www.luxalgo.com/library/concept/vwma/) of highs and lows, or lengthen the lookback, and the same high/low-average idea underlies the SSL channel popular on forex forums, which plots both lines at once with a longer default.

## How to identify the Gann HiLo Activator state on a chart

The indicator draws a single stepped line that is always on one side of price; reading it is a matter of knowing which side is active and when it flips.

1. Apply the indicator with its default 3-period length. You should see one stair-stepped line hugging price, not a pair of averages weaving through the bars.
2. Note the side: a line below the bars is the smoothed low series, meaning the state is up and the line is trailing support; a line above the bars is the smoothed high series, meaning the state is down.
3. Watch for flips: the state changes only when a bar closes beyond the active line, after which the plot jumps to the opposite side. Mark recent flip bars to see the indicator's rhythm on that symbol.
4. Judge the fit: several flips in quick succession mean the market is ranging and the settings are too tight for conditions, while long stretches on one side mean the line is tracking a usable trend.

## How it's calculated

The Gann HiLo Activator is a stepped trailing line that flips between a short average of highs and a short average of lows as price changes sides.

```
1. HiAvg_t = (Σ H_{t-i} over i = 1..n) / n, the simple average of the previous n highs
2. LoAvg_t = (Σ L_{t-i} over i = 1..n) / n, the simple average of the previous n lows
3. If C_t > HiAvg_t, set trend_t = up; if C_t < LoAvg_t, set trend_t = down; otherwise trend_t = trend_{t-1}
4. HiLo_t = LoAvg_t while trend_t = up (a support step below price)
5. HiLo_t = HiAvg_t while trend_t = down (a resistance step above price)

  H_{t-i}: high of the bar i bars before bar t
  L_{t-i}: low of the bar i bars before bar t
  C_t: close of bar t
  t: bar index
  i: offset inside the averaging window
  n: averaging length (default 3)
  HiAvg_t: moving average of the previous n highs
  LoAvg_t: moving average of the previous n lows
  trend_t: activator state at bar t, up or down
  HiLo_t: plotted Gann HiLo Activator value
```

Robert Krausz's original uses n = 3 with simple averages of the prior bars' highs and lows.

Some platforms average the current n bars instead of the prior ones, or offer EMA or SMMA smoothing; both shift the flip points slightly.

The flip of trend_t, price closing across the line, is the standard signal reading.

## How traders use it

- As a trend-state switch: long bias while closes hold above the low-side line, short or flat once a close flips it, the same flip logic Parabolic SAR uses but without an acceleration factor.
- As a trailing stop: the active line is a ready-made stop location that moves with the smoothed highs or lows, tightening naturally when bars shrink and backing off when they widen.
- As a filter for faster entry triggers: [breakout](https://www.luxalgo.com/library/concept/breakout/) or crossover signals are taken only in the direction of the current HiLo state, with the lookback lengthened to slow the flips on noisy symbols.
- As a pullback map: in an up state, tests of the line that hold become entries in the trend's direction, the same way traders buy tags of a rising average.
- As one input in a regime read: pairing the flip state with a [trend regime label](https://www.luxalgo.com/library/concept/trend-regime-label/) or an [MA slope filter](https://www.luxalgo.com/library/concept/ma-slope-filter/) screens out the flat conditions where tight trailers whipsaw worst.

## Gann HiLo Activator vs other trend-following lines

- **Supertrend** (https://www.luxalgo.com/library/concept/supertrend/): Both are flip-on-close trailing lines, but Supertrend sets its distance as an ATR multiple while the HiLo Activator uses short averages of the highs and lows themselves. Supertrend gives explicit volatility control; the HiLo line sits closer to price and flips sooner.
- **EMA** (https://www.luxalgo.com/library/concept/ema/): A single EMA of closes gets crossed constantly in chop and carries no built-in state. The HiLo Activator separates the high and low sides and changes its reading only on a close through the active line.
- **Moving Average Crossovers** (https://www.luxalgo.com/library/concept/moving-average-crossovers/): Crossover systems compare two averages of closes and lag by the slower length. The HiLo flip compares price itself with a short high/low average, so state changes arrive faster but whipsaw more in ranges.

## FAQ

### Did W.D. Gann create the Gann HiLo Activator?

No. Robert Krausz introduced the indicator in the 1990s; it appeared in Technical Analysis of Stocks & Commodities in 1998 as part of a swing-trading plan inspired by Gann's methods. The name credits the influence, not the authorship: nothing in Gann's own writings defines this line.

### What is the default setting for the Gann HiLo Activator?

Most implementations default to a 3-period simple moving average applied separately to highs and lows, following Krausz's description. Longer lookbacks flip less often and trail price more loosely; some versions substitute other moving-average types or add an offset. There is no single correct length, only a trade-off between whipsaw and lag.

### Is the Gann HiLo Activator the same as the SSL channel?

They are close relatives. The SSL indicator popular on forex forums also builds moving averages of the highs and the lows, typically with a longer default length, and flips on a close through the far line, but it usually plots both lines as a channel. The HiLo Activator shows only the active side as a single stepped line, so the signals are similar while the presentation and defaults differ.

### Can the Gann HiLo Activator be used as a trailing stop?

Yes, that is its most natural role: the active line is a moving stop that follows the smoothed lows in an uptrend and the smoothed highs in a downtrend. Two caveats apply: flips are evaluated on the close, so an order resting at the line can fill earlier intrabar, and price can gap well beyond the line, so it defines intent rather than a worst-case exit price.

### Does the Gann HiLo Activator repaint?

Historical values do not redraw, since the line is computed from completed highs and lows. The live bar is the only moving part: a flip signaled mid-bar can vanish if the close comes back across the line, which is why careful implementations confirm state changes on bar close.

### How is the Gann HiLo Activator different from Parabolic SAR?

Both trail price and flip when crossed, but Parabolic SAR accelerates toward price as a trend ages, forcing an exit even when nothing has retraced, while the HiLo line simply follows the recent highs or lows at a fixed lookback. SAR embeds a time-based exit; the HiLo Activator waits for price to actually give ground.

### What markets and timeframes does the Gann HiLo Activator work on?

The construction is generic: anything with highs and lows can drive it, from intraday charts to weeklies. What changes is flip frequency; short lookbacks on noisy intraday data flip constantly, so traders lengthen the period or move up a timeframe rather than change the logic.

## Implementations in the Library

- Gann HiLo Activator (LuxAlgo): https://www.luxalgo.com/library/indicator/gann-hilo-activator/

## Related concepts

- Supertrend: https://www.luxalgo.com/library/concept/supertrend/
- Parabolic SAR: https://www.luxalgo.com/library/concept/parabolic-sar/
- Chandelier Stop: https://www.luxalgo.com/library/concept/chandelier-stop/
- Donchian Trend Rules: https://www.luxalgo.com/library/concept/donchian-trend-rules/
- ATR Trailing Regime: https://www.luxalgo.com/library/concept/atr-trailing-regime/
- Alligator: https://www.luxalgo.com/library/concept/alligator/
- NRTR: https://www.luxalgo.com/library/concept/nrtr/
- Chande Kroll Stop: https://www.luxalgo.com/library/concept/chande-kroll-stop/
- Halftrend: https://www.luxalgo.com/library/concept/halftrend/
- Trend Magic: https://www.luxalgo.com/library/concept/trend-magic/

---

Source: https://www.luxalgo.com/library/concept/gann-hilo-activator/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/