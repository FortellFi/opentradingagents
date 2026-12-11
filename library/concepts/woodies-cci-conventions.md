# Woodies CCI Conventions

A Momentum & Oscillators reference entry (Classic single-name oscillators) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are Woodies CCI conventions?

Woodies CCI conventions are a rule set for trading the [Commodity Channel Index](https://www.luxalgo.com/library/concept/cci/) popularized by Ken Wood, a futures trader who built an active online following in the early 2000s. Rather than treating CCI as a simple [overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) gauge, the method reads the oscillator panel itself as the chart: trend, patterns, and entries are all defined on the CCI plot, with price consulted mainly for order placement.

The setup uses two CCIs on one panel: a 14-period CCI (the main line) and a 6-period CCI, often called the Turbo CCI or TCCI, which reacts faster and is used for early warnings and confirmation. Trend is defined mechanically: in the common formulation, six or more consecutive bars of the 14-period CCI on one side of the zero line establish a trend in that direction, and trades are then taken only with that trend until the definition flips.

Why traders care: the conventions turn a general-purpose oscillator into a complete, named playbook. Patterns include the Zero-Line Reject (CCI approaches zero from the trend side and turns away, a with-trend entry), trendline breaks drawn on the CCI itself, horizontal-level breaks, the Ghost (a [head-and-shoulders](https://www.luxalgo.com/library/concept/head-and-shoulders/) shape formed on the oscillator), and several countertrend setups reserved for experienced users. The zero line does most of the work, which makes the approach a specialized form of [centerline-regime](https://www.luxalgo.com/library/concept/centerline-regime/) reading. Note that Woodie is also associated with a separate pivot formula, [Woodie pivots](https://www.luxalgo.com/library/concept/woodie-pivots/), which is a different tool despite the shared name.

## How to read a chart the Woodies CCI way

The method is applied on the oscillator panel, in a fixed order.

1. Plot a 14-period CCI and a 6-period CCI together; many practitioners hide price entirely or minimize it, since the system is read from the oscillator.
2. Establish trend: count consecutive 14-period CCI bars on one side of zero; six or more (with no more than a brief poke through in some variants) defines the trend.
3. Look for with-trend patterns first, most commonly the Zero-Line Reject: CCI pulls back toward zero, holds, and hooks back in the trend direction.
4. Draw [trendlines](https://www.luxalgo.com/library/concept/trendline/) and horizontal levels on the CCI plot itself; breaks of those lines are treated as signals in their own right.
5. Take countertrend patterns, such as the Ghost, only with explicit rules and reduced size, since they fight the established zero-line regime.

## How traders use it

- As a complete intraday futures method: trend definition, entry patterns, and exits are all specified on the CCI panel, which appeals to traders who want mechanical structure.
- The Zero-Line Reject is the workhorse trade, functioning like a momentum pullback entry: it buys resumption of an established trend rather than picking tops or bottoms.
- The 6-period Turbo CCI is used as an early-warning line: it often turns before the 14-period line, and agreement between the two is treated as confirmation.
- Traders outside the full system borrow individual pieces, especially the six-bars-beyond-zero trend definition and oscillator trendline breaks.
- Limitations are real: the rules are discretionary at the margins, pattern definitions vary between practitioners, and in choppy conditions the zero-line trend definition flips frequently and produces whipsaws.

## Woodies CCI conventions vs. related concepts

- **CCI** (https://www.luxalgo.com/library/concept/cci/): CCI is the underlying indicator: a normalized deviation of price from its average. Woodies conventions are a trading methodology layered on top of it, with their own trend definition and named patterns.
- **Centerline regime** (https://www.luxalgo.com/library/concept/centerline-regime/): Centerline-regime reading is the general idea that which side of zero an oscillator occupies defines bias. Woodies conventions are a specific, rule-heavy implementation of that idea using CCI and a bar-count threshold.
- **Woodie pivots** (https://www.luxalgo.com/library/concept/woodie-pivots/): Woodie pivots are a pivot-point price-level formula associated with the same community. They are price levels, not oscillator rules, and the two tools are independent despite the shared name.

## FAQ

### What CCI settings does the Woodies method use?

A 14-period CCI as the main line and a 6-period CCI (the Turbo or TCCI) as the fast line, plotted together on one panel.

### What is a Zero-Line Reject?

A with-trend entry where the 14-period CCI pulls back toward the zero line, fails to cross meaningfully, and turns back in the trend direction. It is the most traded pattern in the system.

### Do Woodies CCI traders look at price at all?

Mostly for execution. The method's distinctive feature is reading trend and patterns on the CCI panel itself; some practitioners famously trade with the price chart hidden, though that is a stylistic choice rather than a requirement.

### Does the method work outside intraday futures?

The patterns can be drawn on any liquid market and timeframe, but the conventions were developed and popularized in intraday index futures, and there is no rigorous public evidence of an edge in any setting. Treat it as a structured discretionary framework, not a verified system.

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
- Gator Oscillator: https://www.luxalgo.com/library/concept/gator-oscillator/

---

Source: https://www.luxalgo.com/library/concept/woodies-cci-conventions/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/