# Max Pain

A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is max pain?

Max pain is the strike at which options expiring on a given date would pay out the least in total. If the underlying settled exactly there, the combined intrinsic value of all in-the-money calls and puts, weighted by [open interest](https://www.luxalgo.com/library/concept/open-interest/), would sit at its minimum: buyers in aggregate feel maximum 'pain' while writers keep the most premium.

It is pure arithmetic on the option chain. For one expiry, assume settlement at each strike in turn, total what every outstanding contract would then be worth, and take the strike that minimizes the sum. Because open interest builds and rolls, the level is recalculated daily and can migrate sharply during expiration week.

The max pain theory adds a claim: that price tends to drift toward this strike into expiry. The kernel is real, since research has documented clustering of prices near heavily optioned strikes on expiration days, plausibly from dealers unwinding delta hedges. The strong version, that markets get steered to punish option buyers, is poorly supported, and evidence for max pain as a predictive target is mixed.

## How to read a max pain level

Most options portals publish the level per expiry; reading it well takes a minute.

1. Confirm which expiration the level refers to; weekly levels move around far more than monthlies.
2. Measure the distance from spot: near-the-money levels are plausible pin territory, faraway ones usually reflect stale positioning.
3. Scan the whole open-interest profile rather than the single summary strike; two big clusters can matter more than the minimizing point.
4. Track the level daily into expiry, and remember open interest updates each morning, so intraday shifts are invisible.

## Why there's no indicator for this

Computing max pain requires strike-level open interest for a specific expiration, which comes from clearing-house data and is published with a one-day lag. A chart of the underlying carries none of it: no price or volume study can count the contracts outstanding at each strike. Options portals publish max pain per expiry, and that arithmetic is honest, but it is chain data being displayed, not a signal derived from the chart.

Even with the chain in hand, the number is a snapshot with no force of its own. Yesterday's open interest can be rebuilt by today's flow within hours, and nothing in the calculation obliges price to travel anywhere. It marks where positioning concentrates, and that is all.

## How traders use it

- As expiration-week context: traders note whether spot is gravitating toward the level or trending away as Friday approaches.
- As a rough companion to hedging maps: many desks skip the summary strike and read the full strike profile through [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) instead.
- By premium sellers as one input to strike selection, weighed against [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/), never as a standalone forecast.
- In crypto, where max pain on BTC and ETH monthly expiries is widely quoted and read next to [funding rates](https://www.luxalgo.com/library/concept/funding-rate/) and [liquidation clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/).

## Max pain vs related options reads

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest is the raw ledger max pain is computed from; the full OI profile across strikes usually says more than the single minimizing strike.
- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): Gamma exposure models the hedging flows that push price around all week; max pain is a static settlement summary with no flow mechanics inside it.

## FAQ

### Does price really get pinned to max pain?

Sometimes expiries settle nearby, and pinning around big strikes is documented, but studies do not show reliable convergence to max pain specifically. It is context, not a magnet you can trade blindly.

### Is max pain evidence of manipulation?

No. Routine delta-hedge unwinds by market makers can nudge price toward heavy strikes without any coordination, and plenty of expiries settle nowhere near the level.

### How often does max pain change?

Whenever open interest updates, which is effectively daily, and it can jump during expiration week as positions roll between strikes and expiries.

### Does max pain work for crypto options?

The same arithmetic applies to listed crypto option chains, and levels for the major monthly expiries are widely cited. Thinner liquidity means the read deserves extra skepticism.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/max-pain/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/