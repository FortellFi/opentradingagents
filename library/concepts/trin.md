# TRIN

Also known as: Arms Index.
A Breadth, Sentiment & External Data reference entry (Breadth) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is TRIN?

TRIN, short for Trading Index and better known as the Arms Index after Richard Arms, who introduced it in 1967, is a market breadth ratio built from exchange internals. It divides the ratio of advancing to declining issues by the ratio of advancing to declining volume, asking whether trading volume is concentrating in the stocks going up or the stocks going down, relative to how many stocks are moving each way.

The scale runs inverted. A reading of 1.0 means volume is spread proportionally between winners and losers. Below 1.0, advancers are attracting an outsized share of volume, generally read as genuine buying pressure. Above 1.0, volume is crowding into decliners, and very high prints have historically appeared on panic days.

TRIN updates throughout the session from NYSE internals, with a Nasdaq counterpart also published, and it sits on index day traders' screens alongside the [TICK Index](https://www.luxalgo.com/library/concept/tick-index/) and the raw [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) it is built from.

## How to read TRIN

If your platform carries TRIN as a quotable symbol, the reading routine is straightforward:

1. Anchor on 1.0, the proportional split: below 1.0 leans bullish, above 1.0 leans bearish, and distance from 1.0 measures the imbalance.
2. Respect the asymmetry: TRIN can only fall toward zero but can spike far higher, so many practitioners smooth it or use a log scale.
3. Flag extremes: spikes above roughly 2.0 have historically accompanied indiscriminate selling, while readings near 0.5 have marked one-sided buying.
4. Demand agreement: a high TRIN alongside a deeply negative [TICK Index](https://www.luxalgo.com/library/concept/tick-index/) and lopsided decliners describes broad liquidation rather than sector rotation.

## Why there's no indicator for this

TRIN cannot be derived from the price and volume of any symbol on your chart. Its four inputs are exchange-wide aggregates: the count of advancing issues, the count of declining issues, total volume in advancing issues, and total volume in declining issues, updated continuously across the whole listed universe. That is a consolidated breadth feed published by the exchange and redistributed by data vendors, not something a script can reconstruct from SPY or ES candles. Where TRIN appears on a platform, it is carried as its own quotable symbol computed upstream from that feed.

Basket-built proxies that aggregate internals across a few hundred liquid names can approximate the direction of the reading, but they miss the full-universe issue counts and the true up/down volume split, which are exactly what make the extreme readings meaningful.

## How traders use it

- Intraday confirmation: index futures traders check whether a sell-off comes with a rising TRIN; falling prices with a flat TRIN suggest the move lacks broad volume participation.
- Capitulation spotting: extreme high readings are treated as contrarian evidence that selling has become forced, cross-checked against [New Highs − New Lows](https://www.luxalgo.com/library/concept/new-highs-new-lows/) and volatility gauges such as the [VIX](https://www.luxalgo.com/library/concept/vix/).
- Smoothing: many practitioners average TRIN over roughly ten sessions to build an overbought/oversold gauge, similar in spirit to the [McClellan Oscillator](https://www.luxalgo.com/library/concept/mcclellan-oscillator/) but weighted by volume.
- Regime context: persistent closes on one side of 1.0 feed breadth-based regime calls alongside signals like [breadth thrusts](https://www.luxalgo.com/library/concept/breadth-thrusts/).

## TRIN vs adjacent breadth gauges

- **TICK Index** (https://www.luxalgo.com/library/concept/tick-index/): An instantaneous count of stocks on upticks minus downticks, with no volume dimension. TRIN adds volume weighting and evolves through the session rather than flickering tick by tick.
- **McClellan Oscillator** (https://www.luxalgo.com/library/concept/mcclellan-oscillator/): A smoothed momentum construct on daily net advances that tracks breadth trends across weeks; TRIN is a same-session ratio snapshot.

## FAQ

### Why is a low TRIN bullish and a high TRIN bearish?

Volume sits in the denominator. When advancing volume outruns the share of advancing issues, the denominator grows faster than the numerator and the ratio drops. Heavy volume in winners pushes TRIN down; heavy volume in losers pushes it up.

### What counts as an extreme TRIN reading?

There is no official threshold. Closes above roughly 2.0 have clustered around panic days and readings below about 0.5 around one-sided buying, but levels drift with market structure, so most traders calibrate against the recent distribution.

### Is TRIN still useful in modern markets?

It still describes where volume flows, but ETF creation and redemption, rebalances, and volume concentration in mega-cap names can distort single prints. Most desks treat it as one input among several internals rather than a standalone signal.

## Related concepts

- Advance/decline Internals: https://www.luxalgo.com/library/concept/advance-decline-internals/
- Up/down Volume: https://www.luxalgo.com/library/concept/up-down-volume/
- TICK Index: https://www.luxalgo.com/library/concept/tick-index/
- % Stocks Above 20/50/200-day MA: https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/
- New Highs − New Lows: https://www.luxalgo.com/library/concept/new-highs-new-lows/
- Participation Divergence at Index Highs: https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/
- McClellan Oscillator: https://www.luxalgo.com/library/concept/mcclellan-oscillator/
- Breadth Thrusts: https://www.luxalgo.com/library/concept/breadth-thrusts/
- Equal-weight vs Cap-weight Ratio: https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/
- Sector Breadth: https://www.luxalgo.com/library/concept/sector-breadth/

---

Source: https://www.luxalgo.com/library/concept/trin/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/