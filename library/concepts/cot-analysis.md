# COT Analysis

Also known as: commercials/large/small specs, COT index, positioning extremes.
A Breadth, Sentiment & External Data reference entry (Positioning & flows) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is COT Analysis?

COT analysis reads the Commitments of Traders reports the U.S. Commodity Futures Trading Commission publishes each week: a snapshot of open futures positions (with a combined futures-and-options version) as of Tuesday's close, released Friday afternoon. The legacy format splits positioning into commercials (entities hedging an underlying business), non-commercial large speculators, and small non-reportable traders; the newer disaggregated and financial-futures formats break these into finer groups such as producers, swap dealers, managed money, and leveraged funds.

The report has a long federal lineage. Its ancestor was the grain-market position data the U.S. Department of Agriculture began publishing in the 1920s; the modern Commitments of Traders series began in 1962 under the CFTC's USDA-era predecessor, passed to the CFTC when Congress created the commission in 1974, and moved from monthly to biweekly and then, in 2000, to weekly publication. The disaggregated format arrived in 2009 and the Traders in Financial Futures report in 2010. Authors such as Larry Williams and Steve Briese did much to popularize trading applications, including the COT Index normalization most charting implementations use.

The working assumptions: commercials hedge, so they tend to sell into rallies and buy into declines, while large speculators tend to be trend-followers whose positioning peaks near turns. Analysts therefore look for positioning extremes relative to each market's own history rather than raw contract counts. The limits are the three-day publication lag, weekly frequency, and the fact that extremes can persist for months while a trend keeps running, so COT works as context for swing and position trades, not as a timing tool.

COT sits inside a wider family of positioning and sentiment reads. Options-derived gauges such as the [VIX](https://www.luxalgo.com/library/concept/vix/) and [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) skew price fear directly; dealer [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) infers hedging pressure from the options surface; crypto markets lean on open interest, funding rates, and [exchange and stablecoin flows](https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/) instead. What COT uniquely offers is regulator-collected data on who actually holds futures positions, rather than an inference from prices.

## How to read COT data on a chart

COT indicators plot net positioning by trader group beneath price on a weekly chart. The workflow:

1. Plot net positions (longs minus shorts) for commercials, large speculators, and small traders for the specific market; each futures market has its own report, and raw contract counts are not comparable across markets.
2. Normalize with a COT Index: rescale each group's net position to a 0-100 range over a lookback of six months to three years, so extremes are defined relative to that market's own history.
3. Mark the stretched configurations: commercials near one end of their range with large speculators at the other is the classic setup worth noting; readings in the middle carry little information.
4. Compare current positioning against price behavior at prior extremes on the same chart before treating the reading as meaningful, since some markets respect their extremes far better than others.
5. Respect the lag: positions are measured Tuesday and published Friday, so pair extremes with price structure on the traded timeframe for timing rather than acting on the release itself.

## How it's calculated

Summarizes weekly CFTC Commitments of Traders positioning by trader group as net exposure, then normalizes it to flag extremes.

```
Net_g,t = Longs_g,t - Shorts_g,t
NetOI_g,t = 100 × Net_g,t / OI_t
COTIndex_g,t = 100 × (Net_g,t - min over the last N weeks of Net_g) / (max over the last N weeks of Net_g - min over the last N weeks of Net_g)
ΔNet_g,t = Net_g,t - Net_g,{t-1}

  g: trader group in the report (commercials, large speculators i.e. non-commercials, small traders i.e. non-reportables)
  t: report week
  Longs_g,t, Shorts_g,t: futures contracts held long and short by group g in week t
  Net_g,t: net position of group g
  OI_t: total open interest in week t
  NetOI_g,t: net position as a percent of open interest
  N: normalization lookback in weeks (commonly 26, 52, or 156)
  COTIndex_g,t: net positioning rescaled to 0..100 within its N week range
  ΔNet_g,t: week over week change in net position
```

Data is the weekly CFTC report: positions as of Tuesday, published Friday.

The COT Index is Larry Williams' normalization, with readings above 80 and below 20 as the conventional extremes; Briese's movement index takes the 6 week change in the index.

Group nets roughly offset across the market, so commercial and large speculator indexes tend to mirror each other.

## How traders use it

- Positioning extremes as contrarian context: when speculators hold a historically stretched net position and commercials the opposite, trend-continuation trades get less benefit of the doubt. Extremes are usually measured with a COT Index that rescales net positioning over a lookback window.
- Confirmation of participation: rising speculator net positioning alongside rising [open interest](https://www.luxalgo.com/library/concept/open-interest/) during a breakout suggests fresh money behind the move rather than short-covering.
- Divergence watching: price making new highs while large speculators quietly reduce longs is read as fading conviction, similar in spirit to positioning reads in crypto derivatives.
- Adjusting by market character: the commercial signal reads cleanest in physical commodities, where hedgers dominate; in financial futures the TFF categories matter more, since swap dealers and leveraged funds behave differently from classic producers.
- Cross-market confirmation: forex traders map futures positioning onto spot pairs, checking whether a [currency strength](https://www.luxalgo.com/library/concept/currency-strength-meter/) reading or an [intermarket](https://www.luxalgo.com/library/concept/intermarket-analysis/) relationship agrees with how speculators are positioned in the corresponding futures.

## COT Analysis vs related concepts

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest counts contracts outstanding without saying who holds them; COT breaks that same open interest down by trader category. The two are read together: rising open interest says participation is growing, and COT says which groups are doing the accumulating.
- **VIX** (https://www.luxalgo.com/library/concept/vix/): The VIX infers sentiment from index option prices in real time. COT is slower and more literal: actual reported positions, weekly, with a lag. One measures what hedgers are paying, the other what speculators are holding.
- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): Gamma exposure estimates dealers' hedging obligations from the options surface to anticipate mechanical flows over days. COT describes accumulated futures positioning over weeks. Both are positioning analysis; they differ in horizon, instrument, and how much inference sits between the data and the conclusion.

## FAQ

### What is the COT Index?

A normalization that turns raw net positioning into a 0 to 100 scale: current net position minus the lookback minimum, divided by the lookback range, times 100. Common lookbacks run from 26 weeks to three years. Readings near either extreme flag historically stretched positioning for that trader group, but stretched can stay stretched, so it is context rather than a trigger.

### How timely is COT data?

Positions are measured as of Tuesday's close and published Friday afternoon Eastern time, so the freshest reading is already three days old, and it updates only weekly. That cadence suits multi-week positioning analysis. It says nothing about intraday flows, and fast markets can reposition substantially between the snapshot and the release.

### Who are the commercials in the COT report?

Entities the CFTC classifies as hedging a business exposure in the underlying: producers, processors, and merchants, plus dealers laying off risk in financial futures. They are conventionally treated as informed money in physical commodities because their positions are tied to the commodity itself, though their hedging mandate means they are often early and can stay offside for long stretches.

### Does COT analysis work for crypto or stocks?

Directly, only where a CFTC-regulated futures market exists: CME Bitcoin and Ether futures have COT reports, and equity index futures appear in the TFF report. The bulk of crypto derivatives trades on offshore venues outside the report, so analysts substitute exchange-published open interest, funding rates, and flow metrics. Individual stocks have no COT equivalent.

### What is the difference between the legacy and disaggregated COT reports?

The legacy report has three buckets: commercial, non-commercial, and small non-reportable traders. The 2009 disaggregated format splits commodity markets into producer/merchant, swap dealer, managed money, and other reportables, while the TFF report does the analogous split for financial futures. The finer categories matter because swap dealers behave differently from classic hedgers, and managed money is the closest thing to a pure trend-following read.

## Related concepts

- Dark Pool Prints: https://www.luxalgo.com/library/concept/dark-pool-prints/

---

Source: https://www.luxalgo.com/library/concept/cot-analysis/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/