**Balance vs Imbalance** puts the balance vs imbalance regime read directly on the chart: every session builds its own profile, the active balance area is drawn as a box with a dotted rotation midline, and the regime flips to imbalance when value migrates or when enough period closes are accepted outside the area, optionally funded by above-baseline volume. Session value areas, a migration trail, probe markers, regime labels, and a dashboard complete the read.

## How to Trade the Balance vs Imbalance?

- **Balance regime**: two-sided conditions favor rotation. Fade the box edges toward the dotted midline; edge tags carry alerts.
- **Acceptance above/below**: the required period closes outside the area (funded by volume when confirmation is on) flip the regime; trade with the break.
- **Look Above & Fail / Look Below & Fail**: a probe closed back inside before acceptance completed, the cue for rotation back toward the middle.
- **Value Migration Trail**: session value midpoints stepping one way trace a building imbalance.

## Balance vs Imbalance Settings

- **Session Timeframe** (default D): the auction session each profile covers; keep it well above the chart timeframe.
- **Profile Rows** (default 24): bins per session profile.
- **Value Area %** (default 70): share of session volume in each value area.
- **Overlap Threshold %** (default 50): minimum value-area overlap to read as balance.
- **Elongation Threshold** (default 0.5): profile shape ratio separating bell from elongated.
- **Acceptance Period** (default 30) and **Acceptance Periods** (default 2): period timeframe and closes beyond an edge that confirm acceptance.
- **Volume Confirmation** (default on, **Factor** 1) with **Volume Baseline Length** (default 20): breaks must transact a multiple of average volume.
- **Display toggles**: balance areas, session value areas, trail, **Sessions Shown** (default 20), markers, labels, tint, dashboard.

## Frequently Asked Questions

### How does this differ from a TPO Profile?

A [TPO Profile](/library/indicator/tpo-profile/) renders one session's structure in full detail; this build compresses each session to its value area and compares sessions against each other to name the regime. Study one session there; decide tactics here.

### Does it work on symbols without volume data?

Yes. Profiles fall back to time weighting, the dashboard notes it, and the volume test is skipped. The regime logic still runs on overlap and period closes.

### What session and acceptance timeframes should I use?

The defaults pair daily sessions with 30-minute acceptance periods for intraday charts; on daily charts, raise the session timeframe to weekly. Two acceptance closes filters single-print stabs without waiting long.