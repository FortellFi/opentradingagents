# RTH vs ETH

Also known as: Globex vs pit hours.
A Time, Sessions & Seasonality concept (Sessions) in the LuxAlgo Library, with 1 indicator implementation, ready to run on [Vela](https://vela.luxalgo.com/chart), our next-generation charting platform.

## What is RTH vs ETH?

RTH vs ETH is the split between Regular Trading Hours, the official cash session (9:30am to 4:00pm ET for US equities, with index futures' RTH conventionally aligned to it), and Extended or Electronic Trading Hours: the overnight Globex session in futures, pre-market and after-hours in stocks. The older shorthand was pit hours versus Globex. Participation differs sharply between the two: RTH carries the bulk of institutional volume, while ETH is thinner, so overnight moves happen on less volume and can be easier to push and quicker to reverse.

The split is a legacy of market structure. Until the early 1990s futures traded only while the exchange floor was open, so the pit session defined the trading day. CME launched its Globex electronic platform in 1992, extending futures into the night, and US equities gained ECN-driven pre-market and after-hours trading later that decade. An S&P 500 futures contract now trades roughly 23 hours a day on weekdays, yet the old floor schedule survives as the RTH convention because the cash market it tracks still runs 9:30am to 4:00pm ET, with opening and closing auctions anchoring institutional flow to those times.

The split matters because reference levels are convention-dependent. VWAPs, opening ranges, profiles, and high/low statistics all change depending on whether they are computed on RTH-only or full 24-hour data, and overnight ETH levels such as the Globex high and low form their own reference set heading into the day session.

Participation drives everything downstream. Because RTH concentrates institutional volume, statistical work from [time-of-day effects](https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/) to [session high and low timing](https://www.luxalgo.com/library/concept/session-high-low-statistics/) is usually computed on RTH data, and mixing conventions quietly corrupts such studies. Much of the calendar also lands inside ETH: major US economic releases at 8:30am ET print an hour before the equity open, so [macro event days](https://www.luxalgo.com/library/concept/macro-event-days/) often do their first repricing on thin overnight books. The boundaries themselves breed distinct behavior, which is why [open and close effects](https://www.luxalgo.com/library/concept/session-open-close-behaviors/) are studied as a topic of their own.

## How to see the RTH/ETH split on a chart

Futures charts make the comparison direct; the session choice lives in chart or symbol settings.

1. Load an index futures chart with full ETH data, then switch to an RTH-only template: bars between 4:00pm and 9:30am ET disappear and net overnight movement reappears as gaps.
2. Mark yesterday's RTH high, low, and close, then separately mark the overnight (Globex) high and low; the two sets rarely coincide.
3. Anchor a VWAP or opening range from the 9:30am RTH open and again from the 6:00pm Globex open, and compare the levels; the difference is the convention at work.
4. Before trading any published level, ask which session built it; an RTH-only value area will not line up with a 24-hour chart.

## How traders use it

- Choosing and keeping a convention: building a volume profile or session VWAP on RTH-only data to match cash-session structure, or on full ETH data to capture the whole auction, and not mixing the two mid-analysis.
- Reading overnight inventory at the open: where ETH traded relative to the prior RTH close frames the opening gap and whether early trade is likely to correct an overnight extreme; a tendency, not a rule.
- Treating ETH extremes as references: overnight highs and lows are widely watched levels the day session frequently tests, which makes them natural planning spots rather than automatic trade triggers.
- Defining the opening range: [opening range and ORB](https://www.luxalgo.com/library/concept/opening-range-and-orb/) conventions almost always start from the RTH open rather than the Globex open, so the session choice silently decides where the range sits and how wide it is.
- Splitting return research: separating overnight close-to-open moves from intraday open-to-close moves is the ETH/RTH boundary applied to returns, and studies of [day-of-week effects](https://www.luxalgo.com/library/concept/day-of-week-effects/) can change materially depending on which leg they include.

## RTH vs ETH vs related session concepts

- **Trading Sessions** (https://www.luxalgo.com/library/concept/trading-sessions/): The global session map divides the day by when Asia, London, and New York participants are active. RTH vs ETH divides it by one exchange's official schedule; a single overnight Globex stretch spans several global sessions. Different lenses for different questions.
- **Opening Range & ORB** (https://www.luxalgo.com/library/concept/opening-range-and-orb/): Opening-range techniques consume the convention rather than define it: the range is measured from a session open, so the RTH or ETH choice determines where it starts. One is the data convention, the other a method built on top.
- **Session High/low Statistics** (https://www.luxalgo.com/library/concept/session-high-low-statistics/): Statistics on when the day's extremes form only mean something once the session is pinned down; computed on 24-hour data they answer a different question than on RTH-only data. The session choice is the denominator of every such figure.

## FAQ

### Should futures charts use RTH or ETH data?

It depends on what your references are built from. RTH-only charts match cash-session profiles, pit-era levels, and most equity-index statistics; full ETH charts show the overnight auction and levels that day-session charts miss. Many traders keep both views. The only real error is computing a level on one convention and then trading it against the other.

### Why do prices move differently in extended hours?

Fewer participants are active, so order books are thinner, spreads are wider, and a given order moves price further than it would during regular hours. News released outside the cash session lands on this thin liquidity, which is why overnight reactions can look outsized and then get reassessed once full RTH participation returns.

### What hours count as RTH and ETH in US markets?

For US stocks, RTH runs 9:30am to 4:00pm ET, with pre-market commonly starting at 4:00am and after-hours running to 8:00pm depending on broker and venue. CME equity index futures trade from 6:00pm ET to 5:00pm ET the next day with a one-hour maintenance halt, and their RTH convention aligns to the cash session.

### What are the Globex high and low?

The highest and lowest prices printed during the overnight electronic session, before the cash open. Traders mark them because the following RTH session frequently trades back to them and reacts there, and because they frame the opening gap. They are reference levels to plan around, not signals by themselves.

### Why do RTH-only futures charts show gaps when the contract trades overnight?

The RTH template hides the overnight bars rather than deleting the trading. The contract kept printing through the night, but the chart resumes at the next 9:30am open, so net overnight movement appears as a gap. That view matches the cash market and the gap statistics defined on RTH opens and closes.

## Implementations in the Library

- RTH vs ETH (LuxAlgo): https://www.luxalgo.com/library/indicator/rth-vs-eth/

## Related concepts

- Trading Sessions: https://www.luxalgo.com/library/concept/trading-sessions/
- Intraday Time-of-day Effects: https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/
- Session High/low Statistics: https://www.luxalgo.com/library/concept/session-high-low-statistics/
- Session Open/close Behaviors: https://www.luxalgo.com/library/concept/session-open-close-behaviors/
- Futures Roll Dates: https://www.luxalgo.com/library/concept/futures-roll-dates/
- Expiration Effects: https://www.luxalgo.com/library/concept/expiration-effects/
- Overnight vs Intraday Returns: https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/

---

Source: https://www.luxalgo.com/library/concept/rth-vs-eth/ (LuxAlgo Library, the encyclopedia of trading & technical analysis). Free to use with attribution: https://www.luxalgo.com/library/license/