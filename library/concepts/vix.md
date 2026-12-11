# VIX

Also known as: Cboe Volatility Index, volatility index.
A Breadth, Sentiment & External Data reference entry (Options-derived) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is the VIX?

The VIX is Cboe's Volatility Index: a live estimate of how much volatility the options market expects from the S&P 500 over the next 30 days, expressed in annualized percentage points. It is computed from the prices of a wide strip of out-of-the-money SPX options across strikes, so it is not a survey or a sentiment poll; it is derived from what hedgers and speculators are actually paying. It earned the nickname 'fear gauge' because index [implied volatility](https://www.luxalgo.com/library/concept/implied-volatility/) typically rises when stocks fall, as demand for protective puts increases. The index launched in 1993 and moved to its current SPX-based methodology in 2003.

As a rule of thumb, readings in the low-to-mid teens have marked calm regimes, the 20s elevated uncertainty, and 30-plus genuine stress; panic extremes reached the 80s in 2008 and 2020. Those bands drift across eras, so percentile context beats absolute thresholds. The VIX is strongly mean reverting: it cannot trend to zero or climb forever, and it spikes far faster than it decays. Its futures curve (the volatility [term structure](https://www.luxalgo.com/library/concept/volatility-term-structure/)) carries separate information: contango is the usual state, and inversion into backwardation marks acute near-term fear. For markets without listed options, price-based synthetic equivalents approximate the same idea.

## How to read the VIX

The VIX is a level, a direction, and a curve, and each carries different information.

1. Locate the level in its own history using a [percentile rank](https://www.luxalgo.com/library/concept/percentile-rank/) over several years rather than fixed thresholds; a print of 20 means different things in a 12-VIX era and a 25-VIX era.
2. Read speed: a vertical spike marks an active stress event, while a slow grind higher underneath a rising stock market shows hedging demand building quietly, a classic caution flag.
3. Check the term structure: front VIX futures below later months (contango) is the normal state, while front above later (backwardation) says the market fears the immediate future more than the distant one.
4. Pair it with price action: a VIX spike that stalls and rolls over while the index stabilizes is a common washout signature, but it confirms after the turn, not during the spike.

## How traders use it

- As a regime filter: many equity strategies gate exposure or size on the VIX, running smaller or defensive books above a chosen percentile band and fuller risk in calm regimes.
- As a contrarian extreme marker: VIX blowoffs have historically clustered near capitulation lows in stocks, so extreme spikes put mean-reversion buyers on alert; they are context for a bottoming process, not a timing signal by themselves.
- As a divergence tell: new index highs with the VIX refusing to make new lows, or rising outright, indicate persistent demand for protection under the surface; intraday SPX-VIX divergence is watched the same way.
- As a cross-asset risk barometer: FX, crypto, and commodity traders treat the VIX as a proxy for global risk appetite, since equity volatility shocks propagate through [correlation](https://www.luxalgo.com/library/concept/correlation/) regimes.

## The VIX vs related concepts

- **Implied Volatility** (https://www.luxalgo.com/library/concept/implied-volatility/): Implied volatility is the general quantity embedded in any option's price; the VIX is one standardized index of it, for one underlying (SPX) and one horizon (30 days). All VIX movement is IV movement; the reverse is not true.
- **Put/call Ratio** (https://www.luxalgo.com/library/concept/put-call-ratio/): Both are options-derived sentiment reads, but the put/call ratio counts trading activity (how many puts versus calls traded), while the VIX measures the price of options. Activity can be hedged or speculative; price is what participants actually commit.
- **Realized Volatility** (https://www.luxalgo.com/library/concept/realized-volatility/): Realized volatility measures the movement the S&P actually delivered; the VIX prices the movement expected next. The VIX usually trades above subsequently realized volatility (the variance risk premium), and that gap widens or inverts around stress.

## FAQ

### What does a VIX above 30 mean?

The market is pricing roughly 30% annualized volatility for the S&P 500, which works out to expected daily swings near 1.9% (30 divided by the square root of 252 trading days). Historically that zone has coincided with corrections, crises, and major event risk. It signals stress conditions, not automatically a bottom.

### Can you buy the VIX directly?

No. The VIX is a calculated index, not a tradable asset. Exposure comes through VIX futures, options on those futures, and exchange-traded products built on them, all of which track the futures curve rather than the spot index. Because the curve is usually in contango, long-volatility products tend to bleed value during calm markets.

### Why does the VIX rise when stocks fall?

Falling markets increase demand for index puts as protection, and option prices get bid when realized swings expand, so implied volatility rises. The relationship is a strong tendency in equity indices, not a law: the VIX can drift higher during quiet rallies as hedging demand builds, and it occasionally falls on down days.

## Related concepts

- Put/call Ratio: https://www.luxalgo.com/library/concept/put-call-ratio/
- Implied Volatility: https://www.luxalgo.com/library/concept/implied-volatility/
- VIX Term Structure: https://www.luxalgo.com/library/concept/vix-term-structure/
- VVIX: https://www.luxalgo.com/library/concept/vvix/
- SKEW Index: https://www.luxalgo.com/library/concept/skew-index/
- Gamma Exposure: https://www.luxalgo.com/library/concept/gamma-exposure/
- Max Pain: https://www.luxalgo.com/library/concept/max-pain/
- Strike Walls: https://www.luxalgo.com/library/concept/strike-walls/
- 0DTE Flow Effects: https://www.luxalgo.com/library/concept/0dte-flow-effects/
- Risk Reversals: https://www.luxalgo.com/library/concept/risk-reversals/

---

Source: https://www.luxalgo.com/library/concept/vix/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/