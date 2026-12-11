# Wickless Candle Levels

Also known as: no-wick levels, wickless candles, no-wick candles.
A Support/Resistance & Levels reference entry (Anchored/reference levels) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are No-wick (Wickless) Candle Levels?

A no-wick candle level is the opening price of a candle that printed no wick on its open side: a bullish candle whose open is its low, or a bearish candle whose open is its high. Price left that open the moment the period began and never traded back to it, so the level is untested by construction. Traders mark it forward on the chart and watch for a return, expecting the revisit to bring a reaction (support at a bullish candle's open, resistance at a bearish one's) or at least a tag.

The idea comes from retail futures, forex and crypto scalping lore rather than from any book. Candlestick analysis calls the shape an opening [marubozu](https://www.luxalgo.com/library/concept/marubozu/), one side in control from the first print, and auction theory supplies the revisit intuition: an extreme that ends without excess, with no tail of rejected prices, is [unfinished business](https://www.luxalgo.com/library/concept/unfinished-business/), the reasoning behind [poor highs and lows](https://www.luxalgo.com/library/concept/poor-high-poor-low/). A wickless open is the bar-chart version, an extreme with no trade beyond it at all.

The evidence is anecdotal: no published study shows that wickless opens are revisited more often, or react more strongly, than any other untested price. The definition is also data-sensitive, since whether a candle shows a wick at its open depends on the feed, the session boundaries and the tick size. On liquid low timeframes shaved opens print constantly, which is why implementations add a tolerance and a trend filter. Treat the levels as a map of untested opens, and let the behavior on the revisit do the work.

## How to identify no-wick candle levels

The definition is an equality test, so most of the work is tolerance and bookkeeping.

1. Scan for bullish candles whose low equals the open and bearish candles whose high equals the open. A candle with no wick only at its close end does not qualify; the level is always the open.
2. Set a tolerance: exact equality is the strict form, while many traders accept a wick of a tick or two where single-tick noise is common.
3. Extend the level right from the candle's open until price trades back to it; once touched it is spent, deleted or kept as a record.
4. Weight by timeframe and company: a wickless daily or weekly open draws more attention than a one-minute one, more so when it coincides with a [round number](https://www.luxalgo.com/library/concept/round-numbers/) or a [prior period level](https://www.luxalgo.com/library/concept/prior-period-levels/).
5. Judge the revisit, not the touch: a fast rejection on the first tag supports the level, a slow grind through it says it was just a price.

## How traders use it

- As revisit targets: untested wickless opens in the path of an existing move serve as objectives.
- As retest entries: a bullish candle's open is treated as potential support on the first return and a bearish candle's open as potential resistance, with the stop a set distance beyond, the playbook of any [retest](https://www.luxalgo.com/library/concept/retest/).
- With a trend filter: LuxAlgo's No-Wick Retest Levels plots the open of bullish candles with no lower wick and bearish candles with no upper wick, extends each until price taps it, and when a tap coincides with an agreeing one-minute EMA trend, frames a long or short with ATR-based target and stop boxes.
- As level hygiene: keeping only recent untested opens and retiring each on first touch is [level freshness](https://www.luxalgo.com/library/concept/level-freshness-and-decay/) logic applied to a level that is zero-touch from birth.

## No-wick levels vs related concepts

- **Marubozu** (https://www.luxalgo.com/library/concept/marubozu/): The marubozu is a candle pattern, read for conviction when it prints. No-wick levels take one part of it, the shaved open, and track that price forward; a closing marubozu with a lower shadow yields no level.
- **Poor High/poor Low** (https://www.luxalgo.com/library/concept/poor-high-poor-low/): A poor extreme is a Market Profile judgment that a session high or low ended without excess and is likely to be repaired. A wickless open is the candle-chart cousin: an extreme with no trade beyond it, but without an auction framework behind the revisit expectation.
- **Level Interaction Rules** (https://www.luxalgo.com/library/concept/level-interaction-rules/): Interaction rules classify what price does at any level: rejection, break, retest, reclaim. A no-wick level is one more price to apply them to; the rules, not the level type, decide whether the revisit is a trade.

## FAQ

### Do no-wick candles always get filled?

No. Many wickless opens are revisited, as most recent prices eventually are, but some never are, and there is no published evidence that they are revisited more often than other untested prices. A touch of the open is the event traders track; what happens after it decides whether it mattered.

### Which timeframe works best for no-wick levels?

Any timeframe produces them. Low timeframes print wickless candles constantly, so levels are numerous and individually weak; hourly, 4-hour and daily opens are rarer and watched by more traders, and many scalpers mark those and execute the revisit on a lower timeframe.

### Why does my chart show a wick where someone else's shows none?

The open depends on the data feed and the session definition: venues print slightly different first trades, and session start times move the open. Use the feed you trade and allow a small tolerance rather than relying on exact equality.

## Related concepts

- Prior Period Levels: https://www.luxalgo.com/library/concept/prior-period-levels/
- All-time & 52-week Extremes: https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/
- Period Opens: https://www.luxalgo.com/library/concept/period-opens/
- Monday Range: https://www.luxalgo.com/library/concept/monday-range/
- Overnight & ETH Levels: https://www.luxalgo.com/library/concept/overnight-and-eth-levels/
- Anchored VWAP As Level: https://www.luxalgo.com/library/concept/anchored-vwap-as-level/
- Naked POC As Level: https://www.luxalgo.com/library/concept/naked-poc-as-level/
- Max Pain Level: https://www.luxalgo.com/library/concept/max-pain-level/
- Option Strike Walls: https://www.luxalgo.com/library/concept/option-strike-walls/

---

Source: https://www.luxalgo.com/library/concept/wickless-candle-levels/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/