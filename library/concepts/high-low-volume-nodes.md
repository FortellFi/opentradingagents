# High/low-volume Nodes

Also known as: HVN, LVN, volume shelf, volume gap/void.
A Volume & Order Flow concept (Volume profile) in the LuxAlgo Library, with 11 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are High/low-volume Nodes?

High-volume nodes (HVNs) and low-volume nodes (LVNs) are the peaks and troughs of a [volume profile](https://www.luxalgo.com/library/concept/volume-profile/), the histogram of volume traded at each price over a chosen range. An HVN is a price area where trade was unusually heavy: the market spent time there and both sides accepted doing business, which is why HVNs are also called volume shelves. An LVN is the opposite, a thin strip where little volume printed, usually because price moved through quickly as the market rejected those prices; traders call these volume gaps or voids.

The standard reading is acceptance versus rejection. HVNs act sticky: when price returns to one it tends to slow, chop, and rotate, because many participants hold positions and reference points there. LVNs act like air pockets: price tends to traverse them fast, and the edges of value frequently sit at them. That makes nodes a way to draw a support and resistance skeleton from actual participation rather than from swing points alone. These are tendencies, not rules; a node describes where volume was, and fresh flows can accept a price the market previously rejected.

## How to identify high- and low-volume nodes

Nodes fall out of any volume-at-price histogram once you decide what range it should cover.

1. Build a volume profile over a defined window: a session, a swing, a multi-day composite, or the visible range. The window choice matters, because a level that is an LVN inside one range can be an HVN inside a larger one.
2. Mark the local maxima of the histogram as HVNs. The tallest is the [point of control](https://www.luxalgo.com/library/concept/point-of-control/), and a wide plateau of heavy volume counts as one shelf rather than several separate peaks.
3. Mark the pronounced valleys as LVNs, especially thin strips separating two distinct distributions; these often line up with fast moves, gaps, or the edges of the [value area](https://www.luxalgo.com/library/concept/value-area/).
4. Sanity-check sensitivity: row size (price bin width) and the profile period change what registers as a node, so favor nodes that persist across a couple of reasonable settings.

## How traders use it

- As pre-drawn decision levels: HVN edges and LVN strips give objective places to expect a reaction or an acceleration before price arrives, complementing swing-based support and resistance.
- For trade location: entries near an LVN boundary keep risk tight, since thin zones tend to resolve quickly in one direction or the other, while entries in the middle of an HVN accept chop by construction.
- For targets: once price leaves one distribution, the next HVN is a common objective, on the logic that heavy prior participation slows movement, while intervening LVNs are expected to trade fast.
- For regime reads: rotation between two HVNs signals balance, and volume steadily building inside a former LVN signals acceptance where there was rejection, an early hint that the map is being redrawn.

## High/low-volume nodes vs related profile concepts

- **Point of Control** (https://www.luxalgo.com/library/concept/point-of-control/): The POC is the single price with the most volume in a profile, the tallest HVN; node analysis looks at the whole topography of peaks and valleys around it.
- **Value Area** (https://www.luxalgo.com/library/concept/value-area/): The value area is the band containing a set share of the profile's volume (commonly around 70%); HVNs and LVNs are local features that can sit inside or outside it, and LVNs often mark its edges.
- **Single Prints** (https://www.luxalgo.com/library/concept/single-prints/): Single prints are the TPO-profile cousin of an LVN: prices touched in only one time bracket. Both mark rejection, but singles measure time at price while LVNs measure volume at price.

## FAQ

### What is the difference between an HVN and an LVN?

An HVN is a peak in the volume profile, a price area where heavy two-sided trade signaled acceptance; an LVN is a valley where little volume traded, usually the footprint of a fast one-sided move. Price tends to rotate around HVNs and move quickly through LVNs, though neither behavior is guaranteed.

### Do low-volume nodes act as support or resistance?

Sometimes, and often sharply, because little established business exists inside them to slow price down: a touch either rejects quickly or slices through quickly. That binary character makes LVNs better as decision zones with clear invalidation than as levels you assume will hold on every test.

### What settings affect which nodes you see?

Three main ones: the profile window (session, composite, visible range), the row size or bin width, and whether the profile counts volume or time (TPO). Coarser bins merge nearby peaks, and short windows surface local nodes that vanish inside composites. Nodes that survive several reasonable settings deserve the most weight.

## Implementations in the Library

- Peak Activity Range (LuxAlgo): https://www.luxalgo.com/library/indicator/peak-activity-range/
- Liquidity Sentiment Profile (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-sentiment-profile/
- Volume Profile Matrix (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-profile-matrix/
- Volume Grid Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-grid-heatmap/
- Volumetric Regression Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volumetric-regression-heatmap/
- Liquidity Levels/Voids (VP) (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-levels-voids-vp/
- Initial Balance Volume Deficit (LuxAlgo): https://www.luxalgo.com/library/indicator/initial-balance-volume-deficit/
- Volume Anchored Price Map (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-anchored-price-map/
- Volume Zones Internal Visualizer (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-zones-internal-visualizer/
- Liquidity Sentiment Profile (Auto-Anchored) (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-sentiment-profile-auto-anchored/
- Volume Profile with Node Detection (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-profile-with-node-detection/

## Related concepts

- Volume Profile: https://www.luxalgo.com/library/concept/volume-profile/
- Delta Profile: https://www.luxalgo.com/library/concept/delta-profile/
- Point of Control: https://www.luxalgo.com/library/concept/point-of-control/
- Value Area: https://www.luxalgo.com/library/concept/value-area/
- Naked POC: https://www.luxalgo.com/library/concept/naked-poc/
- Profile Shape Taxonomy: https://www.luxalgo.com/library/concept/profile-shape-taxonomy/

---

Source: https://www.luxalgo.com/library/concept/high-low-volume-nodes/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/