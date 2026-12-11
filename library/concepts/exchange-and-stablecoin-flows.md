# Exchange & Stablecoin Flows

Also known as: reserves, supply.
A Breadth, Sentiment & External Data concept (Crypto-native) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Exchange & Stablecoin Flows?

Exchange and stablecoin flows are on-chain supply metrics built from labeled exchange wallets. Coin inflows count units moving onto centralized exchanges, outflows count units withdrawn from them, and reserves track the running balance held on exchange addresses. Stablecoin versions track the same movements for dollar-pegged tokens, plus total stablecoin supply. The common reading treats coin inflows as growth in immediately sellable supply, coin outflows as coins moving into storage, and rising stablecoin balances on exchanges as potential spot buying power sitting at the point of sale.

The metrics are products of the on-chain analytics industry that matured in the late 2010s, when providers began publishing datasets built by tagging exchange deposit addresses and tracing wallet linkages. Every transfer on a public blockchain is visible, so anyone can count coins moving to and from tagged addresses; the hard part, where providers compete, is label completeness and accuracy. Stablecoin data adds issuance: mints and burns change total supply, which analysts read as capital entering or leaving crypto rails.

These metrics are estimates, not ledger truths. Wallet labeling is heuristic, exchanges shuffle funds internally between hot and cold storage, and custody or collateral migrations can print large flows with no directional intent. Reserve levels also drift structurally over multi-year periods as self-custody and collateral practices change, so most analysts read flows as a supply-and-demand backdrop, normalized against recent history, rather than as trade signals.

Within a sentiment-and-breadth toolkit these flows do the job market internals do in equities. Where an index trader reads [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) to judge participation, a crypto trader reads reserves and stablecoin balances to judge potential supply and demand. The stablecoin side also supports relative analysis: stablecoin dominance, the share of total crypto market value parked in dollar pegs, is a [ratio chart](https://www.luxalgo.com/library/concept/ratio-charts/) that acts like a fear gauge, loosely comparable to the [VIX](https://www.luxalgo.com/library/concept/vix/) except that it measures allocation rather than option prices.

## How to Read Exchange & Stablecoin Flows

These are data series plotted beneath price rather than shapes on the chart, so identification means setting them up and defining what counts as unusual.

1. Plot exchange reserves, netflow (inflows minus outflows), and exchange stablecoin balances from a data provider or an indicator that ingests them, aligned under price.
2. Normalize before judging: compare today's flow with its own recent distribution, such as a 90-day average and extremes, since raw units drift across eras and assets.
3. Separate sustained shifts from spikes: weeks of net outflows during flat price is a supply story; a single giant inflow is an event to investigate, not a trend.
4. Check benign explanations: internal reshuffles, custody migrations, and collateral moves print large flows with no directional intent.
5. Read both sides together: falling coin reserves with rising exchange stablecoin balances is the classic accumulation configuration; the reverse is the distribution warning.
6. Return to price: flows frame conditions; entries, exits, and invalidation come from chart structure.

## How traders use it

- As swing-timeframe context: sustained coin outflows alongside growing stablecoin reserves are read as accumulation conditions, while heavy coin inflows during rallies flag distribution risk. Price structure still decides the trade.
- As an event-risk flag: an unusually large single inflow to an exchange, judged against the metric's own recent distribution, warns that a major holder may be positioning to sell, and is often cross-checked against whale-wallet trackers before it is acted on.
- As one input in a broader on-chain stack, alongside valuation gauges such as MVRV and SOPR from the [on-chain valuation suite](https://www.luxalgo.com/library/concept/on-chain-valuation-suite/), to frame where in the cycle supply is moving.
- As cycle context: multi-year reserve trends and stablecoin supply growth are read against [crypto cycle models](https://www.luxalgo.com/library/concept/crypto-cycle-models/), since flow behavior near cycle extremes differs from mid-cycle churn.
- As a spot-versus-leverage check: pairing flows with [open interest](https://www.luxalgo.com/library/concept/open-interest/) distinguishes rallies backed by coins leaving exchanges from rallies built on derivatives positioning, the same cross-checking instinct behind [intermarket analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/).

## Exchange & Stablecoin Flows vs Related Metrics

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest counts outstanding derivative contracts, capturing leverage and positioning. Exchange flows track spot coins and stablecoins physically moving. Major moves usually involve both, but they regularly diverge, and the divergence is informative.
- **On-chain Valuation Suite** (https://www.luxalgo.com/library/concept/on-chain-valuation-suite/): Valuation gauges such as MVRV and SOPR ask whether holders are in profit and are realizing it. Flows ask where supply physically sits. One prices the crowd's position, the other maps its logistics.
- **Crypto Cycle Models** (https://www.luxalgo.com/library/concept/crypto-cycle-models/): Cycle models frame multi-year expectations from halvings and long moving averages. Flows are a rolling supply-and-demand backdrop that updates daily; the two run on different clocks and answer different questions.

## FAQ

### Do exchange inflows mean the price is about to drop?

No. Inflows raise the supply that could be sold, but many large transfers are internal shuffles, collateral moves, or market-maker logistics rather than sell orders. Wallet-labeling errors add noise on top. Treat a spike as a risk flag worth checking against price behavior, not as a standalone sell signal.

### What is the Stablecoin Supply Ratio?

A gauge that divides bitcoin's market capitalization by the total market capitalization of stablecoins. A lower ratio implies stablecoin holders control more potential buying power relative to bitcoin's size; a higher ratio implies less. It is a slow, relative measure of sidelined capital, not a timing tool, and it says nothing about whether holders intend to deploy it.

### How accurate is exchange reserve data?

Only as accurate as the labels. Providers tag exchange addresses through deposit patterns, disclosures, and forensic tracing, but no label set is complete, exchanges change wallet architecture, and history is revised as labels improve. Reserve levels from two providers routinely differ; the trend usually agrees better than the levels.

### What does rising stablecoin supply mean for crypto?

Growth in total stablecoin supply means more capital sitting on crypto rails, usually read as potential demand for coins. It is a permissive condition rather than a driver: supply can grow for payments, settlement, or yield reasons that never touch spot markets. Sustained contraction, as seen in 2022, is generally read as capital leaving the ecosystem.

### Do falling exchange reserves mean a supply squeeze is coming?

Not by themselves. Reserves have fallen over multi-year stretches for structural reasons: growing self-custody after exchange failures, coins migrating to custodial products not labeled as exchanges, and collateral held elsewhere. A squeeze narrative needs demand evidence alongside the supply trend; the reserve chart alone cannot carry it.

### What is stablecoin dominance?

The percentage of total crypto market capitalization held in stablecoins. It rises when capital rotates out of volatile coins into dollar pegs and falls when risk appetite returns, which is why traders chart it as a sentiment gauge and watch its trend breaks alongside bitcoin's chart.

## Implementations in the Library

- Stablecoin Dominance (LuxAlgo): https://www.luxalgo.com/library/indicator/stablecoin-dominance/
- On-Chain Analysis (LuxAlgo): https://www.luxalgo.com/library/indicator/on-chain-analysis/

## Related concepts

- Liquidation Clusters: https://www.luxalgo.com/library/concept/liquidation-clusters/
- Open Interest: https://www.luxalgo.com/library/concept/open-interest/
- On-chain Valuation Suite: https://www.luxalgo.com/library/concept/on-chain-valuation-suite/
- Crypto Cycle Models: https://www.luxalgo.com/library/concept/crypto-cycle-models/
- Power-law Growth Curves: https://www.luxalgo.com/library/concept/power-law-growth-curves/
- Whale-wallet Tracking: https://www.luxalgo.com/library/concept/whale-wallet-tracking/
- Funding Rate: https://www.luxalgo.com/library/concept/funding-rate/
- Futures Basis: https://www.luxalgo.com/library/concept/futures-basis/
- Long/short Account Ratio: https://www.luxalgo.com/library/concept/long-short-account-ratio/
- NVT Ratio: https://www.luxalgo.com/library/concept/nvt-ratio/

---

Source: https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/