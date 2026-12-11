**Support & Resistance Pro Toolkit** treats structure as something to measure, not eyeball. Four detection engines (Pivots, Donchian Alternating, CSID, and ZigZag) locate swing highs and lows, which become zones of support and resistance sized by ATR so their width tracks current volatility. Every zone then carries a live label of entries, strength, sweeps, volume, and duration, with a dashboard totaling mitigation rates and survival stats.

## How to Trade the Support & Resistance Pro Toolkit?

- **Match the engine to your style**: Pivots for classic lookback swings, Donchian Alternating for structure confirmed by directional state shifts, CSID for turns built from consecutive candles, ZigZag for minimum-percentage-move swings.
- **Demand confirmed breakouts**: the breakout buffer extends each zone by an extra ATR layer, so price must clear volatility, not just the level, before a break counts.
- **Filter to conviction**: minimum thresholds for entries, sweeps, traded volume, and duration strip weak zones from the chart.
- **Read the marks**: triangles pin the exact swing bars, large dots flag sweeps that closed back inside the zone, and unmitigated levels project up to 25 bars forward.

## Support & Resistance Pro Toolkit Settings

- **Detection Method / Swing Sensitivity**: choose the engine and how much movement confirms a swing.
- **Display Style, ATR Period, Zone Depth (ATR Mult)**: precise lines or adaptive zones, and how thick zones scale.
- **Breakout Buffer (ATR Mult)**: the extra volatility layer required to confirm breaks.
- **Overlap Handling / Max Active (Unmitigated)**: merge overlaps into a super zone, or hide oldest or youngest first, and cap active zones.
- **Min Price Entries, Min Sweeps, Min Traded Volume, Min Duration (Bars)**: the structural requirements a zone must meet to appear. Leave Min Overall Strength at 0: strength is not counted in this version, so any higher value hides every zone.

## Frequently Asked Questions

### What does the E, S, SW, V, D label mean?

It's each zone's résumé: Entries (bars that traded into the zone), Strength (not counted in this version, so it always reads 0), Sweeps (wick violations that closed back inside), Volume (traded during interactions), and Duration (bars survived). The label updates in real time.

### How does it differ from the Zones Strength Classifier?

[Support & Resistance Zones Strength Classifier](/library/indicator/support-resistance-zones-strength-classifier/) does one job: clustering pivots into zones ranked by test count. The Pro Toolkit layers on selectable engines, ATR buffers, structural filters, and a performance dashboard.

### Is the toolkit included free?

Yes. It's free in the LuxAlgo Library. Open it in Quant, our coding agent, right from this page to examine how its filtered zones held up historically. You can also copy the source code from this page and run it anywhere Pine Script® runs.