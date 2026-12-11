# Real Yields

A Breadth, Sentiment & External Data reference entry (Macro/intermarket) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are real yields?

Real yields are government bond yields adjusted for expected inflation: what lenders earn in purchasing-power terms. The standard US measure is the yield on Treasury Inflation-Protected Securities (TIPS), with the 10-year TIPS yield serving as the benchmark real rate. Subtracting the real yield from the matched nominal Treasury yield gives the breakeven rate, the market's implied inflation expectation.

Traders far from the bond market watch real yields because they set the opportunity cost of everything else. When the real return on a riskless bond is deeply negative, holding zero-yield gold or distant-cash-flow growth stocks costs little; when real yields rise, the hurdle rate rises with them. The 2022 tightening is the textbook case: the US 10-year real yield climbed from around minus 1% to well above 1%, alongside a broad derating of long-duration assets. Correlations are regime-dependent, but few macro series carry as defensible a causal story.

## How to read real yields

Two free daily series cover most of what a trader needs:

1. Pull the 10-year real yield (FRED: DFII10) and the 10-year breakeven (T10YIE); together they split the nominal yield into a real and an inflation component.
2. Classify the regime by sign and level: deeply negative real yields have accompanied speculative booms, while sustained positive levels raise the bar for non-yielding assets.
3. Weight the rate of change: fast real-yield spikes have mattered more for risk assets than slow grinds to the same level.
4. Decompose nominal moves: yields rising on breakevens is an inflation story; yields rising on the real leg is tightening financial conditions.
5. Cross-check the dollar, since real-rate differentials drive currencies; see [DXY correlation regimes](https://www.luxalgo.com/library/concept/dxy-correlation-regimes/).

## Why there's no indicator for this

Real yields come out of the TIPS market and curve fitting, not out of any chart's price and volume. The daily numbers traders quote are the Treasury's fitted real curve or FRED's DFII series, built from TIPS quotes across maturities; breakevens additionally need the matched nominal yield. Where a platform exposes these as quotable symbols, charting them directly is the honest path. What no script can do is compute a real yield from the symbol you happen to be trading, and vendor 'real rate' analytics are packaged curve models on licensed bond data, with in-house adjustments for TIPS liquidity premia and inflation seasonality.

## How traders use it

- Gold framing: the inverse link between gold and 10-year real yields is one of the most-watched macro pairings, often visualized with [ratio charts](https://www.luxalgo.com/library/concept/ratio-charts/); it runs strong in some regimes and loose in others, as gold's resilience to positive real rates after 2022 showed.
- Equity style context: rising real yields are associated with long-duration growth underperforming value, a backdrop for relative trades tracked with [relative strength comparative](https://www.luxalgo.com/library/concept/relative-strength-comparative/).
- Crypto backdrop: bitcoin has traded partly as a real-rate-sensitive asset in its institutional era, so macro desks set real yields beside [crypto cycle models](https://www.luxalgo.com/library/concept/crypto-cycle-models/) when framing cycle risk.
- Macro dashboard: real yields, the dollar, and credit conditions anchor the regime dashboard within [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/); volatility gauges like the [VIX](https://www.luxalgo.com/library/concept/vix/) tend to react when real rates move fast rather than far.

## FAQ

### Where do I find real yields?

FRED publishes daily 5- through 30-year real yields from the Treasury's fitted TIPS curve (the DFII series), and Treasury.gov posts the daily real yield curve. Both are free.

### What does a negative real yield mean?

The safest asset is priced to return less than expected inflation. Historically that has coincided with very easy policy or flight to safety, and it flatters gold, growth equities, and other long-duration assets.

### What is the breakeven rate?

Nominal yield minus real yield at a matched maturity: the inflation rate at which nominal Treasuries and TIPS would pay the same. It is read as market-implied inflation expectation, with caveats for liquidity and risk premia.

### Why do real yields matter more than nominal yields for gold?

Gold pays nothing, so its competition is the after-inflation return on bonds. Nominal yields can rise purely on inflation expectations, which is not clearly bearish for gold; a rising real yield raises the true opportunity cost.

## Related concepts

- Intermarket Analysis: https://www.luxalgo.com/library/concept/intermarket-analysis/
- Yield Curve: https://www.luxalgo.com/library/concept/yield-curve/
- Credit Spreads: https://www.luxalgo.com/library/concept/credit-spreads/
- DXY Correlation Regimes: https://www.luxalgo.com/library/concept/dxy-correlation-regimes/
- ES Fair-value Basis: https://www.luxalgo.com/library/concept/es-fair-value-basis/

---

Source: https://www.luxalgo.com/library/concept/real-yields/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/