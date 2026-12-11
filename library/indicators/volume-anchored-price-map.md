The **Volume Anchored Price Map** layers three reads of participation into one view: a rolling volume profile drawn as a right-anchored gradient heatmap, volume bubbles that print only when activity is statistically abnormal by Z-score, and dashed anchor levels projected forward from those spikes. Every projected level carries a rank (TIER I beyond six standard deviations, TIER II between four and six, TIER III between two and four), so the chart itself says which liquidity events deserve the most respect.

## How to Trade the Volume Anchored Price Map?

- **TIER I retests**: the map's major structural levels. Anticipate a strong reaction, either a sharp rejection or a high-momentum break.
- **Close beyond a TIER level with a fresh bubble**: participation confirming the breakout, not price alone.
- **Large red bubble after an extended decline**: potential capitulation or selling climax; **large green bubble into highs**: absorption or blow-off risk.
- **Wide, bright profile bars**: high volume nodes where price turns sticky. Fade moves into them, and expect acceleration through the thin low-volume corridors between them.

TIER levels that align with the widest nodes mark well-traded fair-value zones for pullback entries and structured stops; a deep push into a low-volume area capped by a large bubble sets up rotation back toward the nearest node.

## Volume Anchored Price Map Settings

- **Lookback Length**: the historical window feeding the profile and how far back bubbles and their levels are drawn; bubble Z-scores always use a fixed 200-bar volume average and deviation.
- **Price Bins**: vertical resolution of the heatmap.
- **Bubble Sensitivity (Z-Score)**: minimum deviation before a bubble prints.
- **Project Levels from Bubbles / Max Projected Levels**: enables anchor projections and caps how many stay active.
- **Enable Dashboard**: readout of the lookback window, POC, and current Z-score.

## Frequently Asked Questions

### What do the TIER labels actually measure?

Each is a statistical class for the volume spike that created the level: TIER I marks events beyond six standard deviations from average volume, TIER II four to six, and TIER III from the Bubble Sensitivity threshold (2 by default) up to four. The higher the tier, the heavier the participation behind the level.

### How does it differ from Volume Bubbles & Liquidity Heatmap?

[Volume Bubbles & Liquidity Heatmap](/library/indicator/volume-bubbles-liquidity-heatmap/) summarizes every higher-timeframe period with a bubble and shades zones by total traded volume; the Price Map filters for statistically exceptional spikes and converts them into forward-projected levels.

### How do I access the Volume Anchored Price Map?

It is available free via the LuxAlgo Library, and Quant, our coding agent, can run and backtest it straight from this page. You can also copy the source code from this page and run it anywhere Pine Script® runs.