# Up/down Volume

Also known as: Cumulative Volume Index.
A Breadth, Sentiment & External Data concept (Breadth) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Up/down Volume?

Up/down volume is a breadth measure that splits a session's total exchange volume by direction: up volume is the combined volume of advancing issues, down volume the combined volume of decliners, summed across a universe such as the NYSE or Nasdaq. The difference between the two (the VOLD spread on many platforms) shows where the volume actually went, which issue counts alone cannot: two thousand advancers on thin volume is a weaker statement than fifteen hundred advancers carrying the day's heaviest turnover. A running total of the daily net figure is the Cumulative Volume Index, the volume-weighted cousin of the advance/decline line covered under [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/).

Extreme one-sided days matter most. Sessions where up volume overwhelms down volume by roughly nine to one, a threshold Martin Zweig studied, feed several breadth-thrust rules, while equally lopsided down-volume days mark liquidation pressure.

The measure has a well-documented research trail. Zweig published his nine-to-one findings in Winning on Wall Street in 1986. Paul Desmond of Lowry Research pushed the logic further in work that won the 2002 Charles Dow Award, defining 90% downside days as panic liquidation and finding that durable bottoms were historically confirmed by a 90% upside day soon after. Richard Arms had already folded the same inputs into his 1967 Arms Index, dividing the advancer-decliner ratio by the up-down volume ratio.

Reading the series well means knowing what feeds it. Up and down volume are exchange-level aggregates, published per venue for the NYSE and Nasdaq and streamed intraday as running totals, commonly under UVOL and DVOL tickers with the net spread quoted as VOLD. Composition matters: the NYSE tape includes closed-end funds, preferreds, and other non-common issues, so some analysts track common-stock-only versions. Because every share of volume counts equally, the series measures participation rather than market capitalization, so it can disagree with a cap-weighted index.

## How to Read Up/down Volume on a Chart

There is no pattern on the price chart; identification means loading the right series and classifying the session.

1. Chart the exchange's up-volume and down-volume series or their difference, typically via UVOL, DVOL, and VOLD symbols; lacking a spread symbol, a [ratio chart](https://www.luxalgo.com/library/concept/ratio-charts/) of the two works.
2. Classify trend days early: a spread that opens skewed and widens all session, one side running several times the other, supports trend-day tactics, especially when the [TICK Index](https://www.luxalgo.com/library/concept/tick-index/) agrees.
3. Classify balance: a spread oscillating around zero or flipping sign repeatedly marks two-way rotation, with little directional edge from breadth.
4. For thrust or washout study, compute the closing up share, up volume divided by up plus down volume; 90% or more marks a genuinely one-sided session.

## How it's calculated

Exchange-level breadth that splits a session's total volume into the part traded in advancing issues versus the part traded in declining issues.

```
UV_t = Σ V_{j,t} over all issues j that closed higher on day t
DV_t = Σ V_{j,t} over all issues j that closed lower on day t
NV_t = UV_t - DV_t
CVI_t = CVI_{t-1} + NV_t
Ratio form: UDVR_t = UV_t / DV_t
Upside (downside) day: UV_t / (UV_t + DV_t) >= 0.9 (or <= 0.1)

  j: an individual issue in the universe, e.g. all NYSE-listed stocks
  V_{j,t}: day-t volume of issue j
  t: trading day
  UV_t: up volume, total volume of advancing issues (UVOL on many feeds)
  DV_t: down volume, total volume of declining issues (DVOL)
  NV_t: net up/down volume for day t (quoted as the VOLD spread)
  CVI_t: Cumulative Volume Index, the running total of NV (starting value arbitrary, commonly 0)
  UDVR_t: up/down volume ratio for day t
```

Volume in unchanged issues is excluded, and universe composition matters: the NYSE tape includes funds and preferreds, so some analysts track common-stock-only versions.

Because the CVI's base is arbitrary, read its slope and divergences against the index rather than its absolute level.

The 90 percent thresholds follow Martin Zweig's 9-to-1 up-volume day studies and Lowry Research's 90 percent downside-day work.

## How traders use it

- As an intraday conviction gauge: day traders watch the running up/down volume spread alongside the TICK; a spread that grinds steadily in one direction supports trend-day tactics, while a spread oscillating around zero argues for range tactics.
- As confirmation for index moves: a new high backed by strong net up volume is better supported than one where up volume barely exceeds down volume, and a persistent divergence between price and cumulative volume breadth is a classic warning, though it can run for a long time before it matters.
- As a thrust and washout detector: runs of nine-to-one up-volume days after a decline are read as initiation evidence, and nine-to-one down days as capitulation candidates, with the caveat that a single extreme day reverses nothing by itself.
- As an input to composite gauges: the Arms Index pairs it with issue counts for a short-horizon extremes read, and smoothed net-volume tools such as the library's Swenlin Trading Oscillator turn the daily spread into a swing-timing series.
- As a participation check: comparing volume breadth with the [% of stocks above key moving averages](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/) separates broad advances from narrow megacap-driven ones, while a [VIX](https://www.luxalgo.com/library/concept/vix/) backdrop helps grade lopsided down days as panic or drift.

## Up/down Volume vs Other Breadth Gauges

- **Advance/decline Internals** (https://www.luxalgo.com/library/concept/advance-decline-internals/): Advance-decline counts give every stock one vote regardless of size or turnover. Up/down volume weights the same vote by trading activity, so comparing the two shows whether the money agrees with the issue counts; divergences between them are a classic study.
- **TICK Index** (https://www.luxalgo.com/library/concept/tick-index/): The TICK is an instantaneous snapshot, the number of NYSE stocks last trading on an uptick minus a downtick, resetting moment to moment. Up/down volume accumulates across the session, so day traders use TICK for timing and the volume spread for the day's character.
- **% Stocks Above 20/50/200-day MA** (https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/): Percent-above-MA gauges measure where stocks sit relative to their trends, a positioning reading that evolves over weeks. Up/down volume measures a single session's directional flow. One describes the regime, the other the day's conviction; they complement rather than substitute.

## FAQ

### What is a 9-to-1 up volume day?

A session where advancing issues attract at least nine times the volume of declining issues on an exchange. Martin Zweig documented that pairs of such days within a short window historically preceded strong markets, which is why the ratio survives in breadth-thrust rules today. Sample sizes are small, so it is treated as favorable evidence, not a guarantee.

### Is up/down volume the same as the up/down volume ratio?

No. Up/down volume is a market-level breadth series computed across every issue on an exchange each session. The up/down volume ratio is a per-stock gauge, typically volume on up days divided by volume on down days over about fifty sessions, used to judge accumulation in an individual name.

### What is the Cumulative Volume Index?

A running total of each session's net up-down volume, the volume-weighted sibling of the advance-decline line. Its absolute level depends on the starting date, so analysts read slope and divergences rather than the number itself.

### What counts as a 90% downside day?

Lowry Research requires two conditions: downside volume at least 90% of combined up and down volume, and points lost at least 90% of combined points gained and lost. Such days mark panic liquidation, not a bottom by themselves; durable turns historically waited for a 90% upside day, or two back-to-back 80% days, to confirm.

### Why does up/down volume sometimes disagree with the index?

Because the index is capitalization-weighted and the breadth series is not. A few megacaps can lift the index while turnover drains from most issues, or the reverse. The disagreement is the information: it shows how broadly the day's move was actually funded.

### Can up/down volume be used in crypto or forex?

Not directly. The measure needs a defined universe of listed issues with reported volume; forex is decentralized with no true volume, and crypto offers only per-exchange approximations. Traders there get comparable context from [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/) or market-specific breadth substitutes.

## Implementations in the Library

- Up/down Volume (LuxAlgo): https://www.luxalgo.com/library/indicator/up-down-volume/

## Related concepts

- Advance/decline Internals: https://www.luxalgo.com/library/concept/advance-decline-internals/
- TICK Index: https://www.luxalgo.com/library/concept/tick-index/
- % Stocks Above 20/50/200-day MA: https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/
- New Highs − New Lows: https://www.luxalgo.com/library/concept/new-highs-new-lows/
- Participation Divergence at Index Highs: https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/
- TRIN: https://www.luxalgo.com/library/concept/trin/
- McClellan Oscillator: https://www.luxalgo.com/library/concept/mcclellan-oscillator/
- Breadth Thrusts: https://www.luxalgo.com/library/concept/breadth-thrusts/
- Equal-weight vs Cap-weight Ratio: https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/
- Sector Breadth: https://www.luxalgo.com/library/concept/sector-breadth/

---

Source: https://www.luxalgo.com/library/concept/up-down-volume/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/