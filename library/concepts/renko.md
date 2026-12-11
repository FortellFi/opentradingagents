# Renko

A Meta & Composition concept (Chart transforms) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Renko?

Renko is a price-only chart type that rebuilds the market as a series of fixed-size bricks (from the Japanese renga, brick) instead of time-based bars. A new brick prints only when price travels one full brick size beyond the last brick in the trend direction; a reversal brick, in the standard construction, requires two brick sizes, one to negate the current brick and one to print in the opposite color. Nothing prints while price stays inside those thresholds, so the horizontal axis counts brick events rather than uniform time: a volatile hour can generate many bricks while a quiet week generates none. Brick size is the governing parameter, set as a fixed increment or scaled to volatility, commonly from an [ATR](https://www.luxalgo.com/library/concept/atr/) reading.

The construction acts as a noise filter with memory: moves smaller than the brick threshold vanish, so trends render as unbroken staircases of same-colored bricks and consolidation compresses into a few alternating bricks. The cost is discarded information and structural lag. Most implementations build bricks from closing prices, so intrabar extremes are invisible unless the variant adds wicks, and a reversal cannot appear until price has already traveled two brick sizes against the trend. Renko signals therefore look cleaner in hindsight than they are in execution, which is worth keeping front of mind when judging any renko-based system.

## How to construct a Renko chart

Every renko chart follows the same brick logic; the choices are the brick size and the price source.

1. Choose the brick size: a fixed price increment for stable instruments, or a volatility-derived value such as an ATR-based size. Larger bricks filter more noise but confirm every turn later, and ATR-based sizes recalculate over time, so bricks drawn today may not match bricks drawn next week.
2. Print continuation bricks: each time the source price (usually the close) reaches one full brick size beyond the last brick's extreme, add a new brick in that direction; partial moves add nothing.
3. Apply the reversal rule: an opposite-colored brick prints only after price moves two full brick sizes against the last brick, so minor pullbacks never appear on the chart.
4. Note what was discarded: uniform time, intrabar wicks, and volume alignment are all transformed or lost, so cross-check renko structures against the time-based chart before trading them.

## How it's calculated

Rebuilds price as fixed-height bricks that print only when price travels a set distance, removing time and sub-threshold noise from the chart.

```
1. Choose the brick size B: a fixed price increment, a percentage of price, or ATR_n of a base timeframe (n commonly 14)
2. Anchor the first brick at the starting price, commonly rounded to a multiple of B; track the latest brick's top U and bottom D, with U - D = B
3. On each new close C_t (classic close-based Renko): if C_t >= U + B, print an up brick from U to U + B; keep printing bricks while further whole multiples of B are covered
4. If C_t <= D - B, print a down brick from D to D - B, with the same repetition rule
5. A reversal needs 2 × B of adverse travel: after an up brick the next down brick prints only at D - B, which sits 2 × B below U (mirrored for reversals up)
6. If price moves less than the required amount, nothing prints; the x-axis advances one column per brick, not per unit of time
7. Optional variants use intrabar highs and lows instead of closes, or add wicks marking the extreme reached while a brick was forming

  B: brick size in price units (fixed, percent of price, or ATR-based)
  ATR_n: average true range over n bars of the source timeframe, a common way to size B
  n: ATR length when bricks are ATR-sized (default 14)
  U: top edge of the most recent brick
  D: bottom edge of the most recent brick
  C_t: close of source bar t (the common default trigger price)
  t: source bar index
```

Close-based bricks ignore intrabar extremes, so fast spikes can pass without printing; high/low-based variants react sooner.

ATR-sized bricks recompute as ATR changes, which can redraw historical bricks and alter backtests.

Because time is removed, indicators computed on Renko bars differ from their time-bar values, and every direction change costs 2 × B.

## How traders use it

- As a trend filter: a run of same-colored bricks is a simple visual [trend regime](https://www.luxalgo.com/library/concept/trend-regime-label/) read, and traders often require brick-color agreement before taking signals generated on the regular time-based chart.
- As a structure cleaner: because consolidation compresses, ranges, [breakout](https://www.luxalgo.com/library/concept/breakout/) levels, and support and resistance often stand out more clearly on renko than on a cluttered time chart.
- As an input series for indicators: RSI, MACD, or moving averages computed on brick closes tend to whipsaw less, at the price of added lag and of results that do not translate one-to-one back to time-based execution.
- As an exit mechanism: waiting for a reversal brick is effectively a trailing exit two brick sizes behind the last brick's leading edge (volatility-scaled when the brick size derives from ATR), comparable to other members of the [trailing-stop family](https://www.luxalgo.com/library/concept/trailing-method-taxonomy/).

## Renko vs other chart transforms

- **Heikin Ashi** (https://www.luxalgo.com/library/concept/heikin-ashi/): Heikin Ashi keeps one candle per time period and smooths by averaging OHLC values; renko abandons the time axis entirely and prints only when price covers a full brick size.
- **Point & Figure** (https://www.luxalgo.com/library/concept/point-and-figure/): Point & Figure is renko's closest relative: also price-only with a box size, but it stacks Xs and Os in columns and conventionally uses a three-box reversal, versus renko's one brick per box move and two-brick reversal.
- **Alternative Bar Types** (https://www.luxalgo.com/library/concept/alternative-bar-types/): Renko is one member of a wider family of non-time bar constructions (range, kagi, line break, tick, and volume bars) that all resample price by activity rather than by the clock.

## FAQ

### What is the best brick size for Renko?

There is no universal best. Fixed sizes suit instruments with stable price levels; ATR-derived sizes adapt to volatility and are a common platform default. Smaller bricks give earlier but noisier signals, larger bricks the reverse. Be aware that ATR-based sizing recalculates when the chart reloads, so historical bricks can change between sessions, which complicates comparing setups over time.

### Does Renko repaint?

The developing brick can appear and disappear intrabar until the threshold move completes, and ATR-based brick sizes recompute on reload, which can redraw history. Treat only completed bricks as signals and prefer implementations that follow repaint-safe conventions. Even then, the reversal rule means confirmation always arrives two brick sizes after the actual turn.

### Are Renko backtests reliable?

Treat them with suspicion. Renko compresses time, hides intrabar adverse moves, and often assumes fills at exact brick prices that the real market may not have offered when the brick completed. A system that looks smooth on bricks can perform very differently when executed against real time-based data, so validate any renko strategy on tick or bar data before trusting it.

## Implementations in the Library

- Renko Boxes (LuxAlgo): https://www.luxalgo.com/library/indicator/renko-boxes/

## Related concepts

- Kagi: https://www.luxalgo.com/library/concept/kagi/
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

Source: https://www.luxalgo.com/library/concept/renko/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/