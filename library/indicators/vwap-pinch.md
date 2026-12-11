**VWAP Pinch** tracks the two-anchor compression at the heart of the VWAP pinch read: one VWAP anchored at the latest confirmed swing high, one at the swing low, each re-anchoring as new swings confirm and back-drawn from the swing bar. When the pair converges to within 1 ATR while price closes between the lines, the pinch is on. The zone fills and turns more opaque as it tightens. Acceptance beyond either line on 2 consecutive closes resolves the coil: the escape is marked, the abandoned VWAP fades, and the survivor becomes the working reference.

## How to Trade the VWAP Pinch?

- **Pinch active**: a coiled, decision-pending state. Both cohorts trade at average cost and neither holds a cushion. Prepare; do not predict.
- **Tightening event**: width narrowed through 0.5 ATR. A resolution is nearing.
- **Escape triangles**: held acceptance beyond one line puts the opposing cohort underwater; watch for range expansion, and confirm with structure and volume, since breaks fail.
- **Handoff retests**: pullbacks into the surviving VWAP are alerted as tests of the new trailing support or resistance.

## VWAP Pinch Settings

- **Anchor Mode** (default Auto (Swing High & Swing Low)): or Manual (Anchor Times) via **High Anchor Time** and **Low Anchor Time**.
- **Swing Length** (default 20): bars each side to confirm a swing; larger picks more significant anchors.
- **Source** (default hlc3): the standard VWAP source.
- **ATR Length** (default 14): normalizes the pinch width per symbol and timeframe.
- **Pinch Threshold** (default 1), **Tightening Threshold** (default 0.5): the ATR widths that arm the pinch and fire the tightening event.
- **Convergence Lookback** (default 5): the width must be narrower than this many bars ago, filtering lines that merely run parallel.
- **Acceptance Closes** (default 2): closes beyond the pair required to resolve. The same count of closes back through the pair later ends a failed handoff, returning the dashboard to No pinch.
- Dashboard and style toggles cover the zone fill, anchor and escape markers, and the fade.

## Frequently Asked Questions

### How is this different from a single anchored VWAP?

An [Anchored VWAP](/library/indicator/anchored-vwap/) tracks one cohort's average cost from one event. The pinch is a relationship read: two opposing cohorts' averages converging at once, the market trading at both costs simultaneously.

### Why did an active pinch suddenly disappear?

Either a new swing re-anchored one line (the geometry changed, so the pinch must requalify against the new pair), or the lines released beyond the threshold without resolving.

### How many acceptance closes should I use?

The default 2 demands a held break. One close is fastest but inherits every failed first break; more closes trade later entries for fewer false resolutions.