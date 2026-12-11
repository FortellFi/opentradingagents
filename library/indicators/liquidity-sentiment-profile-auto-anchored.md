**Liquidity Sentiment Profile (Auto-Anchored)** takes the two-sided liquidity-and-sentiment histogram and hands you the anchor. Profiles can attach to preset periods, a fixed range, or detected swing highs and lows, so the volume-by-price distribution lines up with the structure you actually trade. The left side of the profile maps trading activity by price and the right side maps market sentiment.

## How to Trade the Liquidity Sentiment Profile (Auto-Anchored)?

- **Two-sided read**: activity concentration on the left, bullish/bearish control on the right, with color coding that makes supply and demand zones, support/resistance, and consolidation areas quick to spot.
- **Value areas**: significant levels that recur within a profile's range and can serve as areas to buy or sell against.
- **Level of Significance line**: follows the developing POC (the price level carrying the heaviest traded activity) as it shifts.
- **Buyside & Sellside Liquidity Zones**: this version adds explicit supply and demand zones, directing attention to where buy and sell orders likely rest.

## Liquidity Sentiment Profile (Auto-Anchored) Settings

- **Anchor Period**: selects the anchoring mode and resolution.
- **Fixed Period**: the span used when the anchor is set to Fixed Range.
- **Swing Detection Length**: the swing lookback driving the Swing High / Swing Low anchor modes.
- **High Traded Nodes / Average Traded Nodes / Low Traded Nodes**: color choices for the liquidity side, with Threshold % settings for the high and low classes.
- **Buyside & Sellside Liquidity Zones**: zone visibility, with separate colors for buyside and sellside nodes.
- **Number of Rows / Profile Width %**: histogram granularity and row width.
- Visibility toggles cover the Sentiment Profile, Level of Significance, Price Levels, and Range Background Fill.

## Frequently Asked Questions

### When should I choose this over the original?

Reach for the Auto-Anchored version when the period that matters isn't a preset one: a specific range you want profiled, or profiles regenerated from swing highs or lows. The original [Liquidity Sentiment Profile](/library/indicator/liquidity-sentiment-profile/) remains the simpler pick when automatic periods do the job.

### What are the Buyside & Sellside Liquidity Zones?

They are the areas commonly read as supply and demand: zones where buy-side or sell-side orders concentrate. The indicator highlights them alongside the profiles, flagging potential areas of interest for entries, exits, and stop placement.

### How do I get access to it?

The indicator is free on the LuxAlgo Library. A single click sends it to Quant, our coding agent, for a closer look. You can also copy the source code from this page and run it anywhere Pine Script® runs.