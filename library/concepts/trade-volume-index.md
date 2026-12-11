# Trade Volume Index

A Volume & Order Flow concept (Cumulative flow lines) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Trade Volume Index?

The Trade Volume Index (TVI) is a cumulative volume indicator designed for intraday and tick data that classifies each trade or price update as buying or selling based on the direction of the price change, then adds or subtracts its volume from a running total. Its defining feature is a minimum tick value threshold: only a price change larger than that threshold flips the classification, and changes at or inside the threshold inherit the direction of the last qualifying move. This makes TVI a rough intraday proxy for whether transactions are hitting the offer (accumulation) or the bid (distribution).

The indicator exists because close-based tools like [On-Balance Volume](https://www.luxalgo.com/library/concept/obv/) lose their meaning on data where price barely changes between prints. Many intraday updates occur at unchanged or minimally changed prices, and the threshold-with-carryover rule is TVI's answer: sustained trading at the offer keeps accumulating volume on the buy side even when the printed price is static. In that sense TVI mechanizes a piece of classical [tape reading](https://www.luxalgo.com/library/concept/tape-reading/), inferring aggression from which side of the spread trades occur on, without needing actual bid and ask data.

Traders care about TVI mostly on instruments and platforms where true bid-ask classified data is unavailable. A rising TVI during a flat price period suggests quiet accumulation that may precede an upside break; a falling TVI into support suggests distribution. Where genuine order flow data exists, measures built on actual trade-side classification, such as [volume delta](https://www.luxalgo.com/library/concept/volume-delta/), are more direct.

## How it's calculated

TVI is a running total whose direction depends on price change relative to a minimum tick value.

```
change = price - price_prev
if change > MTV: direction = accumulate
if change < -MTV: direction = distribute
if |change| <= MTV: direction = direction_prev
TVI = TVI_prev + volume if direction = accumulate
TVI = TVI_prev - volume if direction = distribute

  price: the current tick or bar price; price_prev: the prior one
  MTV: minimum tick value, the smallest price change treated as meaningful (often set to the instrument's tick size)
  direction_prev: the classification carried over from the last qualifying change
  volume: the volume of the current tick or bar
```

TVI was designed for tick data; applying it to time-based bars uses each bar's close and volume and loses most of the intent. The starting value is arbitrary, so only slope and divergence are meaningful.

## How traders use it

- Reading flat markets: a steadily rising TVI while price moves sideways is the classic accumulation read, suggesting buyers are absorbing supply at the offer before a potential markup.
- Divergence at highs and lows: price pushing to a new intraday extreme while TVI fails to follow suggests the move lacks aggressive participation and is prone to fading.
- Breakout qualification: some intraday traders require TVI to be making new highs alongside price on an upside breakout before trusting it.
- Limitations: the direction inference is a heuristic, not a measurement; trades inside the threshold are simply assumed to continue the prior side, which can misclassify long stretches of activity. On instruments with real bid-ask trade data, delta-based tools supersede it.

## Trade Volume Index vs related cumulative measures

- **On-Balance Volume** (https://www.luxalgo.com/library/concept/obv/): OBV classifies each bar by close-to-close direction with no threshold, suited to daily data. TVI adds the minimum tick threshold and carryover rule so it stays meaningful on tick and intraday data full of unchanged prints.
- **Cumulative Volume Delta** (https://www.luxalgo.com/library/concept/cumulative-volume-delta/): CVD sums actual buy volume minus sell volume classified against the real bid and ask. TVI approximates the same idea from price changes alone, so it is the fallback when true trade-side data is unavailable.
- **Accumulation/Distribution Line** (https://www.luxalgo.com/library/concept/accumulation-distribution-line/): The A/D Line splits each bar's volume proportionally by where the close sits in the range. TVI is all-or-nothing per tick, which suits transaction-level data better than bar-level data.

## FAQ

### What should the minimum tick value be set to?

Most commonly the instrument's actual tick size, so that only a genuine price increment flips the classification. Larger values make the indicator less sensitive and keep direction latched longer.

### Can the Trade Volume Index be used on daily charts?

It computes, but the design assumes many prints at unchanged prices, which daily closes rarely produce. On daily data it behaves much like OBV and offers little advantage.

### Is TVI as accurate as volume delta?

No. TVI infers trade direction from price changes, while delta measures it from actual executions at the bid or ask. TVI is best viewed as an approximation for platforms without order flow data.

### What does a rising TVI with flat price mean?

It is read as accumulation: volume keeps being classified to the buy side even though price is not yet advancing, which some traders treat as an early warning of an upside move. It remains an inference, not a certainty.

## Implementations in the Library

- Trade Volume Index (LuxAlgo): https://www.luxalgo.com/library/indicator/trade-volume-index/

## Related concepts

- Money Flow Index: https://www.luxalgo.com/library/concept/money-flow-index/
- Weis Wave Volume: https://www.luxalgo.com/library/concept/weis-wave-volume/
- OBV: https://www.luxalgo.com/library/concept/obv/
- OBV Divergence: https://www.luxalgo.com/library/concept/obv-divergence/
- Accumulation/Distribution Line: https://www.luxalgo.com/library/concept/accumulation-distribution-line/
- Chaikin Oscillator: https://www.luxalgo.com/library/concept/chaikin-oscillator/
- Chaikin Money Flow: https://www.luxalgo.com/library/concept/chaikin-money-flow/
- Twiggs Money Flow: https://www.luxalgo.com/library/concept/twiggs-money-flow/
- Williams A/D: https://www.luxalgo.com/library/concept/williams-a-d/
- Volume Price Trend: https://www.luxalgo.com/library/concept/volume-price-trend/

---

Source: https://www.luxalgo.com/library/concept/trade-volume-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/