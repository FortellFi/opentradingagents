# sell-in-May

Also known as: Halloween indicator.
A Time, Sessions & Seasonality reference entry (Calendar effects) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the sell-in-May effect?

"Sell in May and go away" is the adage that equities earn most of their return from November through April and comparatively little from May through October. Its formalized version is the Halloween indicator: hold stocks for the winter half-year, step aside for the summer half. The saying is old London market lore; the long form ends "come back on St Leger's Day," the September horse race that traditionally closed the English social season.

It earned academic standing when Bouman and Jacobsen documented the half-year gap in a 2002 American Economic Review study, finding lower average summer returns in 36 of the 37 country markets examined, with follow-up work tracing the pattern through long histories of UK data.

The honest claim is narrower than the slogan: May-October returns have averaged lower than November-April, not negative, and many summers rally hard. Skeptics point to a handful of autumn crashes skewing the averages and to data mining across countless possible calendar splits. Out-of-sample evidence since 2002 is contested, with some studies claiming international persistence while recent US summers have often been strong.

## Why there's no indicator for this

Sell-in-May is a calendar rule, not a market measurement. The dates come from the civil calendar rather than from any measured market rhythm of the kind [fixed time cycles](https://www.luxalgo.com/library/concept/fixed-time-cycles/) try to extract, and the claim behind them is a multi-decade average of half-year returns. An overlay could shade May through October, but shading is not information; each year contributes exactly one observation, and nothing on the chart says whether this summer will be one of the weak ones.

Validating the rule needs long total-return histories, since dividends matter over six-month holds, ideally across many countries to escape single-market data mining, plus cost and tax assumptions for the switching itself. That is a research job for [seasonality tooling](https://www.luxalgo.com/library/concept/seasonality-tooling/) over decades of data, not a live indicator computation.

## How traders use it

- Allocation tilt: some allocators trim risk or rotate defensively for the summer half rather than exit outright, treating the effect as a modest headwind estimate.
- Entry context: swing traders weigh fresh longs in the historically weaker half less aggressively, preferring a full month-by-month seasonal map to the crude binary split.
- Re-entry anchor: the Halloween side of the rule, adding exposure around November 1, serves as a scheduling anchor into the historically stronger half.
- Skeptical verification: practitioners retest the split on their own market and era before acting, since the gap's size and reliability vary widely by country and period.

## Sell-in-May vs related seasonal frames

- **Month-of-year Seasonality** (https://www.luxalgo.com/library/concept/month-of-year-seasonality/): Monthly seasonality estimates each month separately; sell-in-May collapses the year into one binary split, cruder but with fewer parameters to overfit.
- **Long-horizon Calendar Cycles** (https://www.luxalgo.com/library/concept/long-horizon-calendar-cycles/): Presidential and decennial patterns need years per observation; sell-in-May delivers one per year. Both live and die on small samples.

## FAQ

### What are the exact sell-in-May dates?

The classic rule exits at the end of April and re-enters around November 1, hence the name Halloween indicator. There is no official standard; studies shift the boundaries by days without changing the broad result.

### Does sell-in-May still work?

Contested. Long international histories show lower average summer returns, and some out-of-sample studies find persistence, but recent US summers have frequently been strong. Many published calendar patterns, such as [day-of-week effects](https://www.luxalgo.com/library/concept/day-of-week-effects/), also faded after publication.

### Is May through October actually negative?

No. The documented pattern is lower average returns, typically still positive. Sitting out the summer has meant missing sizable rallies in many years, which is why switching strategies are disputed.

### Is switching better than buy-and-hold?

Studies disagree once dividends, transaction costs, and taxes are counted. Switching reduced drawdowns in some samples and lagged badly in others; there is no consensus that it beats staying invested.

## Related concepts

- Day-of-week Effects: https://www.luxalgo.com/library/concept/day-of-week-effects/
- Month-of-year Seasonality: https://www.luxalgo.com/library/concept/month-of-year-seasonality/
- Turn-of-month Effects: https://www.luxalgo.com/library/concept/turn-of-month-effects/
- January Effect: https://www.luxalgo.com/library/concept/january-effect/
- Buyback Blackout Windows: https://www.luxalgo.com/library/concept/buyback-blackout-windows/
- Macro Event Days: https://www.luxalgo.com/library/concept/macro-event-days/
- Pre-holiday Drift: https://www.luxalgo.com/library/concept/pre-holiday-drift/
- Santa Claus Rally: https://www.luxalgo.com/library/concept/santa-claus-rally/
- Tax-loss Selling Season: https://www.luxalgo.com/library/concept/tax-loss-selling-season/

---

Source: https://www.luxalgo.com/library/concept/sell-in-may/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/