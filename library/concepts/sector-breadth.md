# Sector Breadth

A Breadth, Sentiment & External Data reference entry (Breadth) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is Sector Breadth?

Sector breadth measures participation at the sector level rather than the single-stock or whole-index level. It comes in two complementary forms: breadth within a sector (the share of its constituents above their own moving averages, sector-level [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/), net new highs among members) and breadth across sectors (how many of a market's sectors, such as the eleven GICS groups, are themselves in uptrends). Both answer the same question at different resolution: where is the strength actually coming from?

The point is attribution. A cap-weighted index can advance on the back of one or two heavyweight sectors while the rest of the market drifts sideways, and stock-level breadth alone will not tell you which groups are carrying it. Sector-level readings separate broad advances, where most groups confirm, from narrow ones, and they can surface rotation early, since leadership often shifts at the group level before it dominates index returns.

Breadth analysis is one of the older branches of technical work: advance/decline records were being tabulated for the NYSE in the first half of the twentieth century, and the A/D line became a staple of mid-century market letters. The sector-level version became routine once groupings were standardized; the Global Industry Classification Standard, introduced by MSCI and S&P in 1999, supplies the sector map most US equity dashboards use, currently eleven groups.

Most readings are counts or ratios over a sector's membership: the [share of members above the 20-, 50-, or 200-day moving average](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/), sector advance/decline lines, new 52-week high and low counts, and equal-weight versus cap-weight [ratio charts](https://www.luxalgo.com/library/concept/ratio-charts/) as a concentration cross-check. Across sectors, the summary is a simple tally: how many of the eleven trade above their own 200-day average, how many made a new high alongside the index. No single number is standard, which is why dashboards show several side by side.

Concentration is why this lens earns its place. When a few mega-caps dominate index weight, the benchmark can mask deterioration underneath it, and sector breadth restores the missing resolution by asking every group the same participation question. The logic also travels beyond equities: [currency strength](https://www.luxalgo.com/library/concept/currency-strength-meter/) tables apply the same idea to FX, and breadth across crypto majors is a common analog.

## How to identify sector breadth on a chart

Sector breadth is assembled from a dashboard or indicator rather than spotted in a price pattern, but the reading follows a repeatable sequence.

1. Fix the universe: the eleven GICS sectors for US equities, or whatever sector indices your market publishes.
2. Pull a participation metric for each sector, most commonly the share of members above their 50- and 200-day moving averages.
3. Arrange the sectors in a table or heat map next to the index's own reading, so it is visible which groups are pulling the average up or down.
4. At fresh index highs, count how many sectors confirm with strength of their own; broad confirmation and narrow confirmation are different markets.
5. Track the readings over weeks rather than days: improving participation in a lagging group is early rotation evidence, and deterioration inside a leader is an early warning.

## How traders use it

- As a health check on index moves: an advance with most sectors trading above their own long-term averages rests on broader sponsorship than one led by a single group. Narrowing sector participation at index highs is the group-level cousin of participation divergence.
- For rotation mapping: comparing breadth across sectors highlights groups where participation is improving, sometimes before their cap-weighted sector index turns, feeding sector rotation decisions about overweights and underweights.
- As divergence context: index highs carried by one or two sectors while the rest deteriorate have preceded some corrections, though narrow leadership can persist far longer than expected, so it is a risk flag rather than a signal.
- As confirmation for [relative strength](https://www.luxalgo.com/library/concept/relative-strength-comparative/) picks: a sector outperforming on price while most of its members lag is being carried by a few names, whereas broad member participation makes the outperformance easier to trust.
- Alongside intraday internals: pairing the daily sector view with tools such as the [TICK index](https://www.luxalgo.com/library/concept/tick-index/) shows whether a session's buying or selling is broad enough to move the group-level readings.

## Sector breadth vs related concepts

- **Advance/decline Internals** (https://www.luxalgo.com/library/concept/advance-decline-internals/): Market-wide internals count how many stocks participate; sector breadth resolves the same count by group, turning a participation number into an attribution map.
- **% Stocks Above 20/50/200-day MA** (https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/): This is the workhorse input: computed on the whole market it is index breadth, computed per sector membership it becomes the core sector-breadth reading.
- **Relative Strength Comparative** (https://www.luxalgo.com/library/concept/relative-strength-comparative/): Relative strength measures a sector aggregate's price leadership; sector breadth measures participation inside it. They can disagree, and the disagreement is the information.

## FAQ

### How is sector breadth measured?

There is no single formula. Common readings include the percentage of each sector's stocks above their 20-, 50-, or 200-day moving averages, sector-level advance/decline lines, counts of members at new 52-week highs, and simple tallies of how many sectors trade above their own long-term average. Most dashboards combine several, since each captures participation over a different horizon.

### Why use sector breadth when index-level breadth already exists?

Index-level breadth counts how many stocks are participating; sector breadth tells you which groups they belong to. That distinction matters because concentrated sector leadership can hide behind acceptable stock-level counts, and because rotation between groups often shows up in sector breadth before it changes index-level readings. It turns a participation number into an allocation map.

### What are the eleven GICS sectors?

Energy, materials, industrials, consumer discretionary, consumer staples, health care, financials, information technology, communication services, utilities, and real estate. The list has evolved: real estate was split out of financials in 2016, and communication services was restructured from telecom in 2018, which is worth remembering when reading long historical breadth series.

### What does weak sector breadth at index highs mean?

It means the new high is being carried by few groups while the rest fail to confirm, which historically has accompanied some late-stage advances. It is a risk flag rather than a timing tool: narrow leadership has persisted for long stretches, so most practitioners respond by tightening risk or trimming laggards rather than selling the index outright.

### How is sector breadth different from sector rotation?

Sector breadth measures participation as it stands: how many members or groups are strong right now. A rotation framework interprets shifts in leadership through a business-cycle template. Breadth is one of the cleaner inputs to rotation work, since improving participation inside a group often precedes its cap-weighted index taking leadership.

## Related concepts

- Advance/decline Internals: https://www.luxalgo.com/library/concept/advance-decline-internals/
- Up/down Volume: https://www.luxalgo.com/library/concept/up-down-volume/
- TICK Index: https://www.luxalgo.com/library/concept/tick-index/
- % Stocks Above 20/50/200-day MA: https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/
- New Highs − New Lows: https://www.luxalgo.com/library/concept/new-highs-new-lows/
- Participation Divergence at Index Highs: https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/
- TRIN: https://www.luxalgo.com/library/concept/trin/
- McClellan Oscillator: https://www.luxalgo.com/library/concept/mcclellan-oscillator/
- Breadth Thrusts: https://www.luxalgo.com/library/concept/breadth-thrusts/
- Equal-weight vs Cap-weight Ratio: https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/

---

Source: https://www.luxalgo.com/library/concept/sector-breadth/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/