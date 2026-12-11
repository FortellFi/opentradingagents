# Day-type Taxonomy

A Volume & Order Flow concept (Market profile / auction theory) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is the day-type taxonomy?

The day-type taxonomy is the Market Profile classification of trading sessions by how far and how convincingly price extends beyond the [initial balance](https://www.luxalgo.com/library/concept/initial-balance/), the range of the first hour. The canonical set, developed from Peter Steidlmayer's profile work at the CBOT and elaborated in James Dalton's teaching material, includes the trend day, the normal day, the normal variation day, the neutral day, and the neutral extreme day, with the non-trend day and the double-distribution trend day as common additions.

Each type encodes a different balance of conviction. A normal day sets a wide initial balance that contains the whole session, with rotational two-sided trade inside it. A normal variation day extends the initial balance meaningfully on one side, roughly doubling it, as one-sided activity takes over mid-session. A trend day opens with a narrow initial balance and extends relentlessly in one direction, closing near the extreme with little rotation. A neutral day extends beyond the initial balance on both sides, signaling genuine two-sided conflict; if it then closes near one extreme it is a neutral extreme day, and if it closes mid-range it reflects unresolved balance.

Traders care because the day type shapes which tactics tend to work. Fading extremes tends to pay on normal and neutral days and to fail badly on trend days; joining strength tends to work on trend days and to bleed on rotational ones. Since the type only becomes certain in hindsight, the practical skill is recognizing the developing type as early as possible from the open, the initial balance width, and the character of range extensions.

## How to identify the developing day type

Classification builds through the session; the open and first hour carry most of the early evidence.

1. Judge the open first: conviction-driven [open types](https://www.luxalgo.com/library/concept/open-types/) such as an open-drive lean toward trend or normal variation days, while quiet in-range opens lean rotational.
2. Measure the initial balance after the first hour. A wide first hour suggests a normal day whose extremes may hold; a narrow one leaves the session unresolved and raises trend-day odds.
3. Watch range extension. No extension points to a normal or non-trend day; one-sided extension to normal variation or trend; extension on both sides defines a neutral day.
4. Grade the extension's character: sustained [one-timeframing](https://www.luxalgo.com/library/concept/one-timeframing/), with each period holding above the prior period's low (or below its high), marks trend conditions, while extensions that immediately retrace mark rotation.
5. Use the close to finalize: closes at the extreme confirm trend or neutral extreme days; mid-range closes confirm balance.

## How traders use it

- Tactic selection is the core use: rotational day types favor fading the edges of the developing range and the [value area](https://www.luxalgo.com/library/concept/value-area/), while trend days demand joining pullbacks and forbid counter-trend fades.
- Risk scaling: many intraday traders cut size or stand aside once a trend day is recognized against their preferred mean-reversion style, since trend days account for a large share of fade-strategy losses.
- Next-day context: the type just completed shapes expectations, for example trend days are often followed by balancing sessions, and neutral days flag unresolved two-sided interest likely to continue.
- Statistical framing: traders track the frequency of each type in their market, since trend days are a minority of sessions in most instruments, which justifies rotational tactics as the default until proven otherwise.
- With honest limits: real sessions blur categories, the classification is only certain at the close, and mechanical definitions of extension multiples vary between authors, so the taxonomy is a lens rather than a signal.

## Day types vs related classifications

- **Profile Shape Taxonomy** (https://www.luxalgo.com/library/concept/profile-shape-taxonomy/): Profile shapes (P, b, D, B profiles) classify the finished distribution of the session, while day types classify the sequence of how the session traded relative to its initial balance. They usually agree but describe different dimensions.
- **Open Types** (https://www.luxalgo.com/library/concept/open-types/): Open types classify only the first minutes of trade. They are the earliest input into the developing day type, not a substitute for it.
- **Balance vs Imbalance** (https://www.luxalgo.com/library/concept/balance-vs-imbalance/): Balance versus imbalance is the timeframe-agnostic version of the same question. The day-type taxonomy applies it specifically to a single session's structure around the initial balance.

## FAQ

### How early can I know the day type?

With confidence, only at the close. In practice the open type and initial balance width give a usable lean within the first hour, and the first range extension usually settles it, but early classifications are frequently revised.

### What is the difference between a normal day and a normal variation day?

A normal day's initial balance contains the whole session. A normal variation day extends beyond it on one side, commonly by around the width of the initial balance itself, as one side takes control mid-session.

### How common are trend days?

They are a minority of sessions in most liquid markets, which is exactly why they are dangerous: rotational habits work most days and then fail badly on the trend day.

### What does a neutral day tell me?

Range extension on both sides means both timeframes were active and neither won cleanly. A close on an extreme (neutral extreme) hands a directional edge into the next session; a mid-range close signals continued balance.

## Implementations in the Library

- Day-type Taxonomy (LuxAlgo): https://www.luxalgo.com/library/indicator/day-type-taxonomy/

## Related concepts

- Auction Market Theory: https://www.luxalgo.com/library/concept/auction-market-theory/
- Initial Balance: https://www.luxalgo.com/library/concept/initial-balance/
- TPO Profile: https://www.luxalgo.com/library/concept/tpo-profile/
- Single Prints: https://www.luxalgo.com/library/concept/single-prints/
- Poor High/poor Low: https://www.luxalgo.com/library/concept/poor-high-poor-low/
- Unfinished Auction: https://www.luxalgo.com/library/concept/unfinished-auction/
- Excess: https://www.luxalgo.com/library/concept/excess/
- Balance vs Imbalance: https://www.luxalgo.com/library/concept/balance-vs-imbalance/
- Rotation Factor: https://www.luxalgo.com/library/concept/rotation-factor/
- One-timeframing: https://www.luxalgo.com/library/concept/one-timeframing/

---

Source: https://www.luxalgo.com/library/concept/day-type-taxonomy/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/