# Custom Indices/baskets

A Meta & Composition concept (Chart transforms) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Custom Indices/baskets?

A custom index or basket is a synthetic series built from several instruments and then charted like a single symbol. Examples span an equal- or cap-weighted average of a sector, one currency measured against a weighted set of counterparts (the logic behind a currency strength meter), a volume-weighted composite of the same asset across venues, or a macro aggregate such as global money supply converted to one currency and summed. Construction is arithmetic on aligned series: pick constituents, pick weights, normalize units, aggregate.

The point is isolation. Averaging venues suppresses exchange-specific quirks; weighting a theme measures the theme rather than one ticker's idiosyncrasies. Where a basket aggregates many series into one, the sibling transform expresses one series against another as a ratio or spread; both are forms of [cross-instrument composition](https://www.luxalgo.com/library/concept/cross-instrument-composition/), arithmetic that manufactures a new chartable series from existing ones.

The construction is as old as market averages. Charles Dow's first stock average of 1884, drawn mostly from railroads, and his industrial average of 1896 were hand-built baskets, simple price averages meant to read the market rather than any single stock, and index providers later moved to capitalization weighting for broad benchmarks. What changed recently is access: charting platforms now accept arithmetic directly in the symbol box, so a trader can sum, scale, and divide tickers into a bespoke series without leaving the chart, from multi-exchange composites of bitcoin to a global money-supply aggregate expressed in dollars.

The hazards are mechanical. Constituents trade different sessions, so parts of the basket go stale while others print; weights drift unless rebalanced; currency conversion embeds a second market inside the series; and a long-lived composite usually needs a logarithmic [chart scale](https://www.luxalgo.com/library/concept/chart-scales/) before its early history is readable. Every indicator computed on the synthetic series inherits every construction choice behind it, so signal hygiene, knowing what the numbers actually are before trusting what they say, matters more here than on an exchange-listed symbol.

## How to build a custom index or basket

There is nothing to spot on a chart: the series exists because you construct it. These steps are the construction checklist.

1. Define the question first: a theme read, a cleaner reference price, or a macro backdrop each imply different constituents, weights, and update frequency.
2. Choose constituents that all express that one question, and convert them to a common currency or unit so the arithmetic compares like with like.
3. Pick a weighting rule: equal weights for a democratic theme read, capitalization or liquidity weights to mirror economic size, or fixed weights you can justify; decide whether and when they rebalance.
4. Combine the series with symbol arithmetic or a script, aligning calendars and deciding how bars where a constituent did not trade are handled.
5. Sanity-check the result against a known benchmark: a sector basket that diverges wildly from the sector's listed index usually reveals a construction bug rather than a discovery.

## How traders use it

- As a theme or breadth read: charting a hand-built sector or factor basket shows whether a move in one name is idiosyncratic or shared, a lightweight, chart-level complement to broader intermarket work.
- As a cleaner reference price: multi-venue composites give one reference series for fragmented assets, useful for anchoring levels and alerts when no single exchange's print is authoritative.
- As a slow regime input: macro aggregates such as combined money supply series are used as background risk-on or risk-off context sitting at the top of a [top-down analysis](https://www.luxalgo.com/library/concept/top-down-analysis/) rather than as entry signals in their own right.
- As a relative benchmark: charting one name against its hand-built peer basket separates stock-specific action from group action, sharpening leader-versus-laggard reads before committing to the single name.
- As an input to composite tooling: a basket series can feed [composite oscillators](https://www.luxalgo.com/library/concept/composite-oscillators/) or a [confluence scoring system](https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/), letting one summary series stand in for a dozen separate inputs.

## Custom Indices/baskets vs. related concepts

- **Cross-instrument Composition** (https://www.luxalgo.com/library/concept/cross-instrument-composition/): Cross-instrument composition is the umbrella technique, any calculation that spans multiple symbols; a custom index is its most common product, a single aggregated series meant to be charted like a ticker.
- **Composite Oscillators** (https://www.luxalgo.com/library/concept/composite-oscillators/): A composite oscillator merges several indicators into one reading about a market, while a basket merges several instruments into the market itself; one summarizes evidence, the other manufactures the series to be analyzed.
- **Confluence & Scoring Systems** (https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/): Confluence and scoring systems combine signals at decision time; a basket does its combining upstream in the data, before any signal logic runs, so the two are complementary rather than competing.

## FAQ

### How do you build a custom index from multiple symbols?

Align the series on a common calendar, convert everything to one currency or unit, then either rebase each constituent to a common starting value (say 100) and average with your chosen weights, or compound a weighted average of returns. Decide upfront how to handle sessions where some constituents did not trade, and whether weights rebalance on a schedule or drift with price. Document those choices; they shape everything downstream.

### Can you trade a custom basket directly?

Usually not as one order. A synthetic index is a display and analysis object; execution happens leg by leg in the constituents, with separate spreads, fees, and slippage on each, unless a listed product (an ETF or index future) happens to track something close. Signals that look clean on the basket can therefore be expensive or impractical to implement, which is worth checking before treating basket levels as tradeable.

### What weighting method should a custom index use?

The one that matches the question. Equal weighting gives every constituent the same vote but lets small, volatile names dominate the wiggles; capitalization or liquidity weighting mirrors how benchmarks are built but concentrates the series in its giants; fixed weights need a documented rationale. The wrong answer is the unexamined default.

### Why does my custom index differ from the official index?

Official indices apply maintained methodologies: divisors that absorb constituent changes, float adjustments, scheduled rebalances, and sometimes dividend reinvestment. A hand-built average tracks none of that, so level differences are expected. Directional agreement over your trading horizon is the realistic bar, and a large divergence is worth investigating as a construction bug.

### How do trading sessions and holidays affect a basket?

A basket mixing venues moves on partial information whenever some constituents are closed: the open legs reprice while the closed ones sit stale, then everything jumps at the next open. Sampling daily closes, or restricting the basket to shared hours, reduces the artifact; intraday baskets of mixed-session constituents are the least trustworthy output.

### Can you apply indicators and alerts to a custom index?

Platforms generally allow both, and that is much of the appeal. The caveats: indicator readings inherit the basket's construction choices, parameters tuned on real symbols may not transfer, and alerts fire on synthetic prices nobody can actually trade at, so execution still happens leg by leg at each instrument's real quote.

## Implementations in the Library

- Custom Indices/baskets (LuxAlgo): https://www.luxalgo.com/library/indicator/custom-indices-baskets/

## Related concepts

- Renko: https://www.luxalgo.com/library/concept/renko/
- Kagi: https://www.luxalgo.com/library/concept/kagi/
- Point & Figure: https://www.luxalgo.com/library/concept/point-and-figure/
- Line Break: https://www.luxalgo.com/library/concept/line-break/
- Alternative Bar Types: https://www.luxalgo.com/library/concept/alternative-bar-types/
- Chart Scales: https://www.luxalgo.com/library/concept/chart-scales/
- Volume-adjusted Time: https://www.luxalgo.com/library/concept/volume-adjusted-time/
- EquiVolume: https://www.luxalgo.com/library/concept/equivolume/
- Heikin Ashi: https://www.luxalgo.com/library/concept/heikin-ashi/
- Ratio/spread Charts: https://www.luxalgo.com/library/concept/ratio-spread-charts/

---

Source: https://www.luxalgo.com/library/concept/custom-indices-baskets/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/