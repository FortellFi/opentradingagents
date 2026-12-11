# Resting Liquidity / Liquidity Heatmap

A Volume & Order Flow concept (Order-flow & microstructure) in the LuxAlgo Library, with 5 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are Resting Liquidity and Liquidity Heatmaps?

Resting liquidity is every order parked in the market rather than chasing it: passive limit orders sitting in the order book waiting for price to come to them, plus the stop orders clustered beyond obvious highs and lows that fire as market orders when touched. A liquidity heatmap visualizes the first kind. It samples the visible [depth of market](https://www.luxalgo.com/library/concept/dom/) at regular intervals and colors each price level by the size of the orders resting there, so a large, persistent wall appears as a bright horizontal band that price can be watched approaching, consuming, or rejecting.

The caveats are structural. A heatmap shows only displayed limit orders on the venue it samples; orders can be modified or pulled the moment price gets close (spoofing is the adversarial version of this), and stop orders never appear in the book at all, which is why stop-driven [liquidity pools](https://www.luxalgo.com/library/concept/liquidity-pool/) are inferred from structure rather than observed. Read a heatmap as a map of advertised interest, not a promise of what will still be there when price arrives.

Construction explains the picture: the tool snapshots the order book on a schedule and lays the snapshots side by side, producing a price-by-time matrix whose color encodes resting size. Persistence becomes readable at a glance, walls that sit through hours of trading versus placements that flicker in and out as price approaches, and consumed bands leave a visible record of where passive interest actually filled. Where raw depth data is unavailable, chart-side approximations such as LuxAlgo's Liquidity Heatmap LTF infer likely resting-interest zones from traded volume and price behavior instead, an honest estimate rather than a book display, and bubble-style hybrids overlay trade-size markers on the same canvas.

In leveraged markets a second map matters: liquidation heatmaps estimate where forced exits would trigger, projecting likely liquidation prices from open interest and price history, which is what LuxAlgo's Crypto Liquidation Heatmap approximates. The two maps describe opposite mechanics, passive orders waiting to absorb versus forced orders waiting to detonate, and price is routinely drawn toward both, for the unglamorous reason that size can only be executed where liquidity exists. Hidden depth cuts both ways: iceberg orders understate real interest on the display, while spoofed size overstates it, so behavior on approach outranks brightness on the screen.

## How to read a liquidity heatmap

The display is dense but the reading protocol is short: know the source, grade the persistence, watch the interaction.

1. Confirm the data source first: genuine depth snapshots from a venue, an aggregate across venues, or a chart-based estimate; each earns a different level of trust.
2. Orient the axes: price vertically, time horizontally, color intensity encoding the resting size at each level in each snapshot.
3. Grade bands by persistence: walls that survive many snapshots and multiple approaches carry weight; size that appears only when price is far away and vanishes on approach is advertising, not intent.
4. Watch the interaction when price arrives: absorption (price stalls while the band drains), pull (the band vanishes before touch), or rejection (price turns at the band) each tell a different story.
5. Add the invisible layer mentally: stop pools beyond swing extremes and equal highs or lows never show on the display, so the visible map is always half the picture.

## How traders use it

- As context for levels: a thick band of resting orders lining up with a technical level adds weight to it, and watching whether the wall absorbs the approach or quietly disappears says more than the level alone.
- For execution decisions: some traders fade price into heavy visible liquidity expecting the wall to slow the move, while others wait for a wall to be eaten through before joining a breakout, on the logic that consumed supply clears the path.
- In crypto, heatmaps are often read alongside [liquidation clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/): the visible book shows where passive orders wait, while liquidation maps estimate where forced market orders would trigger.
- Cross-referenced with traded history: heat bands mark advertised intent while [high and low volume nodes](https://www.luxalgo.com/library/concept/high-low-volume-nodes/) mark where business actually occurred, and levels where both agree, advertised interest sitting on proven acceptance, rank highest.
- For breakout quality control: a wall genuinely consumed with [expanding volume at the break](https://www.luxalgo.com/library/concept/volume-at-breakout/) reads as cleared supply, while a wall that was pulled rather than filled leaves a vacuum where the breakout's support should have been.

## Liquidity heatmaps vs related order-flow views

- **Volume Profile** (https://www.luxalgo.com/library/concept/volume-profile/): A volume profile aggregates what already traded at each price; a heatmap displays what is currently offered there. Past acceptance versus advertised intent: the profile cannot be faked but is backward-looking, the heatmap is forward-looking but can be withdrawn or spoofed.
- **DOM** (https://www.luxalgo.com/library/concept/dom/): The depth-of-market ladder is the live order book at one instant; the heatmap is the same information given a memory, snapshots laid across time so persistence and pulling behavior become visible. The DOM answers what is there now, the heatmap answers what has been there and for how long.
- **Liquidation Clusters** (https://www.luxalgo.com/library/concept/liquidation-clusters/): Heatmap bands are passive limit orders waiting to absorb price; liquidation bands are estimates of forced market orders waiting to accelerate it. Opposite mechanics under one word: resting liquidity dampens the move that reaches it, liquidation liquidity feeds it.

## FAQ

### Does a liquidity heatmap show stop-loss orders?

No. Stop orders are held by brokers or trigger engines and are not part of the visible order book, so no heatmap can display them. Heatmaps show resting limit orders only. Stop clusters are inferred indirectly, usually assumed to sit beyond swing highs and lows, equal highs, and other reference points where protective orders naturally collect.

### Can the liquidity on a heatmap disappear before price reaches it?

Yes, and it frequently does. Limit orders can be canceled or moved at any time, and some large orders are placed with no intention of being filled. That is why persistent walls that survive multiple approaches are given more weight than liquidity that flickers in and out as price gets near.

### Where does liquidity heatmap data come from?

From order-book depth feeds: a tool subscribes to a venue's book, snapshots the resting sizes on a schedule, and renders the history as color. Coverage is the fine print, a single-exchange map misses everything resting elsewhere, aggregated maps blend venues with different participants, and chart-based variants estimate resting zones from traded volume when no book feed exists. Knowing which kind you are reading is prerequisite to trusting it.

### What is spoofing and how does it distort the picture?

Spoofing is placing visible size with the intent to cancel before execution, manufacturing the appearance of interest to nudge others. It is illegal in regulated futures and equities markets and still occurs; on unregulated venues it is routine. The distortion is direct, bright bands that were never real intent, and the defenses are behavioral: weight walls by persistence and by whether they refill after being tested, not by brightness alone.

### What are iceberg orders and how do they affect the map?

Icebergs display only a small tip of their true size, automatically replenishing as the visible portion fills. They invert the spoofing problem: the heatmap understates genuine interest instead of overstating fake interest. The tell is absorption without display, price repeatedly stalling at a level whose visible band looks modest while the tape prints size there. Volume-bubble overlays exist partly to catch exactly that mismatch.

### Do liquidity heatmaps work in stocks and forex?

With heavy qualifications. Equity liquidity is fragmented across exchanges and dark pools, so any single book understates reality; spot FX has no central book at all, only dealer and ECN slices. Centralized futures and major crypto venues are where the display means most, one book genuinely representing the market. Elsewhere, treat the heatmap as a sample of visible interest on one slice of a larger, partly invisible whole.

## Implementations in the Library

- Liquidity Heatmap LTF (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-heatmap-ltf/
- Volume Bubbles & Liquidity Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/volume-bubbles-liquidity-heatmap/
- Crypto Liquidation Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/crypto-liquidation-heatmap/
- Historical Liquidity Proximity Heatmap (LuxAlgo): https://www.luxalgo.com/library/indicator/historical-liquidity-proximity-heatmap/
- Liquidity Price Depth Chart (LuxAlgo): https://www.luxalgo.com/library/indicator/liquidity-price-depth-chart/

## Related concepts

- Volume Delta: https://www.luxalgo.com/library/concept/volume-delta/
- Cumulative Volume Delta: https://www.luxalgo.com/library/concept/cumulative-volume-delta/
- DOM: https://www.luxalgo.com/library/concept/dom/
- Delta Divergence: https://www.luxalgo.com/library/concept/delta-divergence/
- Footprint Concepts: https://www.luxalgo.com/library/concept/footprint-concepts/
- Bid/ask Imbalance: https://www.luxalgo.com/library/concept/bid-ask-imbalance/
- Absorption & Exhaustion: https://www.luxalgo.com/library/concept/absorption-and-exhaustion/
- Sweep Detection: https://www.luxalgo.com/library/concept/sweep-detection/
- Unfinished Business: https://www.luxalgo.com/library/concept/unfinished-business/
- Execution Algo Footprints: https://www.luxalgo.com/library/concept/execution-algo-footprints/

---

Source: https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/