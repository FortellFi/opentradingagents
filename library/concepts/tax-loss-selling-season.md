# Tax-loss Selling Season

A Time, Sessions & Seasonality reference entry (Calendar effects) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is tax-loss selling season?

Tax-loss selling season is the late-year stretch when investors sell losing positions to realize capital losses that offset taxable gains. For US individuals the deadline is the final trading day of December. Many US mutual funds run fiscal years ending October 31, so fund-driven loss selling clusters earlier, in September and October, ahead of the retail wave in November and December.

The mechanical consequence is supply concentrated in the year's losers regardless of fundamentals: names already down attract extra selling precisely because they are down. When the deadline passes, that pressure lifts and the same names often stabilize or bounce. This is one of the oldest proposed explanations for the January effect, the historical early-January outperformance of small caps and prior losers.

The US wash-sale rule shapes the timing: a realized loss is disallowed if a substantially identical position is repurchased within 30 days, so December sellers who still want exposure must wait into late January to rebuy. Decades of academic work document loser-stock pressure and January reversals, with the caveats that the effect concentrates in small, illiquid names and appears to have weakened as it became well known.

## How to spot likely tax-loss candidates

The flow itself is invisible, but its footprint follows a checkable pattern.

1. Screen for the year's worst performers entering the fourth quarter; pressure concentrates where large paper losses sit.
2. Weight small, illiquid, heavily retail-owned names most; fund-driven selling hits earlier, into the October fiscal year-end.
3. Watch for relative weakness that persists into late December without fresh news to explain it.
4. Then watch the turn: stabilization or reversal in early-to-mid January as deadline pressure ends and December wash-sale windows roll off.

## Why there's no indicator for this

The driver is invisible to charts: investors' cost bases, realized gains elsewhere in their portfolios, tax jurisdictions, fund fiscal calendars, and wash-sale constraints. No formula on price and volume can measure tax-motivated flow. What price data can supply is the candidate list, since a screen of year-to-date losers is a fair proxy for where the pressure should concentrate.

Know that proxy's limit: it flags which names are eligible, not whether tax selling is actually occurring or how much remains. Separating tax-driven supply from ordinary distribution takes flow-level evidence such as fund flows or broker data, none of it on-chart. Measuring the seasonal pattern itself is a job for [seasonality tooling](https://www.luxalgo.com/library/concept/seasonality-tooling/) run across many year-ends, not for a live overlay.

## How traders use it

- Rebound screening: traders list deep year-to-date losers in November and December and watch for stabilization once deadline pressure passes, a tendency historically strongest in small caps.
- Avoiding the offer: buyers who want a beaten-down name may wait out peak selling weeks rather than fight persistent supply into the deadline.
- Two calendars: the October 31 fund fiscal year-end and the December 31 individual deadline give two waves to track, layered over the usual [month-of-year seasonality](https://www.luxalgo.com/library/concept/month-of-year-seasonality/) backdrop and year-end [macro event days](https://www.luxalgo.com/library/concept/macro-event-days/).
- Portfolio practice: investors harvest losses while holding exposure through correlated substitutes for the 30-day window; rebuying once wash-sale windows expire is one proposed contributor to the January turn.

## FAQ

### When does tax-loss selling peak?

For US individuals, November through the final December sessions, often heaviest late in December. Mutual-fund selling tied to October 31 fiscal year-ends lands earlier, in September and October.

### What is the wash-sale rule?

A US rule disallowing the tax loss if the same or a substantially identical security is bought within 30 days before or after the sale. It is why December sellers cannot instantly rebuy and why rebuying can appear in late January.

### Does tax-loss selling explain the January effect?

It is a leading explanation, supported by evidence that prior-year losers rebound hardest, but not the whole story. The January effect itself has weakened markedly in recent decades.

### Which stocks are most affected?

Those with large year-to-date losses, small market caps, thin liquidity, and heavy taxable retail ownership. Large liquid names absorb the same flow with far less price impact.

## Related concepts

- Day-of-week Effects: https://www.luxalgo.com/library/concept/day-of-week-effects/
- Month-of-year Seasonality: https://www.luxalgo.com/library/concept/month-of-year-seasonality/
- Turn-of-month Effects: https://www.luxalgo.com/library/concept/turn-of-month-effects/
- January Effect: https://www.luxalgo.com/library/concept/january-effect/
- Buyback Blackout Windows: https://www.luxalgo.com/library/concept/buyback-blackout-windows/
- Macro Event Days: https://www.luxalgo.com/library/concept/macro-event-days/
- Pre-holiday Drift: https://www.luxalgo.com/library/concept/pre-holiday-drift/
- Santa Claus Rally: https://www.luxalgo.com/library/concept/santa-claus-rally/
- sell-in-May: https://www.luxalgo.com/library/concept/sell-in-may/

---

Source: https://www.luxalgo.com/library/concept/tax-loss-selling-season/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/