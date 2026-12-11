# Low-resistance vs High-resistance Liquidity Runs

A Smart Money Concepts / ICT concept (Liquidity concepts) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What are low-resistance and high-resistance liquidity runs?

Low-resistance and high-resistance liquidity runs describe how easily price travels toward a pool of resting orders. The vocabulary comes from Inner Circle Trader (ICT) teaching. A low-resistance liquidity run moves through territory with little opposing interest: the intervening highs or lows have already been swept, imbalances point the same way, and price tends to travel fast and directly toward its target [liquidity pool](https://www.luxalgo.com/library/concept/liquidity-pool/). A high-resistance liquidity run must grind through fresh, unswept swing points and opposing levels, so it tends to be slow, overlapping, and prone to deep retracements.

The distinction exists because not all distance on a chart is equal. Two targets can be the same number of points away while one sits behind a stack of untested swings and the other behind nothing but already-cleared structure. Framing markets as moving between pools of [buy-side](https://www.luxalgo.com/library/concept/buy-side-liquidity/) and [sell-side liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/), the idea is that engineered runs prefer the path where stops and pending orders provide fuel and little else stands in the way.

Traders care because the classification shapes trade selection and management. A trade pointed down a low-resistance path can justify a fuller position and a patient hold toward the draw on liquidity. The same setup pointed into high-resistance conditions argues for reduced size, quicker profit-taking, or skipping the trade. As with all such classifications it is a judgment made in advance, and price sometimes treats supposedly clear paths as anything but.

## How to classify a liquidity run on a chart

The classification is about what lies between current price and the target pool, so map that corridor explicitly.

1. Define the target: an obvious pool such as [equal highs or lows](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/), a prior session extreme, or an old swing point.
2. Inventory the corridor between price and the target: unswept swing highs and lows, untested prior levels, and opposing imbalances all count as resistance to the run.
3. Check what has already been cleared: swings that were recently swept, and [fair value gaps](https://www.luxalgo.com/library/concept/fair-value-gap/) aligned with the direction of travel, mark low-resistance territory.
4. Observe delivery once the move starts: [displacement](https://www.luxalgo.com/library/concept/displacement/) with shallow pullbacks is consistent with a low-resistance run, while overlapping candles and repeated deep retracements indicate the market is meeting resistance.
5. Reclassify as conditions change, since a low-resistance run ends where fresh opposing structure begins, often at the target pool itself.

## How traders use it

- As a target-selection tool: traders prefer targets reachable through cleared territory, reasoning that a pool behind many intact swings may never be reached on this attempt.
- As a holding-time guide: low-resistance runs are candidates for holding runners toward the terminal pool, while high-resistance conditions argue for taking profit at the first opposing structure.
- As a filter on countertrend ideas: fading a move that still has a low-resistance path to obvious liquidity below or above is fighting the most probable draw, so many traders stand aside until the pool is taken.
- As an execution honesty check: if a trade planned as a low-resistance run starts printing slow, overlapping candles, the premise is failing, which is information worth acting on before the stop is hit. The limitation is that the classification is partly subjective and is only as good as the trader's inventory of intervening structure.

## Liquidity run resistance vs adjacent liquidity concepts

- **Draw on liquidity** (https://www.luxalgo.com/library/concept/draw-on-liquidity/): The draw on liquidity names where price is likely headed; the resistance classification describes how easily it can get there. A strong draw behind a high-resistance corridor is a slower, messier trade than the same draw down a cleared path.
- **Liquidity sweep** (https://www.luxalgo.com/library/concept/liquidity-sweep/): A liquidity sweep is the discrete event of taking a pool. A liquidity run is the journey toward it, and each sweep along the way converts remaining resistance into cleared, lower-resistance territory.
- **Inducement** (https://www.luxalgo.com/library/concept/inducement/): Inducement is engineered liquidity created to fuel a move. Fresh inducement being built and then swept is one mechanism by which a previously high-resistance corridor becomes a low-resistance one.

## FAQ

### What makes a liquidity run low resistance?

The corridor to the target contains little intact opposing structure: intervening swings have been swept, imbalances align with the direction of travel, and the main untouched feature is the target pool itself.

### Are high-resistance runs untradeable?

No, but they warrant different handling: smaller size, nearer targets at the first opposing structure, and tolerance for deeper pullbacks. Many traders simply prefer to wait until the resistance has been cleared.

### Who coined the low-resistance liquidity run terminology?

The phrasing is associated with Inner Circle Trader (ICT) teaching, where it describes conditions favoring fast, one-sided delivery toward a liquidity target. The underlying idea, that cleared territory offers less opposition, predates the vocabulary.

### Can a run change classification mid-move?

Yes. News, fresh structure forming against the move, or the target pool being absorbed rather than swept can turn a clear path into a contested one, which is why the classification should be revisited as the move develops.

## Implementations in the Library

- Low-resistance vs High-resistance Liquidity Runs (LuxAlgo): https://www.luxalgo.com/library/indicator/low-resistance-vs-high-resistance-liquidity-runs/

## Related concepts

- Liquidity Sweep: https://www.luxalgo.com/library/concept/liquidity-sweep/
- Liquidity Pool: https://www.luxalgo.com/library/concept/liquidity-pool/
- Session Liquidity: https://www.luxalgo.com/library/concept/session-liquidity/
- Buy-side Liquidity: https://www.luxalgo.com/library/concept/buy-side-liquidity/
- Sell-side Liquidity: https://www.luxalgo.com/library/concept/sell-side-liquidity/
- Inducement: https://www.luxalgo.com/library/concept/inducement/
- Equal Highs/lows As Liquidity: https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/
- Trendline Liquidity: https://www.luxalgo.com/library/concept/trendline-liquidity/
- Judas Swing: https://www.luxalgo.com/library/concept/judas-swing/
- Draw on Liquidity: https://www.luxalgo.com/library/concept/draw-on-liquidity/

---

Source: https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/