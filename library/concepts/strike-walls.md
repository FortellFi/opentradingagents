# Strike Walls

A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are strike walls?

Strike walls are option strikes carrying unusually large open interest or dealer gamma for a given expiry. Options-analytics services typically call the dominant call strike above spot the 'call wall' and the dominant put strike below the 'put wall'; between them lies the zone where hedging activity is heaviest.

The mechanics come from dealer hedging. When market makers are net long options around a big strike, their re-hedging leans against movement near it: selling as price rises toward the wall, buying as it falls back. That makes walls behave like soft barriers or magnets, often capping rallies at heavy call strikes and cushioning dips at heavy put strikes.

Walls are positioning features, not chart levels. They exist only while the [open interest](https://www.luxalgo.com/library/concept/open-interest/) behind them exists: they migrate as positions roll, lose force once expiration clears the strikes, and can fail outright when dealers are net short options and hedging chases price instead of fading it.

## How to read an open interest profile for walls

A standard option chain is enough to approximate the walls yourself.

1. Pull open interest by strike for the nearest expirations, which carry the most hedging force per contract.
2. Mark the largest call OI strikes above spot and the largest put OI strikes below; those are the candidate walls.
3. Watch behavior on approach: repeated stalls and fades fit pinning, while a decisive break can accelerate as hedges flip.
4. Re-draw after each expiration, since walls reset as the OI rolls off, and treat vendor gamma walls as modeled refinements of the same read.

## Why there's no indicator for this

Locating walls takes the option chain: open interest and volume by strike and expiry, greeks computed from [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/), and a model that signs who is long and who is short each contract. None of that appears in the underlying's price and volume, and open interest itself is published only once a day by clearing houses, so a chart study cannot honestly draw a wall.

Vendors publish wall levels from chain data, and the arithmetic on OI is real. The dealer-positioning layer is a proxy resting on assumptions, for instance that customers tend to buy puts and sell calls, which are plausible on average but break in unusual flow regimes. A vendor wall maps where hedging pressure plausibly sits; it cannot confirm actual dealer books.

## How traders use it

- As an expected-range frame for index trading: the put wall and call wall bracket the zone many desks assume until positioning shifts.
- In combination with [gamma exposure](https://www.luxalgo.com/library/concept/gamma-exposure/): walls carry more weight in long-gamma regimes, where hedging fades moves, than in short-gamma ones.
- For expiration trades: pin attempts near dominant strikes into Friday, and wider-range setups once expiry clears the walls.
- In crypto, where big strikes on listed BTC and ETH options play the same role and get read next to [liquidation clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/) on perpetuals.
- For trade location: avoiding fresh shorts straight into a put wall or taking profits into a call wall, with volatility context from the [VIX](https://www.luxalgo.com/library/concept/vix/).

## Strike walls vs related concepts

- **Open Interest** (https://www.luxalgo.com/library/concept/open-interest/): Open interest is the raw material; a wall is the judgment that one strike's OI is large enough to bend hedging flows around it.
- **Gamma Exposure** (https://www.luxalgo.com/library/concept/gamma-exposure/): Gamma exposure aggregates hedging pressure into one curve; walls name the specific strikes where that pressure concentrates.
- **Liquidation Clusters** (https://www.luxalgo.com/library/concept/liquidation-clusters/): Liquidation clusters map forced flows from leveraged perpetual positions; walls map option-hedging flows. Both mark zones where mechanical flows kick in.

## FAQ

### Are strike walls just support and resistance?

They can behave similarly, but the mechanism differs: walls come from hedging around outstanding options, so they migrate with positioning and expire with the contracts, unlike classic chart levels.

### What is the difference between a call wall and a gamma wall?

Vendor vocabulary overlaps. Call wall usually means the largest call-gamma strike above spot; gamma wall is often used generically for any strike where hedging pressure concentrates.

### Do strike walls always hold?

No. One-sided flow, news, or a short-gamma dealer book can slice through, and a broken wall can flip from barrier to accelerant as hedges reposition.

### How often do wall levels update?

Official open interest updates once daily, so walls redraw each morning; intraday vendor estimates infer changes from volume and are softer numbers.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX: https://www.luxalgo.com/library/concept/vix/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/strike-walls/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/