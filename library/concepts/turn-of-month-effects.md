# Turn-of-month Effects

Also known as: first-day inflows, end-of-month window dressing.
A Time, Sessions & Seasonality concept (Calendar effects) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Turn-of-Month Effects?

Turn-of-month effects refer to the historical tendency of equity returns to concentrate in a narrow window around the month boundary, classically defined as the last trading day of the month through the first three or four sessions of the new month. Long US samples studied since the 1980s found that this handful of days accounted for a large share, in some samples essentially all, of the market's average monthly gain, with the remaining days contributing roughly nothing on net.

The most common explanation is recurring cash flow, sometimes summarized as first-day inflows: salaries, pension contributions, and automatic investment plans hit brokerage and fund accounts around month end and get put to work in the first days of the new month. A second strand of explanation is end-of-month window dressing, where institutions adjust holdings into month-end marks, plus mechanical rebalancing by funds that trade against or with the month boundary. As with most calendar anomalies, the mechanisms are plausible but not conclusively proven.

Traders care because, unlike many seasonal curiosities, the turn-of-month pattern has been documented across multiple decades and several countries, and it recurs twelve times a year, so evidence accumulates faster than for annual effects. It remains a statistical tendency, not a reliable per-month outcome: individual month turns are frequently negative, and the effect's size varies by era and market.

## How traders use it

- As a timing overlay for planned entries: a trader intending to add equity exposure anyway may prefer executing just before the month turn rather than mid-month, harvesting the historical tilt at no extra cost.
- As a standalone seasonal system in research: holding the index only during the turn-of-month window has historically captured much of the market's return with a fraction of the exposure, though costs, taxes, and the risk of the pattern fading temper the live appeal.
- As a filter on short setups: some traders demand extra confirmation for shorts initiated during the turn window, on the logic that recurring inflows lean against them.
- In combination with other calendar studies: the window is stacked with [pre-holiday drift](https://www.luxalgo.com/library/concept/pre-holiday-drift/) and [month-of-year seasonality](https://www.luxalgo.com/library/concept/month-of-year-seasonality/) into composite calendars, ideally validated with [seasonality tooling](https://www.luxalgo.com/library/concept/seasonality-tooling/) on the trader's own market and sample.
- With honest limitations: the effect is an average over many months, its published strength invites arbitrage, and any single month's turn is dominated by news flow rather than by payroll mechanics.

## Turn-of-Month vs Related Calendar Patterns

- **January effect** (https://www.luxalgo.com/library/concept/january-effect/): The January effect is specific to the year turn and historically concentrated in small-caps via tax mechanics; turn-of-month effects recur at every month boundary and are attributed to routine cash flows.
- **Month-of-year seasonality** (https://www.luxalgo.com/library/concept/month-of-year-seasonality/): Month-of-year seasonality compares whole calendar months against each other; turn-of-month effects compare positions within the month, so the two slice the calendar on different axes.
- **Pre-holiday drift** (https://www.luxalgo.com/library/concept/pre-holiday-drift/): Pre-holiday drift keys off the holiday schedule and behavioral explanations, while turn-of-month effects key off the month boundary and flow explanations; the windows occasionally overlap, which composite studies must handle.

## FAQ

### Which days exactly count as the turn of the month?

Definitions vary. The most common academic window is the last trading day through the first three of the new month; others use the last four through the first three. The measured effect is somewhat sensitive to this choice, which is itself a warning about data mining.

### Is the turn-of-month effect still present?

Studies through recent decades generally still find a positive tilt in the window across many markets, though weaker in some samples than in the classic ones. Prudent practice is to re-verify on the last one or two decades of the specific instrument traded.

### What causes it?

Leading candidates are month-end payroll and pension inflows being invested in the first days of the month, window dressing, and rebalancing flows. Evidence supports a flow-based story more than a risk-based one, but no explanation is settled.

### Can I trade it on its own?

A turn-only strategy has looked respectable in backtests, but it makes twelve round trips a year, concentrates event risk into a few days, and depends on an average edge persisting after publication. Most practitioners use it as an execution-timing tilt instead.

## Implementations in the Library

- Turn-of-month Effects (LuxAlgo): https://www.luxalgo.com/library/indicator/turn-of-month-effects/

## Related concepts

- Day-of-week Effects: https://www.luxalgo.com/library/concept/day-of-week-effects/
- Month-of-year Seasonality: https://www.luxalgo.com/library/concept/month-of-year-seasonality/
- January Effect: https://www.luxalgo.com/library/concept/january-effect/
- Buyback Blackout Windows: https://www.luxalgo.com/library/concept/buyback-blackout-windows/
- Macro Event Days: https://www.luxalgo.com/library/concept/macro-event-days/
- Pre-holiday Drift: https://www.luxalgo.com/library/concept/pre-holiday-drift/
- Santa Claus Rally: https://www.luxalgo.com/library/concept/santa-claus-rally/
- sell-in-May: https://www.luxalgo.com/library/concept/sell-in-may/
- Tax-loss Selling Season: https://www.luxalgo.com/library/concept/tax-loss-selling-season/

---

Source: https://www.luxalgo.com/library/concept/turn-of-month-effects/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/