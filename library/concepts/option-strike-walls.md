# Option Strike Walls

A Support/Resistance & Levels reference entry (Anchored/reference levels) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are Option Strike Walls?

Option strike walls are levels on the underlying's chart derived from the options market: strikes where unusually large open interest, volume, or estimated dealer gamma exposure is concentrated. The common labels are the call wall, the heavily loaded strike above spot expected to slow rallies and treated as [resistance](https://www.luxalgo.com/library/concept/resistance-level/), and the put wall, the loaded strike below spot watched as [support](https://www.luxalgo.com/library/concept/support-level/). The mechanism is hedging flow: when dealers are net long options gamma around a big strike, staying delta-neutral means selling as price rises toward it and buying as it falls away, which dampens movement near the strike and can pin price there into expiration.

The idea has academic support. A 2005 Journal of Financial Economics study by Ni, Pearson, and Poteshman documented that optionable stocks finish disproportionately close to option strikes on expiration days, with hedge rebalancing among the identified causes. In the late 2010s, analytics services began publishing dealer gamma exposure (GEX) estimates built on the same logic, and the call wall, put wall, and gamma flip vocabulary spread through retail trading alongside the growth of weekly and zero-days-to-expiration options.

These are inferred levels, not observed ones. Open interest shows where contracts sit, not who is long or short them, so every wall calculation embeds assumptions about dealer positioning, and different providers draw different walls from the same chain. Effects are strongest in heavily optioned underlyings such as index products and large-cap names, and near expiration, when hedging is most concentrated.

For chart traders the appeal is independent evidence. Classic levels such as [prior period levels](https://www.luxalgo.com/library/concept/prior-period-levels/), [floor pivots](https://www.luxalgo.com/library/concept/floor-pivots/), or [supply and demand zones](https://www.luxalgo.com/library/concept/supply-and-demand-zones/) are read off past price action, so they tend to agree with one another. A wall comes from positioning data instead, so agreement means more: when a put wall sits on a well-tested [S/R zone](https://www.luxalgo.com/library/concept/s-r-zone/), two unrelated mechanisms point at the same price.

## How to identify option strike walls

Walls live in the options chain rather than in price history, so identifying them means aggregating chain data and projecting it onto the underlying's chart.

1. Pull the option chain and choose the expirations to weight: the nearest weekly or monthly carries the most hedging pressure, though many services aggregate all listed expirations.
2. Sum open interest (or volume, or gamma-weighted open interest) by strike, netting calls and puts according to the chosen dealer-positioning assumption.
3. Mark the strike above spot with the largest call-side concentration as the call wall, and its put-side mirror below spot as the put wall.
4. Plot those strikes as horizontal lines on the underlying's chart, the same way you would draw a [period open](https://www.luxalgo.com/library/concept/period-opens/) or a pivot level.
5. Refresh after each session: open interest updates overnight, so walls migrate and a level that mattered last week may no longer be loaded.

## How traders use it

- As a session-level map: the call wall and put wall frame an expected range for index products, with the zone between them treated as the likely rotation area while dealer gamma is presumed positive.
- For regime context: when spot trades below the level where dealer gamma is estimated to flip negative, hedging flow amplifies moves instead of damping them, so traders expect wider, faster swings and size accordingly.
- As confluence with technical levels: a strike wall that lines up with a chart level such as a prior high, a round number, a [Fib retracement](https://www.luxalgo.com/library/concept/fib-retracement/), or a [Camarilla](https://www.luxalgo.com/library/concept/camarilla/) pivot marks a zone where hedging flow and technical order flow may both respond.
- For target and stop placement: a heavily loaded strike just past a profit objective argues for taking profit in front of the wall rather than beyond it, the same [level interaction](https://www.luxalgo.com/library/concept/level-interaction-rules/) logic applied to any strong level.
- On expiration days: watching for price to gravitate toward the largest nearby strike into the close, fading pushes away from it while conditions stay quiet, and standing aside when a directional catalyst overwhelms the pinning effect.

## Option Strike Walls vs price-based levels

- **S/R Zone** (https://www.luxalgo.com/library/concept/s-r-zone/): An S/R zone is drawn from price history: touches, reversals, and consolidation. A strike wall is derived from options positioning and can sit at a price the underlying has barely traded. When both mark the same area, evidence from two independent sources overlaps.
- **Supply & Demand Zones** (https://www.luxalgo.com/library/concept/supply-and-demand-zones/): Supply and demand zones infer resting institutional interest from the price moves it left behind. Strike walls infer dealer hedging pressure from the option chain. Both are about positioning, but one reads the footprint and the other reads reported inventory.
- **Floor Pivots** (https://www.luxalgo.com/library/concept/floor-pivots/): Floor pivots are a fixed formula on the prior session's high, low, and close, identical for everyone who computes them. Strike walls depend on provider assumptions about dealer positioning, so two services can publish different walls for the same session.

## FAQ

### Do option strike walls really act as support and resistance?

Often enough that index traders track them, especially into expiration when hedging is most concentrated, but not reliably. Walls are estimates built on assumptions about who holds each side of the open interest, they migrate as positioning changes from day to day, and a strong directional move can trade straight through one. Treat them as context, not barriers.

### Where does strike wall data come from?

From the options chain: open interest and volume aggregated by strike, often weighted by each contract's gamma to estimate dealer exposure. Exchange data does not reveal who is long or short, so providers apply positioning assumptions (commonly that dealers hold the other side of customer flow), which is why two services can publish different walls for the same underlying.

### What is the gamma flip level?

It is the estimated price below which dealers' net gamma turns negative. Above it, hedging flows lean against price moves; below it, the same flows chase price, selling weakness and buying strength, which tends to widen intraday swings. Like the walls themselves it is a modeled level, and providers using different assumptions place it at different prices.

### Do strike walls work on individual stocks or only on indexes?

The mechanism exists anywhere options trade, but the signal is cleanest where options volume is large relative to the underlying's turnover: index products and heavily optioned large caps. In names with thin chains, open interest concentrations are small relative to share volume, and hedging flow is rarely strong enough to matter.

### Are strike walls the same as max pain?

No. Max pain is the single expiration price that would minimize the total value of outstanding options, a static payoff calculation. Strike walls describe where hedging pressure is concentrated right now and are used as intraday support and resistance. They can coincide, but they answer different questions.

## Related concepts

- Prior Period Levels: https://www.luxalgo.com/library/concept/prior-period-levels/
- All-time & 52-week Extremes: https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/
- Period Opens: https://www.luxalgo.com/library/concept/period-opens/
- Monday Range: https://www.luxalgo.com/library/concept/monday-range/
- Overnight & ETH Levels: https://www.luxalgo.com/library/concept/overnight-and-eth-levels/
- Anchored VWAP As Level: https://www.luxalgo.com/library/concept/anchored-vwap-as-level/
- Naked POC As Level: https://www.luxalgo.com/library/concept/naked-poc-as-level/
- Max Pain Level: https://www.luxalgo.com/library/concept/max-pain-level/
- Wickless Candle Levels: https://www.luxalgo.com/library/concept/wickless-candle-levels/

---

Source: https://www.luxalgo.com/library/concept/option-strike-walls/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/