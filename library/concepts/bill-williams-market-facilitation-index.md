# Bill Williams Market Facilitation Index

A Volume & Order Flow concept (Volume behavior) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the Bill Williams Market Facilitation Index?

The Bill Williams Market Facilitation Index (BW MFI) measures how much price movement each unit of volume produced: the bar's high minus its low, divided by its volume. Williams introduced it in Trading Chaos as a gauge of how efficiently the market is facilitating trade. Rising values mean each unit of volume is moving price further; falling values mean volume is buying less range. It shares an acronym with, but is otherwise unrelated to, the [Money Flow Index](https://www.luxalgo.com/library/concept/money-flow-index/).

Williams, the trader and author who also created the Alligator, the Awesome Oscillator, and his fractal levels, built the index for the Trading Chaos framework he published in the mid-1990s. His premise was that markets exist to facilitate trade, so the interesting question is not how much volume printed but how much movement that volume bought. The raw value is scale-dependent, tied to an instrument's tick size and typical volume, so it cannot be compared across markets; only its bar-to-bar change matters.

The index is read jointly with volume, giving four bar states: MFI up with volume up ('green', a participated move), both down ('fade', a dying market), MFI up with volume down ('fake', movement without backing), and MFI down with volume up ('squat', heavy volume producing little range). MetaTrader's standard implementation paints these green, brown, blue and pink, which is why the states are often called by color.

The squat draws the most attention: it is effort without result, a battle at one price that Williams argued often appears near turns and breakout points, without itself saying which way things resolve. In that sense BW MFI compresses Wyckoff-style volume reading into a single per-bar ratio, a mechanical cousin of tools like [volume divergence](https://www.luxalgo.com/library/concept/volume-divergence/) that compare participation against progress.

## How to identify BW MFI bar states on a chart

The index ships with most platforms as a color-coded histogram; classifying a bar takes two comparisons:

1. Compute or display (high minus low) divided by volume for each bar; ignore the absolute number and track whether it rose or fell from the prior bar.
2. Check whether volume rose or fell over the same bar; the two directions combine into one of the four states: green, fade, fake or squat.
3. Scan for squats after an extended leg or at a level you already care about, such as a prior [point of control](https://www.luxalgo.com/library/concept/point-of-control/) or a range boundary; a squat in dead mid-range means far less.
4. Treat strings of the same state as the message, not single prints: consecutive green bars describe a facilitated trend, repeated fades a market losing its audience.
5. Confirm with price structure on the following bars, since no state carries direction on its own.

## How it's calculated

BW MFI measures how much price range each unit of volume produced on a bar.

```
MFI_t = (H_t - L_t) / V_t
Green: MFI_t > MFI_{t-1} and V_t > V_{t-1}
Fade: MFI_t < MFI_{t-1} and V_t < V_{t-1}
Fake: MFI_t > MFI_{t-1} and V_t < V_{t-1}
Squat: MFI_t < MFI_{t-1} and V_t > V_{t-1}

  MFI_t: Market Facilitation Index value of bar t
  H_t: high of bar t
  L_t: low of bar t
  V_t: volume of bar t
  t: bar index
```

Defined by Bill Williams in Trading Chaos; it is unrelated to the volume-weighted Money Flow Index despite the shared MFI abbreviation.

The raw value depends on the instrument's price scale and volume units, so only the bar-to-bar comparison is read; some platforms multiply it by a fixed constant for display.

The four states above are Williams' green, fade, fake and squat windows, usually drawn as bar or histogram colors.

## How traders use it

- Classifying bars during a move: strings of green bars support continuation, while a squat after an extended leg warns that the move is meeting genuine opposition.
- Fading unsupported pushes: a fake bar, range expanding while volume shrinks, suggests the move lacks participation and is vulnerable to retracing.
- As context inside Williams' framework: he read BW MFI alongside his Alligator and fractals rather than as a standalone trigger, and most modern uses keep it as a filter, not a signal.
- Judging breakouts: green bars through a boundary show the move is being facilitated, the same question asked by [volume at breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/), while a squat right at the boundary warns the push is meeting a wall of opposing orders.
- Separating fades from session lulls: because volume ebbs on a schedule, some traders sanity-check fade states against [relative volume](https://www.luxalgo.com/library/concept/relative-volume/) to avoid reading an ordinary lunchtime lull as a dying trend.

## BW Market Facilitation Index vs. related volume tools

- **Money Flow Index** (https://www.luxalgo.com/library/concept/money-flow-index/): The Money Flow Index is a 0-100 oscillator of volume-weighted typical price, read for overbought and oversold conditions. BW MFI has no fixed scale and grades range earned per unit of volume; the shared acronym is the only overlap.
- **OBV** (https://www.luxalgo.com/library/concept/obv/): OBV accumulates volume by close direction to track cumulative pressure over time. BW MFI ignores direction entirely and grades each bar's efficiency, so the two answer different questions and are sometimes read together.
- **Volume Delta** (https://www.luxalgo.com/library/concept/volume-delta/): Volume delta splits a bar's volume by aggressor to show who was pressing; BW MFI compares total volume against range to show what the pressing achieved. A squat with heavy one-sided delta is a sharper absorption read than either alone.

## FAQ

### Is the Market Facilitation Index the same as the Money Flow Index?

No, they only share the MFI acronym. Bill Williams' Market Facilitation Index is range divided by volume, a per-bar efficiency measure with no fixed scale. The Money Flow Index is a 0-100 volume-weighted oscillator, similar in spirit to RSI, used for overbought and oversold readings. Platforms usually label them BW MFI and MFI to separate them.

### What does a squat bar signal?

A squat is a bar where volume rises but range per unit of volume falls: heavy trade producing little progress. Williams argued it marks a fierce battle between buyers and sellers and often appears close to meaningful turns or breakouts. It flags that a resolution may be near without predicting direction, so it is paired with structure or trend tools.

### What are the four states or colors of the BW MFI?

Green: MFI and volume both rising, a participated move. Fade (brown): both falling, interest draining away. Fake (blue): MFI up on falling volume, movement without backing. Squat (pink): volume up while MFI falls, heavy trade going nowhere. The colors follow MetaTrader's standard implementation, and other platforms use similar palettes.

### What does a fake bar mean?

A fake is range expanding while volume contracts: price travels but few participants are paying up to move it. Williams read it as a move without fuel, prone to retracement once the thin push exhausts, which is why chasing fakes is the specific mistake this state exists to flag. Confirmation still comes from the following bars.

### Does BW MFI work with forex tick volume?

It computes fine, since tick volume substitutes for traded volume, but the input is one broker's activity count rather than market-wide size. The four states remain internally consistent on that feed, which is why the index stays popular in MetaTrader forex use; just avoid treating the values as true transacted volume.

### Is the BW MFI a buy or sell signal on its own?

No. The four states describe participation and efficiency, not direction. Williams read the index inside his broader framework, and modern practice keeps it as a filter: a squat, for example, becomes interesting at a key level and sharper still when paired with [volume delta](https://www.luxalgo.com/library/concept/volume-delta/) to see which side was pressing.

## Implementations in the Library

- Bill Williams Market Facilitation Index (LuxAlgo): https://www.luxalgo.com/library/indicator/bill-williams-market-facilitation-index/

## Related concepts

- Relative Volume: https://www.luxalgo.com/library/concept/relative-volume/
- Volume Spike: https://www.luxalgo.com/library/concept/volume-spike/
- Volume at Breakout: https://www.luxalgo.com/library/concept/volume-at-breakout/
- Volume Dry-up: https://www.luxalgo.com/library/concept/volume-dry-up/
- Volume Oscillator: https://www.luxalgo.com/library/concept/volume-oscillator/
- PVO: https://www.luxalgo.com/library/concept/pvo/
- Up/down Volume Ratio: https://www.luxalgo.com/library/concept/up-down-volume-ratio/
- Pocket Pivot: https://www.luxalgo.com/library/concept/pocket-pivot/
- Volume Divergence: https://www.luxalgo.com/library/concept/volume-divergence/
- Better Volume Classifications: https://www.luxalgo.com/library/concept/better-volume-classifications/

---

Source: https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/