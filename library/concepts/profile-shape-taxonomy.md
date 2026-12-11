# Profile Shape Taxonomy

A Volume & Order Flow concept (Volume profile) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is profile shape taxonomy?

Profile shape taxonomy is the practice of classifying a session's [volume profile](https://www.luxalgo.com/library/concept/volume-profile/) or [TPO profile](https://www.luxalgo.com/library/concept/tpo-profile/) by its overall silhouette, and reading each shape as a distinct auction story. The classic labels come from Market Profile practice: the D-shaped day (a symmetric bell, balance), the P-shaped day (fat top, thin bottom, short covering or initiative buying that then found acceptance high), the b-shaped day (fat bottom, thin top, long liquidation that stabilized low), and the double-distribution day (two separate fat regions joined by a thin neck, an auction that migrated from one accepted area to another).

The taxonomy exists because the auction framework says shape encodes behavior. Where the profile is fat, price spent time and attracted two-sided trade, meaning the market accepted those prices as fair value. Where it is thin, price moved quickly and was rejected. A day's silhouette therefore summarizes who was active, whether the session balanced or trended, and where acceptance ended up, information that a bar chart shows only diffusely. The letters are just mnemonic: profiles are conventionally drawn with volume horizontal, so a bell looks like a D, top-heavy looks like a P, and bottom-heavy looks like a lowercase b.

Traders care because the shape at the close feeds the next session's plan. A D-day suggests continued balance and range trading around its [value area](https://www.luxalgo.com/library/concept/value-area/); P and b days often mark one-sided inventory adjustments whose thin tails are vulnerable to revisit; a double-distribution day leaves a thin neck of [single prints](https://www.luxalgo.com/library/concept/single-prints/) that frequently acts as a reference on retest. The usual caveats apply: shapes are only clean in hindsight, intraday classification changes as the profile builds, and no shape binds tomorrow's auction to any script.

## How to classify a session's profile shape

Classification is a matter of where the fat and thin regions sit once the session is reasonably mature.

1. Build the session profile and locate its widest region, the acceptance zone around the point of control.
2. One symmetric bulge in the middle with tapering tails is a D-shape: a balanced, rotational session.
3. A bulge in the upper portion with a thin lower tail is a P-shape: a fast drive up off the lows that then found acceptance high, commonly associated with short covering in downtrends.
4. A bulge in the lower portion with a thin upper tail is a b-shape: liquidation early, acceptance low, the mirror case.
5. Two distinct bulges separated by a thin band of single prints is a double distribution: the auction traded one balance, re-priced quickly, and built a second balance at new levels.
6. Classify tentatively before midday and firmly only late in the session, since an early P regularly grows into a D as rotations fill in.

## How traders use it

- Framing the next open: yesterday's shape sets expectations, with balance days favoring responsive trading at the edges and trend or double-distribution days favoring continuation checks, a read that pairs naturally with the [80 percent rule](https://www.luxalgo.com/library/concept/80-percent-rule/) around value areas.
- Trading the thin zones: the necks of double distributions and the tails of P and b days mark rejected prices, and revisits into them tend to move fast, so traders treat them as low-friction zones rather than support.
- Diagnosing inventory: P-days in a downtrend are often read as short covering rather than fresh buying, a warning against assuming a durable low; b-days in an uptrend carry the mirrored caution.
- Tracking transition: a sequence of shapes, such as balance days stacking against a prior trend, helps judge whether the market is building [balance versus imbalance](https://www.luxalgo.com/library/concept/balance-vs-imbalance/) and preparing to re-price.
- Keeping it honest: shape reads are context, not signals. Similar silhouettes arise from different flows, and classification error near the close of a choppy session is common.

## Profile shapes vs neighboring frameworks

- **Day type taxonomy** (https://www.luxalgo.com/library/concept/day-type-taxonomy/): Day types (trend day, normal day, neutral day, and so on) classify sessions by how the range developed relative to the initial balance. Profile shapes classify the finished distribution of volume or time. The two overlap heavily but are read from different evidence.
- **Open types** (https://www.luxalgo.com/library/concept/open-types/): Open types classify the first minutes of the auction and hint at what shape may develop. The profile shape is the end-of-day verdict on how that opening conviction actually resolved.
- **Poor highs and lows** (https://www.luxalgo.com/library/concept/poor-high-poor-low/): Poor extremes are a feature of a profile's edge, a flat unfinished-looking end, while the shape taxonomy describes the whole silhouette. A single profile can be, for example, a b-day with a poor low.

## FAQ

### Do profile shapes work with volume profiles or only TPO charts?

Both. The taxonomy originated in TPO-based Market Profile work, but volume profiles usually produce very similar silhouettes, and most modern platforms apply the labels to either.

### What does a P-shaped day usually mean?

Acceptance formed high after a thin lower tail. In a downtrend it is classically read as short covering, which cautions against assuming new initiative buying; in an uptrend it can simply be continuation finding value higher.

### How reliable is the double-distribution neck as a level?

It is a well-followed reference: the thin neck marks rejected prices, and retests often either hold it or slice through quickly. Treat it as a zone to watch for reaction, not a barrier.

### Can I classify the shape during the session?

Only provisionally. Profiles mutate as rotations fill in, and an early P or b frequently matures into a D. Most practitioners firm up the label in the final hours or at the close.

## Implementations in the Library

- Profile Shape Taxonomy (LuxAlgo): https://www.luxalgo.com/library/indicator/profile-shape-taxonomy/

## Related concepts

- Volume Profile: https://www.luxalgo.com/library/concept/volume-profile/
- High/low-volume Nodes: https://www.luxalgo.com/library/concept/high-low-volume-nodes/
- Delta Profile: https://www.luxalgo.com/library/concept/delta-profile/
- Point of Control: https://www.luxalgo.com/library/concept/point-of-control/
- Value Area: https://www.luxalgo.com/library/concept/value-area/
- Naked POC: https://www.luxalgo.com/library/concept/naked-poc/

---

Source: https://www.luxalgo.com/library/concept/profile-shape-taxonomy/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/