# Anchored VWAP

A Volume & Order Flow concept (VWAP family) in the LuxAlgo Library, with 2 indicator implementations, each one ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is Anchored VWAP?

Anchored VWAP (AVWAP) is a volume-weighted average price whose calculation starts at a bar you choose rather than at an automatic boundary such as the [session open](https://www.luxalgo.com/library/concept/session-vwap/). From the anchor forward, each bar's typical price is multiplied by its volume, accumulated, and divided by cumulative volume, so the line approximates the average price paid per unit traded since that event. Popular anchors include major [swing highs and lows](https://www.luxalgo.com/library/concept/swing-high-low/), earnings gaps, IPO opening prints, breakout bars, and high-volume news candles. The idea descends from Paul Levine's mid-1990s MIDAS studies, which projected volume-weighted average price curves from trader-chosen anchor points.

Reading the line is a positioning exercise. When price trades above a rising AVWAP taken from a significant low, the average participant since that low is in profit, which tends to make dip-buying self-reinforcing; below a falling one, average holders since the anchor are underwater. Because the line represents real average cost rather than a pattern, traders treat it as a [level in its own right](https://www.luxalgo.com/library/concept/anchored-vwap-as-level/), expecting reactions where profitable or trapped inventory reconsiders.

It matters because it converts VWAP from a calendar benchmark into an event benchmark: the question shifts from "what is the average price since the open?" to "what has the average participant paid since the event that mattered?". Still, the line is an average, not a wall. Price cuts through anchored VWAPs regularly, so touches are places to evaluate a trade, and the anchor choice itself is a discretionary call two traders will make differently.

## How to calculate Anchored VWAP

The arithmetic is ordinary VWAP; the judgment is all in the anchor.

1. Pick the anchor bar: a swing high or low, an earnings or news gap, an IPO's first bar, or the start of a high-volume move. The anchor should mark an event that plausibly reset positioning.
2. From the anchor forward, accumulate typical price (commonly (high + low + close) / 3, sometimes just the close) multiplied by volume, and separately accumulate volume.
3. Divide the running price-volume sum by the running volume sum on every bar and plot the result. The line begins at the anchor and extends right indefinitely.
4. Read slope and side: price holding above a rising line is constructive since the event. Note that old anchors move sluggishly, because each new bar is a small fraction of the accumulated volume.

## How it's calculated

The volume-weighted average price of all trading since a user-chosen anchor bar, updated cumulatively with each new bar.

```
AVWAP_t = Σ (TP_i × V_i) / Σ V_i, both sums over i = a to t
TP_i = (H_i + L_i + C_i) / 3

  AVWAP_t: anchored VWAP at bar t
  a: anchor bar, chosen at an event such as a session or year open, a swing high or low, earnings, or an IPO
  t: current bar
  i: bar index running from a to t
  TP_i: typical price of bar i
  H_i: high of bar i
  L_i: low of bar i
  C_i: close of bar i
  V_i: volume of bar i
```

Session VWAP is the special case anchored at the session open.

Close or the average of open, high, low, and close are common source alternatives to typical price.

The sums never reset on a schedule; moving the anchor is the only way to restart the line.

## How traders use it

- As event-based support and resistance: a [pullback](https://www.luxalgo.com/library/concept/pullback/) to an AVWAP taken from a breakout bar or a major low gives a defined area to trade against, with invalidation if price accepts beyond the line.
- As a trend-health gauge: an uptrend that keeps closing above the AVWAP anchored at its origin is retaining its average buyer; losing that line warns that the move's sponsorship is eroding.
- As confluence mapping: anchoring from both the last major high and the last major low brackets price between two cost bases, and places where several anchors converge with other [S/R zones](https://www.luxalgo.com/library/concept/s-r-zone/) are typically given more weight than any single line.
- As a bias frame around scheduled events: an AVWAP from an earnings bar shows whether the average post-earnings participant is in profit, which frames continuation versus fade scenarios in the weeks after the report.

## Anchored VWAP vs other VWAP variants

- **Session VWAP** (https://www.luxalgo.com/library/concept/session-vwap/): Session VWAP anchors automatically at every session open and ends at the close. Anchored VWAP starts wherever you decide and runs indefinitely, so it answers event-specific questions a session reset cannot.
- **Rolling VWAP** (https://www.luxalgo.com/library/concept/rolling-vwap/): Rolling VWAP volume-weights a fixed sliding window of recent bars, dropping old data as it advances. An anchored VWAP never drops data; every bar since the anchor keeps its weight in the average.
- **Periodic VWAPs** (https://www.luxalgo.com/library/concept/periodic-vwaps/): Periodic VWAPs re-anchor mechanically at calendar boundaries such as the week, month, quarter, or year. Anchored VWAP trades that regularity for judgment: the anchor is an event you consider significant, not a date.
- **VWMA** (https://www.luxalgo.com/library/concept/vwma/): A volume-weighted moving average weights only the last N bars and slides forward like any moving average. Anchored VWAP is cumulative from a fixed point, so as the moving window leaves the anchor behind, the two can separate widely.

## FAQ

### Where should you anchor a VWAP?

Anywhere positioning plausibly reset: major swing highs and lows, earnings or guidance gaps, IPO day, the bar that broke a large range, or a high-volume news candle. There is no single correct anchor. The test is whether enough volume changed hands around the event for its average price to matter to current holders.

### Is anchored VWAP support or resistance?

It can act as either, from whichever side price approaches, because it marks the average cost of everyone who traded since the anchor. Reactions there are common but never guaranteed; a line that held three times can still fail on the fourth. Most traders require price behavior at the line, not the touch alone, before acting.

### How is anchored VWAP different from a moving average?

A moving average weights the last N bars and forgets everything older; anchored VWAP includes every bar since the anchor and weights each by volume. An AVWAP therefore stabilizes as volume accumulates, while an MA keeps chasing recent price. The AVWAP also carries a specific meaning, average cost since an event, that a moving average lacks.

### Does it matter whether typical price or the close is used?

Slightly. (High + low + close) / 3 is the common convention and captures intrabar range; using the close weights only settlement prices. On liquid intraday charts the difference is usually small, but on wide-range daily bars the two versions can separate visibly. Consistency across your charts matters more than the specific choice.

### Can you put bands around an anchored VWAP?

Yes. Deviation or percentage [VWAP bands](https://www.luxalgo.com/library/concept/vwap-bands/) can be computed from any anchor, measuring how far price has dispersed around the anchored line since the event. They are read the same way as session bands: outer rings mark statistically stretched prices relative to the post-event average, useful for framing extension and reversion.

## Implementations in the Library

- VWAP Bands - Event Based (LuxAlgo): https://www.luxalgo.com/library/indicator/vwap-bands-event-based/
- Anchored VWAP (LuxAlgo, the standard build of the classic formula): https://www.luxalgo.com/library/indicator/anchored-vwap/

## Related concepts

- VWAP Bands: https://www.luxalgo.com/library/concept/vwap-bands/
- Session VWAP: https://www.luxalgo.com/library/concept/session-vwap/
- Periodic VWAPs: https://www.luxalgo.com/library/concept/periodic-vwaps/
- Rolling VWAP: https://www.luxalgo.com/library/concept/rolling-vwap/
- VWAP Mean-reversion vs Trend Regimes: https://www.luxalgo.com/library/concept/vwap-mean-reversion-vs-trend-regimes/
- VWAP Pinch: https://www.luxalgo.com/library/concept/vwap-pinch/
- Midpoint/half-back of Session: https://www.luxalgo.com/library/concept/midpoint-half-back-of-session/

---

Source: https://www.luxalgo.com/library/concept/anchored-vwap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/