**Market Structure with Inducements & Sweeps** labels charts the way experienced SMC traders mark them by hand. On top of the standard market structure grammar, change of character (CHoCH) detected from swing points, break of structure (BOS) derived from the trailing maximums and minimums those CHoCHs seed, it adds the two refinements that separate careful markups from mechanical ones: inducements (IDM) and sweeps of liquidity.

## How to Trade the Market Structure with Inducements & Sweeps?

- **CHoCH**: a broken swing against the prevailing direction warns of a potential reversal.
- **BOS**: a break of the trailing extreme confirms the trend is extending.
- **IDM before structure counts**: the indicator requires an inducement between each structure phase, sidestepping the fakeouts that plague naive CHoCH/BOS detection.
- **Sweeps (x)**: levels that are only wicked (not closed beyond) are marked as sweeps rather than confirmed structure, and in a longer-term context can foreshadow reversals.

When a sweep coincides with a CHoCH or BOS, the label prints on the current bar so nothing is hidden. And because sweeps are evaluated against trailing maximums and minimums, both short- and long-term liquidity runs get caught.

## Market Structure with Inducements & Sweeps Settings

- **CHoCH Detection Period**: raise it to focus on longer-term changes of character.
- **IDM Detection Period**: raise it to detect longer-term inducements.

## Frequently Asked Questions

### Why do inducements matter for structure?

Requiring an IDM before each BOS means a continuation label only confirms after price has first tripped the intervening pullback liquidity (CHoCH itself needs no IDM). That single rule keeps BOS labels from printing on every minor poke and mirrors how discretionary SMC analysts validate their markups.

### How does this compare with LuxAlgo's broader SMC toolkit?

[Smart Money Concepts](/library/indicator/smart-money-concepts-smc/) popularized automated structure labeling across a wider feature set; this build concentrates on the structure itself, layering inducement and sweep logic on top for a stricter, more selective read of CHoCH and BOS.

### How do I get Market Structure with Inducements & Sweeps?

The indicator is free on the LuxAlgo Library. From its page you can additionally backtest ideas built on it in Quant, our coding agent, with no installation required. You can also copy the source code from this page and run it anywhere Pine Script® runs.