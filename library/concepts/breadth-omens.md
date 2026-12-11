# Breadth Omens

Also known as: Hindenburg Omen, Titanic Syndrome.
A Breadth, Sentiment & External Data reference entry (Breadth) in the LuxAlgo Library: explained, not implemented as a chart indicator.

## What are Breadth Omens?

Breadth omens are composite warning signals built from market internals, the best known being the Hindenburg Omen and the Titanic Syndrome. Instead of tracking participation continuously the way an advance/decline line does, an omen fires a discrete alarm when several breadth conditions line up at once. The common theme is a split tape: an index trading near its highs while an unusually large number of individual stocks make new 52-week lows at the same time as others make new 52-week highs.

The logic is that a healthy advance is broad. When a rising index is accompanied by an expanding roster of new lows, part of the market is already in its own bear phase, and the index reading is being held up by a shrinking group of leaders. The Hindenburg Omen, developed by Jim Miekka in the 1990s and building on earlier split-market research, formalizes this with a checklist of simultaneous conditions. The Titanic Syndrome, an older and simpler construction introduced by Bill Ohama, flags sessions where [new 52-week lows exceed new highs](https://www.luxalgo.com/library/concept/new-highs-new-lows/) shortly after the index has printed a fresh high.

Traders should know the honest record before acting on either name: it is weak. These signals have appeared before some major declines, which is why they attract headlines, but they fire far more often than crashes occur. Studies and practitioner reviews repeatedly find a high false-positive rate, and the definitions themselves have been revised over the years, which makes the historical hit rate hard to pin down. Most breadth analysts treat an omen as a prompt to inspect [participation at the index highs](https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/), not as a sell signal in itself.

## How it's calculated

There is no single canonical definition; the most widely cited Hindenburg Omen checklist is:

```
NH_pct = new_52wk_highs / total_issues * 100
NL_pct = new_52wk_lows / total_issues * 100
Condition 1: NH_pct >= 2.2 and NL_pct >= 2.2 on the same day
Condition 2: the index's 10-week moving average is rising
Condition 3: McClellan Oscillator < 0
Condition 4: new_52wk_highs <= 2 * new_52wk_lows
Signal: all conditions true the same day, commonly required to recur within 36 days to confirm

  new_52wk_highs: count of issues making new 52-week highs that day
  new_52wk_lows: count of issues making new 52-week lows that day
  total_issues: number of issues traded on the exchange that day
```

Thresholds (2.2 percent, originally 2.5 percent in some versions, the 2x cap, the confirmation window) vary by author; some versions drop conditions entirely.

The Titanic Syndrome is simpler: new 52-week lows exceed new highs within about a week of the index setting a 52-week high.

## How traders use it

- As a prompt for deeper breadth work: an omen firing sends analysts to the underlying internals, such as [advance/decline data](https://www.luxalgo.com/library/concept/advance-decline-internals/) and the share of stocks above their long-term averages, to judge whether participation is genuinely deteriorating.
- As a risk-posture input rather than a trade signal: some position traders reduce leverage or tighten exit rules for a period after a confirmed omen, accepting that most instances will resolve harmlessly.
- As one vote inside a composite market-health checklist, where a single omen carries little weight unless corroborated by weakening momentum and credit or volatility signals.
- Rarely as a standalone short trigger, and for good reason: the false-alarm rate is high enough that shorting every signal has historically been a poor strategy in most backtests.

## Breadth omens vs related breadth signals

- **New Highs/New Lows** (https://www.luxalgo.com/library/concept/new-highs-new-lows/): The raw ingredient. New-high and new-low counts are continuous data; an omen packages extreme split readings of that data into a binary event with added filter conditions.
- **Breadth Thrusts** (https://www.luxalgo.com/library/concept/breadth-thrusts/): The bullish mirror image: rare episodes of overwhelming upside participation used to signal the start of advances. Thrust signals have a notably stronger documented track record than the bearish omens.
- **McClellan Oscillator** (https://www.luxalgo.com/library/concept/mcclellan-oscillator/): A smoothed, continuous breadth-momentum gauge. It appears inside the Hindenburg checklist as a filter, but on its own it measures the flow of breadth rather than flagging split-tape events.

## FAQ

### Does the Hindenburg Omen actually predict crashes?

Not reliably. Some large declines were preceded by the signal, but the majority of signals are followed by ordinary or even rising markets. It is better read as a note that participation is split than as a crash forecast.

### Who created these signals?

The Hindenburg Omen is generally credited to Jim Miekka, drawing on earlier split-market breadth research. The Titanic Syndrome is credited to Bill Ohama.

### Why do published backtests of the omen disagree?

Because the definition is not fixed. Different authors use different thresholds, universes, and confirmation windows, and small changes materially alter the signal count and hit rate.

### Should I sell when an omen fires?

Most practitioners say no. Treat it as a reason to check breadth, leadership, and your own exposure, and act only if independent evidence confirms deterioration.

## Related concepts

- Advance/decline Internals: https://www.luxalgo.com/library/concept/advance-decline-internals/
- Up/down Volume: https://www.luxalgo.com/library/concept/up-down-volume/
- TICK Index: https://www.luxalgo.com/library/concept/tick-index/
- % Stocks Above 20/50/200-day MA: https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/
- New Highs − New Lows: https://www.luxalgo.com/library/concept/new-highs-new-lows/
- Participation Divergence at Index Highs: https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/
- TRIN: https://www.luxalgo.com/library/concept/trin/
- McClellan Oscillator: https://www.luxalgo.com/library/concept/mcclellan-oscillator/
- Breadth Thrusts: https://www.luxalgo.com/library/concept/breadth-thrusts/
- Equal-weight vs Cap-weight Ratio: https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/

---

Source: https://www.luxalgo.com/library/concept/breadth-omens/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/