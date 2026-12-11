# Up/down Volume Ratio

A Volume & Order Flow concept (Volume behavior) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Up/down Volume Ratio?

The up/down volume ratio compares volume transacted on strength against volume transacted on weakness. The best-known form comes from the growth-stock screening tradition associated with William O'Neil: sum the volume of all up days over a lookback (50 trading days in the classic construction), divide by the summed volume of all down days, and read values above 1.0 as net accumulation and values below 1.0 as net distribution.

The same name is also used intraday for a different construction: each bar's volume is split into up and down portions, by uptick versus downtick or by close direction, then expressed as a ratio or a buy/sell percentage. That version sits close to [volume delta](https://www.luxalgo.com/library/concept/volume-delta/) territory. Because the two constructions answer different questions on different horizons, check which one a given tool implements before reading its output.

The screening form spread through Investor's Business Daily, the newspaper O'Neil founded in 1984, where the 50-day ratio became a standard gauge of institutional demand in the CAN SLIM methodology. The idea itself is older and shared with [OBV](https://www.luxalgo.com/library/concept/obv/): bucket volume by price direction and let the imbalance show which side has been paying up. The ratio packages that logic as a single number over a fixed window rather than a running cumulative line.

The construction is deliberately coarse: a session that closes higher by a cent contributes its entire volume to the up bucket, so one earnings gap or rebalancing day can swing the reading for weeks. Practitioners therefore read the ratio alongside [relative volume](https://www.luxalgo.com/library/concept/relative-volume/), which says whether turnover is unusual at all, and price structure, which says where the supposed accumulation happened. A ratio above 1.0 at all-time highs after a long advance is a very different statement from the same number inside a quiet base.

## How to calculate the up/down volume ratio

The classic screening construction needs only daily closes and volume.

1. Choose a lookback, 50 trading days in the standard form.
2. Label each day in the window as up or down by comparing its close with the prior close; unchanged days are typically excluded.
3. Sum the volume of all up days, sum the volume of all down days, and divide the first by the second.
4. Read the result around 1.0: above it, volume has favored advancing days; below it, declining days. Track the trend as well as the level.
5. For the intraday variant, split each bar's volume into buying and selling portions by tick or close direction and ratio the running session totals instead.

## How it's calculated

The up/down volume ratio compares total volume traded on rising bars to total volume traded on falling bars over a lookback window.

```
UpVol_t = Σ V_i over the last n bars where C_i > C_(i-1)
DownVol_t = Σ V_i over the last n bars where C_i < C_(i-1)
UDVR_t = UpVol_t / DownVol_t

  V_i: volume of bar i
  C_i: close of bar i
  C_(i-1): close of the bar before i
  i: bar index inside the window
  t: current bar
  n: lookback window (commonly 50 daily bars)
  UpVol_t: total volume of up-close bars in the window
  DownVol_t: total volume of down-close bars in the window
  UDVR_t: the ratio; above 1.0 means up-bar volume dominates
```

Popularized by Investor's Business Daily on daily bars with n = 50; readings above roughly 1.0 point to accumulation, below 1.0 to distribution.

Bars with an unchanged close drop out of both sums, and a window with zero down volume leaves the ratio undefined, so implementations cap it.

A common variant normalizes to UpVol / (UpVol + DownVol), which runs 0 to 1 (or 0 to 100 as a percent).

## How traders use it

- For screening: position traders shortlist stocks whose ratio sits above 1.0 and is improving, treating persistent heavy up-day volume as evidence of accumulation while a base forms.
- For base and breakout quality: a ratio that strengthens as a base develops is constructive, while repeated heavy down-day volume inside a base is a red flag for the eventual breakout.
- Intraday: the buy/sell split version serves as a session bias gauge, read alongside delta, [session VWAP](https://www.luxalgo.com/library/concept/session-vwap/), and price structure rather than in isolation.
- As breakout confirmation: pairing the ratio with [volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) checks both the preparation and the move itself; a pivot cleared on a [volume spike](https://www.luxalgo.com/library/concept/volume-spike/) is more credible when the base behind it accumulated well.
- As a divergence check: price pushing to new highs while the ratio deteriorates means up days on thinning participation, the warning that [volume divergence](https://www.luxalgo.com/library/concept/volume-divergence/) tools express bar by bar.
- For locating the activity: [Volume Profile](https://www.luxalgo.com/library/concept/volume-profile/) shows the prices where the heavy transacting occurred, a price-based complement to the ratio's time-based summary.

## Up/down volume ratio vs related volume tools

- **OBV** (https://www.luxalgo.com/library/concept/obv/): OBV adds or subtracts each day's full volume by close direction and plots the running total, read through slope and divergences rather than level. The up/down ratio applies the same bucketing over a fixed window and reports one screenable number.
- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Delta classifies each trade by whether it hit the bid or lifted the offer, measuring aggressor flow within the bar. The classic ratio buckets entire days by close direction, a far coarser but far more widely available approximation.
- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): MFI multiplies typical price by volume, splits flows by the direction of typical price, and normalizes to a 0 to 100 oscillator: a bounded momentum reading, where the up/down ratio is an unbounded accumulation gauge centered on 1.0.
- **Relative Volume** (https://www.luxalgo.com/library/concept/relative-volume/): Relative volume measures how much is trading versus what is typical, saying nothing about direction. The up/down ratio measures the direction of volume, saying nothing about whether turnover is unusual. The two answer complementary questions.

## FAQ

### What is a good up/down volume ratio?

In the screening tradition, above 1.0 means volume has favored up days over the lookback, and growth methodologies generally prefer clearly higher readings on breakout candidates. No level settles the question on its own: a high ratio late in a long run can reflect crowd enthusiasm rather than early accumulation, so the trend of the ratio and the price context matter as much as the number.

### Is the up/down volume ratio the same as volume delta?

No. The classic ratio buckets entire days by close direction, so one number summarizes weeks of daily behavior. Volume delta classifies each trade by whether it hit the bid or lifted the offer, measuring aggressor flow bar by bar. Intraday up/down volume splits sit between the two, approximating delta from ticks or closes rather than true aggressor data.

### What lookback is standard for the up/down volume ratio?

The classic screening construction uses 50 trading days, about ten weeks, long enough to describe a whole base and short enough to notice a change in character. Shorter windows react faster but swing harder on single sessions. Intraday variants skip the window and ratio the running session totals.

### How are unchanged closes handled?

Most implementations exclude flat days from both buckets; some assign them to the prior day's direction. Conventions also differ on whether the comparison uses the prior close or the bar's open. The differences are small on liquid symbols but explain why two tools can print different values on the same chart.

### Does the up/down volume ratio work outside stocks?

It travels anywhere reported volume is meaningful, including futures and centralized crypto venues. Spot forex is the weak case: platforms show tick volume, a count of price updates rather than contracts traded, so direction-bucketed sums there deserve extra skepticism.

### Can a stock have a high up/down volume ratio and still fall?

Yes. The ratio is history, not a forecast. A few heavy up sessions can hold it above 1.0 while recent behavior deteriorates, and enthusiastic late-stage buying can produce excellent ratios just before distribution begins, which is why the reading is paired with base structure and price behavior at the pivots.

## Implementations in the Library

- Up/down Volume Ratio (LuxAlgo): https://www.luxalgo.com/library/indicator/up-down-volume-ratio/

## Related concepts

- Relative Volume: https://www.luxalgo.com/library/concept/relative-volume/
- Volume Spike: https://www.luxalgo.com/library/concept/volume-spike/
- Volume at Breakout: https://www.luxalgo.com/library/concept/volume-at-breakout/
- Volume Dry-up: https://www.luxalgo.com/library/concept/volume-dry-up/
- Volume Oscillator: https://www.luxalgo.com/library/concept/volume-oscillator/
- PVO: https://www.luxalgo.com/library/concept/pvo/
- Pocket Pivot: https://www.luxalgo.com/library/concept/pocket-pivot/
- Volume Divergence: https://www.luxalgo.com/library/concept/volume-divergence/
- Bill Williams Market Facilitation Index: https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/
- Better Volume Classifications: https://www.luxalgo.com/library/concept/better-volume-classifications/

---

Source: https://www.luxalgo.com/library/concept/up-down-volume-ratio/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/