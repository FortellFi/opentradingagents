# Vanna/charm Flows

A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are vanna and charm flows?

Vanna and charm are second-order option Greeks. Vanna measures how an option's delta changes when [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) changes; charm measures how delta changes as time passes. They matter to traders because market makers carrying large option books hedge their net delta in the underlying, so when volatility shifts or the calendar simply rolls forward, the required hedge changes and dealers must buy or sell to stay neutral. Those mechanical adjustments are what commentary calls vanna and charm flows.

The classic setup involves dealers who are net short the puts customers bought as protection. A short put leaves the dealer with positive delta, hedged by shorting the underlying. If implied volatility falls, out-of-the-money put deltas shrink and part of that short hedge gets bought back (vanna). As expiration approaches, the same deltas decay on a schedule, prompting further buybacks (charm). In calm, volatility-crushing tape this can create a steady, price-insensitive bid that builds into monthly option expirations and fades once positions roll off.

Vanna and charm sit alongside [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) in the dealer-flow framework: gamma covers hedging tied to spot price moves, while vanna and charm cover hedging tied to volatility and time. Estimating any of them requires the aggregate option [open interest](https://www.luxalgo.com/library/concept/open-interest/) across the chain plus assumptions about which side of each position dealers hold.

## Why there's no indicator for this

No chart indicator can compute vanna or charm flows from price and volume, because none of the inputs are on the chart. A credible estimate needs full options chain snapshots (strikes, expiries, open interest, and implied volatilities per contract), a positioning model that guesses whether customers bought or sold each line, and constant updates as the chain changes. Vendors sell exactly this: chain-derived exposure estimates refreshed daily or intraday. Such proxies can approximate the sign and rough size of aggregate dealer hedging, but they cannot observe actual dealer inventories, which are private, and they inherit every error in their positioning assumptions. Anything computed from OHLCV alone is a narrative overlay, not a measurement.

## How traders use it

- As expiration-calendar context: desks describe supportive vanna and charm flows building into monthly OPEX during quiet, falling-volatility stretches, followed by a window of weakness once the expiring positions roll off.
- As a companion to gamma exposure regimes: positive-gamma, declining-volatility conditions are where vanna and charm narratives carry the most weight, since all three flows are estimated from the same chain data.
- To explain volatility-crush rallies: when the [VIX](https://www.luxalgo.com/library/concept/vix/) is falling hard after an event passes, part of the equity bid is commonly attributed to dealers unwinding put hedges.
- For timing rather than direction: traders use estimated flow windows to schedule entries and exits around known expiration dates, not as standalone buy or sell signals.

## Vanna/charm flows vs adjacent concepts

- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): Gamma hedging reacts to spot price moves; vanna and charm hedging reacts to volatility changes and the passage of time. Vanna and charm narratives typically draw the most attention when gamma pressure is quiet.
- **Implied Volatility** (https://www.luxalgo.com/library/concept/implied-volatility/): Implied volatility is the input; vanna flow is the consequence. When the IV surface falls, out-of-the-money deltas shrink toward zero, and unwinding the hedges against those deltas produces the buying that vanna commentary describes.

## FAQ

### What is the difference between vanna and charm?

Vanna is the sensitivity of an option's delta to changes in implied volatility; charm is the sensitivity of delta to the passage of time. Both force delta-hedgers to adjust positions even when the underlying price sits still.

### Do vanna and charm flows explain rallies into OPEX?

They are a plausible mechanical contributor in falling-volatility regimes, and the pattern has been widely discussed in recent years, but the effect is regime-dependent and hard to verify. Treat it as context, not a rule.

### Where does vanna and charm data come from?

From vendors that process daily options chain snapshots and apply dealer-positioning models. Different vendors publish materially different estimates, which is itself a warning about how much precision to expect.

### Do vanna and charm matter for individual stocks?

Mostly for indices and heavily optioned large caps, where option open interest is large relative to underlying liquidity. In lightly optioned names the hedge flows are usually too small to move price.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/

---

Source: https://www.luxalgo.com/library/concept/vanna-charm-flows/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/