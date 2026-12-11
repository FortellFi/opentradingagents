# ES Fair-value Basis

A Breadth, Sentiment & External Data reference entry (Macro/intermarket) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the ES fair-value basis?

The ES fair-value basis is the gap between the S&P 500 E-mini futures price and the contract's theoretical fair value implied by cost of carry. Fair value equals the cash index level, plus financing to expiry at a money-market rate, minus the dividends the index is expected to pay before expiration. Futures normally trade close to that number because index arbitrage desks buy one leg and sell the other whenever the gap exceeds transaction costs.

The basis is really two numbers: the raw spread, ES minus SPX, which anyone can chart, and the rich/cheap measure, the raw spread minus fair value, which requires the carry model. The pre-open 'fair value' line on financial TV is the latter at work: with the cash market closed overnight, ES relative to fair value implies where the index should open.

The basis also has a calendar life: it converges toward zero into expiry, and each quarterly roll reprices the financing leg. How rich the roll trades, often expressed as an implied repo rate, gauges how hard levered investors lean on dealer balance sheets for equity exposure.

## How to read ES against fair value

You do not need to run the carry model yourself to read it correctly:

1. Take the day's fair value from a vendor or broker note; it changes daily with rates, expected dividends, and days to expiry.
2. Pre-open, compare ES with fair value rather than with the prior cash close: futures up but below fair value still imply a softer open.
3. Intraday, watch the raw spread's stability: a basis that suddenly widens or collapses flags index-arbitrage programs or funding stress, not a sentiment shift.
4. Around quarterly rolls, quote the basis off a single contract, since front and back months carry different fair values.

## Why there's no indicator for this

The raw ES-minus-SPX spread is honest symbol math, but fair value needs inputs no chart carries: a term financing rate matched to the contract's expiry, a forecast of dividends across all index constituents to expiration, and exact day counts. Dividend forecasts are licensed datasets, and the financing leg has to be extracted from rates data. A script reading ES candles alone knows neither leg, so it cannot label the future rich or cheap; the fair-value figures quoted each morning come from desks and vendors maintaining those inputs.

Trading hours add another wrinkle: the cash index only updates during equity market hours, so any overnight basis is measured against a stale close or a modeled proxy, one more judgment baked into published numbers rather than observable on a chart.

## How traders use it

- Implied open: the standard pre-market translation of overnight futures movement into an expected cash open, framing gap risk before the bell.
- Flow forensics: session-time basis dislocations point to large program trades or strained arbitrage capacity; in stress episodes such as March 2020, futures at times traded well away from carry-model values as dealer balance sheets tightened.
- Leverage barometer: a rich roll, with implied repo well above actual funding rates, signals heavy demand for long futures exposure; positioning reads such as [COT analysis](https://www.luxalgo.com/library/concept/cot-analysis/) are often laid alongside it.
- Cross-market carry lens: the same financing logic shows up in crypto as the [funding rate](https://www.luxalgo.com/library/concept/funding-rate/), and desks fold both into [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/) when judging risk appetite.

## FAQ

### What does 'fair value' mean before the open?

The level where futures should trade given the prior cash close, financing costs, and expected dividends. Comparing live ES against that number gives the implied direction of the open.

### Why do futures usually trade above the cash index?

When short-term rates exceed the index dividend yield, carry is positive and fair value sits above spot. In low-rate eras the relationship flipped and futures traded at a discount. Neither state is a forecast; it is arithmetic.

### Does the basis predict market direction?

No. It is a financing and arbitrage measure; deviations describe flows, funding conditions, and dealer capacity. Directional risk pricing lives elsewhere, for example in the [VIX](https://www.luxalgo.com/library/concept/vix/) and index [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/).

### What is implied repo?

The financing rate embedded in the futures price: the rate at which buying the basket and selling the future breaks even at expiry. Comparing it with money-market rates shows whether futures longs are paying a premium for leverage.

## Related concepts

- Intermarket Analysis: https://www.luxalgo.com/library/concept/intermarket-analysis/
- Yield Curve: https://www.luxalgo.com/library/concept/yield-curve/
- Credit Spreads: https://www.luxalgo.com/library/concept/credit-spreads/
- Real Yields: https://www.luxalgo.com/library/concept/real-yields/
- DXY Correlation Regimes: https://www.luxalgo.com/library/concept/dxy-correlation-regimes/

---

Source: https://www.luxalgo.com/library/concept/es-fair-value-basis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/