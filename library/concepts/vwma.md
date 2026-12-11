# VWMA

Also known as: volume-weighted MA.
A Trend reference entry (Moving-average lineage) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What is a VWMA?

A VWMA (volume-weighted moving average) is a rolling average in which each bar's price is weighted by that bar's volume: over the last N bars, the sum of price times volume divided by the sum of volume. Bars that traded heavily pull the average toward their price; bars that drifted on thin volume barely move it. When volume is evenly spread, the VWMA converges on the plain [SMA](https://www.luxalgo.com/library/concept/sma/) of the same length.

The point is to let participation, not just time, define the average price. The most common read compares the VWMA with a same-length SMA: a VWMA above the SMA says the window's heavier volume traded at higher prices, while a VWMA below says volume concentrated at lower prices. It is distinct from [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/), which accumulates from a fixed anchor rather than rolling a window. Volume weighting describes where business was done; it does not by itself guarantee follow-through.

The spread between the VWMA and its SMA twin is informative enough that tools formalize it: tkarolak's VWMA/SMA Delta study treats unusual gaps between the two as statistical anomalies worth flagging, and variants push the same weighting into other structures, from RezzaHmt's volume-weighted EMA to AlgoAlpha's volume-weighted median. The family shares one premise: an average that ignores participation treats a ten-times-volume climax bar and a lunchtime drift bar as equals, and for questions about conviction that is the wrong arithmetic.

The construction also has quirks worth knowing before trusting it. A single enormous bar dominates the average for exactly N bars and then falls out of the window, so the VWMA can lurch on quiet days purely because an old climax expired. On markets without true traded size, such as spot forex, the weights are tick counts rather than business done. And volume weighting does nothing about lag: the VWMA turns roughly as late as an SMA, so it refines what the average says about participation, not when it says it.

## How to calculate a VWMA

The VWMA is a rolling volume-weighted mean. For a lookback of N bars:

1. Choose the lookback N and a price source (close is standard).
2. For each of the last N bars, multiply the bar's price by the bar's volume.
3. Sum those products and divide by the total volume over the same N bars, then roll the window forward each bar.
4. For interpretation, plot a same-length SMA beside it: the gap between the two shows how much volume is skewing the average, and in which direction.

## How it's calculated

A moving average that weights each bar's price by its volume, so heavily traded bars pull the average more than quiet ones.

```
VWMA_t = Σ (P_(t-i) × V_(t-i)) / Σ V_(t-i), both sums over i = 0 to n - 1

  VWMA_t: volume-weighted moving average at bar t
  P_(t-i): price of bar t - i, typically the close
  V_(t-i): volume of bar t - i
  n: lookback length (commonly 20)
  i: bar offset within the window, 0 for the current bar
  t: bar index
```

If volume is equal on every bar in the window, VWMA equals the SMA of the same length.

It is a rolling window, unlike VWAP, which is a cumulative average from a fixed anchor.

On instruments without true volume (spot forex, many indices) the weights are tick volume.

## How traders use it

- As a volume-confirmation spread: the VWMA/SMA gap gauges whether the current move is volume-backed, widening when heavy bars lead the move and closing when it runs on thin participation.
- In [crossover logic](https://www.luxalgo.com/library/concept/moving-average-crossovers/), with price/VWMA or VWMA/SMA pairs serving as a volume-aware alternative to standard MA crosses.
- As a trend filter with participation baked in: holding above a rising VWMA means price trades above the average price at which recent volume changed hands.
- To vet breakouts: a VWMA accelerating with the move supports the case that [volume backed the breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/), while a flat VWMA warns the push was thin.
- As participation-aware dynamic support: pullbacks that hold at a rising VWMA are holding above the price where recent business concentrated, a volume-weighted version of the [dynamic S/R via MA](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) read.

## VWMA vs related averages

- **Session VWAP** (https://www.luxalgo.com/library/concept/session-vwap/): VWAP accumulates price times volume from a fixed anchor, usually the session open, and resets there; it is the average price paid since the anchor. A VWMA rolls a fixed window continuously and never resets.
- **SMA** (https://www.luxalgo.com/library/concept/sma/): The SMA weights every bar equally regardless of activity. The VWMA deviates from it exactly when volume is lopsided, which is why the spread between the two is itself used as a signal.
- **Elastic Volume-weighted MA** (https://www.luxalgo.com/library/concept/elastic-volume-weighted-ma/): The eVWMA drops the fixed window and updates in proportion to each bar's share of a chosen total volume, behaving like an EMA whose speed is set by volume. Same goal as the VWMA, different machinery.

## FAQ

### What is the difference between VWMA and VWAP?

Anchoring. VWAP starts at a fixed anchor (session open, week open, or a chosen event) and accumulates volume-weighted price from that point, resetting at the next anchor. A VWMA has no anchor: it rolls a fixed N-bar window at every bar. VWAP is a benchmark for the period since the anchor; a VWMA is a smoother that stays responsive indefinitely.

### Is a VWMA better than an SMA?

Neither is strictly better. With evenly distributed volume they are nearly identical; the VWMA only adds information when volume skews toward certain bars. Many users plot both and treat the divergence between them as the actual signal, reading a rising gap as volume conviction behind the move. As with any average, the choice should be tested rather than assumed.

### Does VWMA work on forex or other markets without real volume?

With caveats. Spot forex and CFD feeds typically report tick volume, the count of price updates, rather than traded size, so a VWMA there weights bars by activity rather than actual business done. Tick volume is often treated as a rough proxy, but it is a proxy. On markets that report traded size, such as equities, futures, and crypto exchanges, the volume input reflects actual business done on that venue.

### What length should I use for a VWMA?

The most common default is 20 periods, and the honest answer is that the length matters less than consistency with whatever it is compared against: the spread read requires the SMA twin to share the same window. Shorter windows make the volume weighting more reactive to single bars; longer windows dilute it. Test on the market and timeframe you trade rather than importing a default.

### Why does a VWMA sometimes jump on a quiet bar?

Because a heavy old bar just left the window. A climax bar dominates the weighted average for exactly N bars, and when it rolls out, the average snaps toward the prices of the remaining bars even if nothing new happened. It is an artifact of the hard window cutoff; exponential and elastic volume-weighted variants exist largely to avoid it.

### Can the VWMA be used as support and resistance?

Loosely, the way any moving average can: in a trend, pullbacks often stall near a rising VWMA, and the volume weighting adds a rationale, since the line tracks where recent business actually concentrated. But it remains a derived line, not a level the market negotiated. Treat holds and losses of it as evidence about participation, and let structure define actual risk points.

## Related concepts

- SMA: https://www.luxalgo.com/library/concept/sma/
- EMA: https://www.luxalgo.com/library/concept/ema/
- Adaptive-lookback MA: https://www.luxalgo.com/library/concept/adaptive-lookback-ma/
- MA Envelope: https://www.luxalgo.com/library/concept/ma-envelope/
- SWMA: https://www.luxalgo.com/library/concept/swma/
- RMA: https://www.luxalgo.com/library/concept/rma/
- HMA: https://www.luxalgo.com/library/concept/hma/
- KAMA: https://www.luxalgo.com/library/concept/kama/
- JMA: https://www.luxalgo.com/library/concept/jma/
- ZLEMA: https://www.luxalgo.com/library/concept/zlema/

---

Source: https://www.luxalgo.com/library/concept/vwma/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/