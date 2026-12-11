# Gamma Exposure

Also known as: dealer positioning, zero-gamma flip.
A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is Gamma Exposure?

Gamma exposure (GEX) estimates how much option dealers' hedging must respond to price movement. Gamma is the rate at which an option's delta changes as the underlying moves; aggregate exposure is estimated by multiplying each listed option's gamma by its [open interest](https://www.luxalgo.com/library/concept/open-interest/) and contract multiplier, then summing across strikes and expirations. Open interest does not reveal who is long, so the common convention assumes dealers are long the calls and short the puts their customers trade, making the call side contribute positive gamma and the put side negative.

The sign of the total matters. When dealers are net long gamma, staying delta-neutral forces them to sell as price rises and buy as it falls, which tends to dampen moves and can pin price near heavily traded strikes (so-called strike walls). Net short gamma reverses that: hedging chases price and can amplify moves. The zero-gamma flip is the estimated spot level where the regime changes.

Dealers have always managed book gamma internally; what changed is retail visibility. The aggregated metric spread in the late 2010s through options-analytics services, with SqueezeMetrics' GEX white paper widely credited for popularizing the approach and the acronym; it entered mainstream commentary as index option volume and short-dated contracts boomed after 2020. Level maps for SPX, NDX, and their ETFs are now daily-positioning staples.

Why it matters, and why to stay skeptical: GEX turns public option data into a mechanical flow forecast, rare among sentiment tools. Positive-gamma stretches are associated with the quiet, mean-reverting tape that also shows up as a subdued [VIX](https://www.luxalgo.com/library/concept/vix/), while negative-gamma stretches accompany wider ranges. It resembles forced-flow maps like [liquidation heatmaps](https://www.luxalgo.com/library/concept/liquidation-clusters/) in crypto: both locate where mechanical buying or selling should kick in. But all of it is inference from assumptions, not an observed dealer book, and vendor estimates disagree.

## How to read a gamma exposure profile

GEX arrives as a net reading plus strike levels derived from the option chain, usually overlaid on the underlying's chart.

1. Pull a GEX profile for the index or stock: gamma aggregated by strike, the net total, and the estimated zero-gamma level; indicators plot these as lines on price.
2. Locate spot relative to the zero-gamma flip: above it, the estimated dealer book is net long gamma and hedging leans against moves; below, hedging chases moves.
3. Mark the largest positive and negative gamma strikes near spot, the candidate pinning or acceleration zones, typically round numbers carrying heavy open interest.
4. Note expiration timing: gamma concentrated in an imminent expiry rolls off afterward, so levels that mattered into Friday can be irrelevant by Monday.
5. Compare two sources when possible; where vendors disagree materially, treat the zones as soft context rather than hard lines.

## How it's calculated

Gamma exposure aggregates the gamma of all listed options into an estimate of the dollar delta-hedging flow dealers face for a 1% move in the underlying.

```
GEX_i = s_i × gamma_i × OI_i × M
s_i = +1 if contract i is a call, s_i = -1 if contract i is a put
GEX = (Σ GEX_i over all listed contracts i, every strike and expiry) × S^2 × 0.01
Zero-gamma flip: the spot level S_flip at which GEX, recomputed with S = S_flip and each gamma_i re-evaluated at that spot, equals 0

  i: index over listed option contracts
  gamma_i: model gamma of contract i, the change in delta per 1-point move in S, per share
  OI_i: open interest of contract i, in contracts
  M: contract multiplier (100 shares for standard US equity options)
  s_i: dealer-positioning sign (+1 for calls, -1 for puts)
  GEX_i: signed share-gamma contribution of contract i
  S: current spot price of the underlying
  GEX: dollar gamma exposure per 1% move in S
  S_flip: zero-gamma flip level
```

Signs follow the naive dealer assumption of the SqueezeMetrics GEX paper: dealers are long the calls customers sold and short the puts customers bought; some providers infer dealer direction from trade data instead.

gamma_i comes from an option pricing model (typically Black-Scholes) at each contract's implied volatility.

A share-based variant skips the S^2 × 0.01 scaling and reports Σ GEX_i (over the same contracts) as delta shares per 1-point move; summing per strike gives the gamma profile used to locate the flip.

## How traders use it

- As a volatility-regime read: positive-gamma conditions favor range and mean-reversion tactics, while negative-gamma conditions warrant trend-following posture and wider stops; most traders pair the read with [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) for fuller context.
- As a levels framework: large-gamma strikes and the zero-gamma flip are mapped as zones where hedging pressure may pin or release price, especially into large expirations when that exposure rolls off.
- As a positioning cross-check: a net number built from heavy put buying tells a different story than the same number built from call overwriting, which is why GEX is often read next to put/call ratios.
- As an expiration playbook: monthly and quarterly expirations remove large slabs of strike gamma at once; traders watch whether an index pinned into expiry starts moving freely once that exposure rolls off.
- As a flow-versus-participation filter: pairing the gamma regime with breadth readings such as [advance/decline internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) or the [McClellan Oscillator](https://www.luxalgo.com/library/concept/mcclellan-oscillator/) helps separate hedging-driven index moves from broadly participated ones.

## Gamma exposure vs related gauges

- **Implied Volatility** (https://www.luxalgo.com/library/concept/implied-volatility/): Implied volatility is the market's price for future movement; gamma exposure estimates how dealers must trade as movement happens. IV says what magnitude is being paid for; GEX suggests whether hedging flows will damp or amplify it.
- **VIX** (https://www.luxalgo.com/library/concept/vix/): The VIX compresses S&P 500 option prices into a single 30-day volatility number with no positioning story attached. GEX uses the same option chain but weights by open interest to infer flow direction. A low VIX alongside heavily positive gamma describes a suppressed-volatility regime; disagreement between the two is often the more interesting signal.
- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest is the raw ingredient: contracts outstanding per strike. GEX transforms it by multiplying by each contract's gamma and applying a sign convention about who holds what. Open interest is observed fact; the dealer-side attribution is the assumption that turns fact into estimate.

## FAQ

### What does negative gamma exposure mean for the market?

It means the estimated dealer book gains delta as price falls and sheds delta as price rises, so re-hedging sells into weakness and buys into strength. That mechanical flow can amplify moves in both directions and is associated with wider intraday ranges. It describes hedging pressure, not direction: negative-gamma markets can rally violently too.

### How reliable are GEX levels?

They are estimates stacked on assumptions: which side dealers hold, how continuously they re-hedge, and whether open interest is positioned the way the convention says. Different vendors produce different levels from the same option chain. Treat published gamma levels as context zones to test against actual price behavior, not as precise lines.

### What is the zero-gamma flip level?

It is the spot price where the estimated aggregate dealer gamma changes sign. Above it, hedging is presumed to lean against moves; below it, hedging chases them. Because it comes from open interest plus a dealer-side convention, vendors publish different flip points, and the level shifts with positions and expirations, sometimes intraday.

### Why do gamma levels matter more near options expiration?

Gamma is largest for near-the-money options close to expiry, so hedging flows concentrate around heavily traded strikes in the final sessions. That is when pinning is most plausible, and why the next session can trade differently: the expiring open interest, and the hedges against it, drop off the book.

### Does positive gamma mean the market cannot fall?

No. Positive gamma describes damping flows, not a floor. Markets in positive-gamma regimes still fall on real selling; hedging just slows the move. A large enough decline pushes spot below the flip level, converting damping into amplifying, one reason drawdowns can accelerate once underway.

### Can I calculate gamma exposure myself?

The arithmetic is public: each option's gamma times open interest times the contract multiplier (typically 100 shares), summed with calls positive and puts negative under the standard dealer convention. The hard parts are inputs and assumptions: you need a current chain with good greeks, and the sign convention simplifies who actually holds what.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/gamma-exposure/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/