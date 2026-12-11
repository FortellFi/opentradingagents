# Rolling VWAP

A Volume & Order Flow concept (VWAP family) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is a Rolling VWAP?

A rolling VWAP is a volume-weighted average price computed over a sliding window of fixed length, such as the last 24 hours, the last 7 days, or the last N bars: the sum of price times volume across the window divided by the sum of volume, recalculated as the window slides forward. Unlike a [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/) or [periodic VWAPs](https://www.luxalgo.com/library/concept/periodic-vwaps/), it has no anchor and never resets, so it carries a constant memory length instead of an expanding one, and there is no early-session stretch where a handful of bars whip the average around.

That design solves a specific problem: markets that never close. On 24/7 venues such as crypto there is no natural open to anchor to, so a rolling day or week of volume-weighted trade gives a continuous average-price proxy without an arbitrary reset time. The trade-off is interpretive. An anchored calculation means something specific, the average price paid since the anchor; a rolling window is just a smoother, and when its length is defined in bars it is computationally the same thing as a [VWMA](https://www.luxalgo.com/library/concept/vwma/). What you gain is continuity; what you lose is the auction story that gives [anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/) its logic.

Implementation details shape behavior more than they look. Time-defined windows sum price-times-volume over the trailing clock period regardless of bar count, which keeps the line's meaning stable across chart timeframes and is what separates the label from a plain VWMA; band construction wraps the line in envelopes scaled by the rolling deviation of price around it, the channel builds that grade stretch the way session-VWAP bands do intraday; and the constant memory produces the family's smoothest handoffs, no reset discontinuities, no young-average jumpiness, just a window whose oldest contents quietly age out each bar.

Usage settles into two patterns. On around-the-clock markets a one-day rolling VWAP is the de facto bias line, with weekly and monthly windows layered above it in ladders that substitute for the session and period structure clock-driven markets inherit for free; and inside automated systems the never-resetting line is the engineering choice, crosses and slope reads free of boundary artifacts. The reading grammar is familiar, side and slope for bias, band position for stretch, with the one standing caveat that the line describes recent consensus rather than anyone's cost basis, a distinction that matters exactly when the two stories disagree.

## How to identify a rolling VWAP

A sliding window, a weighted division, and a bands option: the window definition is the identity.

1. Fix the window in time, 24 hours, 7 days, or in bars, noting that time-defined windows keep their meaning across chart timeframes.
2. Sum price times volume across the trailing window, and separately sum the volume.
3. Divide the sums each bar as the window slides, the oldest contents aging out continuously with no resets.
4. Add bands if stretch grading is wanted: envelopes at multiples of the rolling deviation of price around the line.
5. Read it like the smoother it is: side and slope for bias, band position for stretch, with no auction anchor story attached.

## How it's calculated

The volume weighted average price of the last n bars, sliding forward one bar at a time instead of resetting each session.

```
TP_t = (H_t + L_t + C_t) / 3
RVWAP_t = Σ_{i=t-n+1..t} (TP_i × V_i) / Σ_{i=t-n+1..t} V_i

  TP_t: typical price of bar t
  H_t: high of bar t
  L_t: low of bar t
  C_t: close of bar t
  V_i: volume of bar i
  t: current bar index
  i: bar index inside the window, running from t - n + 1 to t
  n: window length in bars (no universal default; often sized to cover about one trading day)
  RVWAP_t: rolling volume weighted average price at bar t
```

Session VWAP anchors at the session open and resets; the rolling form replaces the anchor with a fixed lookback window.

Some implementations use close or (H + L + 2 × C) / 4 in place of typical price, or define the window as a fixed time span converted to bars.

Optional bands add and subtract multiples of the volume weighted standard deviation of price around RVWAP over the same window.

## How traders use it

- As a bias line on 24/7 markets: price holding above or below a one-day or multi-day rolling VWAP stands in for the session-based reads that clock-driven markets get for free.
- As a pullback anchor in trends: the line tracks the recent average traded price, so trend traders treat tags of it as potential continuation entries, often with standard-deviation bands around it to grade the stretch, accepting that no touch is obligated to hold.
- As a system-friendly baseline: because it never resets, crosses and slope readings produce no artifacts at session boundaries, which makes it cleaner than session VWAP inside always-on automated logic.
- In laddered windows: a 24-hour line for tactical bias stacked under weekly and monthly rolling windows rebuilds the timeframe hierarchy that anchored variants get from the calendar, entirely from sliding memory.
- Through its channel form: rolling-deviation bands around the line frame stretch and reversion continuously, the fade-the-rails and ride-the-trend split governed by the same regime judgment session-VWAP bands demand intraday.

## Rolling VWAP vs other VWAP variants

- **Session VWAP** (https://www.luxalgo.com/library/concept/session-vwap/): Session VWAP anchors at the open and expands until the close, answering what the average participant paid today; a rolling VWAP answers what the average price was over the last N hours, regardless of session.
- **VWMA** (https://www.luxalgo.com/library/concept/vwma/): When the window is a bar count, rolling VWAP and VWMA are the same formula. The label rolling VWAP usually signals a time-defined window (a day, a week), which keeps its meaning stable across chart timeframes.
- **Anchored VWAP** (https://www.luxalgo.com/library/concept/anchored-vwap/): Anchored VWAP fixes its start at a chosen event and accumulates everything since; a rolling VWAP forgets everything older than its window. One measures cost basis from a moment, the other recent consensus.

## FAQ

### What is the difference between a rolling VWAP and a VWMA?

Computationally, often nothing: a rolling VWAP over N bars is a volume-weighted moving average of those bars. The practical distinction is that rolling VWAPs are usually specified in time, such as 24 hours or 7 days, so the bar count adapts to the chart timeframe, whereas a fixed-length VWMA changes meaning whenever you switch timeframes.

### Why use a rolling VWAP instead of a session VWAP?

Mainly when there is no session: crypto and other 24/7 markets have no open to anchor to, and any reset time would be arbitrary. A rolling window also avoids jumpy early-session values and the discontinuity at each reset. The cost is losing the average-price-since-the-open interpretation that makes session VWAP meaningful.

### What window length should a rolling VWAP use?

There is no standard. Common choices wrap one trading day or one week of activity, matching the holding horizon the trader cares about. Treat the window like any moving-average length: a memory parameter to test on your market and timeframe, with the caveat that longer windows lag more and shorter ones whip.

### How are rolling VWAP bands constructed?

The channel builds compute the rolling deviation of price around the line over the same window and offset envelopes at chosen multiples, one and two deviations commonly, sometimes quantile rails instead. The result grades stretch continuously: tags of the outer bands mark price extended against recent volume-weighted consensus. The bands inherit the window too, so their width breathes with the same memory as the line.

### Is a rolling VWAP meaningful on session-based markets?

Useful, with translation. A multi-day rolling window on stocks spans overnight gaps and weekend voids, blending sessions into one consensus line, which suits swing-scale bias reads but abandons the intraday auction story session VWAP tells. Day traders on clock-driven markets usually keep the anchored versions; swing traders and systems that dislike reset artifacts are the rolling form's natural constituency there.

### Rolling or anchored VWAP for cost-basis analysis?

Anchored, by definition: cost basis is average price paid since an event, an expanding calculation from a meaningful anchor, and that is exactly what anchored VWAP computes. The rolling form deliberately forgets, tracking recent consensus rather than accumulated positioning. The two answer different questions, and the practical tell is the question's grammar: since when implies an anchor, lately implies a window.

## Implementations in the Library

- Rolling VWAP Channel (LuxAlgo): https://www.luxalgo.com/library/indicator/rolling-vwap-channel/

## Related concepts

- VWAP Bands: https://www.luxalgo.com/library/concept/vwap-bands/
- Anchored VWAP: https://www.luxalgo.com/library/concept/anchored-vwap/
- Session VWAP: https://www.luxalgo.com/library/concept/session-vwap/
- Periodic VWAPs: https://www.luxalgo.com/library/concept/periodic-vwaps/
- VWAP Mean-reversion vs Trend Regimes: https://www.luxalgo.com/library/concept/vwap-mean-reversion-vs-trend-regimes/
- VWAP Pinch: https://www.luxalgo.com/library/concept/vwap-pinch/
- Midpoint/half-back of Session: https://www.luxalgo.com/library/concept/midpoint-half-back-of-session/

---

Source: https://www.luxalgo.com/library/concept/rolling-vwap/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/