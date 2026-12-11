**Fixed Time Cycles** is the definitive clean build of fixed time cycles: from a chosen anchor (classically a major swing low) a vertical line projects at every Nth bar, past and future, each wrapped in a shaded window where a turn is “due” under the model. The period never adapts; that is the model's point and its weakness, so the projection ships with an audit of whether the chart actually keeps the rhythm.

## How to Trade the Fixed Time Cycles?

- **Turn window opens**: the model calls a turn due, never in a known direction. Demand a price trigger inside the window and pass on any where nothing sets up.
- **Turn Confirmed In Window**: a swing turn confirming inside a window is the time-price agreement the method trades; dedicated alert.
- **Dashboard audit**: a median swing spacing near N with low variability supports the chosen period; scattered spacings or a weak hit rate mean the lines mostly mark noise.

Fixed counts are the strictest model in the [time and seasonality family](/library/family/time-seasonality/), useful because the audit can prove them wrong.

## Fixed Time Cycles Settings

- **Anchor Point**: origin of the count, selected on the chart; draggable afterwards.
- **Cycle Length (bars)** (default 20): the fixed period N between projected lines.
- **Turn Window (± bars)** (default 2): half-width of the window; 0 keeps just the lines.
- **Future Cycles** (default 6): lines projected past the newest bar.
- **Snap Anchor To Swing Turn** (default on): snaps the selected time to the nearest confirmed swing within one cycle length.
- **Swing Length** (default 5): pivot strength defining a turn, confirmed this many bars late.
- **Turn Swings** (default Swing Lows): which swings count for snapping, audits, markers and alerts.
- **Show Dashboard** (default on); **Turn Window Shading** (default on) and **Mark Turns In Windows** (default off) cover the visuals.

## Frequently Asked Questions

### How does this differ from Hurst cycle analysis?
[Hurst Cycle Analysis](/library/indicator/hurst-cycle-analysis/) nests several nominal periods and phases them against each other. This build projects one constant period from one anchor (the older, simpler form) and puts its effort into auditing that one rhythm.

### What does a good spacing audit look like?
Historical swing spacings clustering near one value: a median close to your chosen N and a low spacing CV. When spacings scatter widely, no fixed period fits, and the windows-hit percentage says so over time.

### Why did the anchor move after I placed it?
With snapping on, a swing confirming near your selected time is adopted once confirmed, refining the count within the first cycle. Disable Snap Anchor To Swing Turn to pin the exact bar.