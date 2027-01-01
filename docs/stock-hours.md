# Stocks that trade around the clock

A tokenised stock trades 24/7, but the real US market is closed at night, on weekends and on
holidays. Its price then barely moves, and moves again all at once when that market opens. Three
parts of the tool know this. Nothing here touches crypto, commodities, FX, or daily candles from a
cash exchange: a market whose price source states no hours gets the same numbers as before.

## Whose hours

`sessions.py` knows no venue. A price source says which hours a market follows (`calendar(symbol)`,
see `data.py`): Phoenix and Fortell for their 56 stock and ETF markets, trade.xyz for its US ones,
each with its own time when outside prices start. A source of your own may define the same function.
One rule gives every edge: a trading day brings outside prices from the evening before until 20:00
ET, or until its early close at 13:00; a day with no cash session brings none. The tests check that
against every date Phoenix's own calendar lists. Daylight saving comes from the zone itself, or from
the written US rule on a computer with no zone data.

### Where the holidays come from, and when they run out

NYSE's holidays and early closes are in `dashboard/eventdata/us_market_hours.json` (3 KB), from 1
January 2025 to 31 December 2029. The file names its source: NYSE's published calendar, which goes to
2029. Nothing is fetched. Outside those five years weekends and daily hours still work, but no holiday
is known:

| | Before 2025 or after 2029 |
|---|---|
| `market_open` and `atr_active` | A weekday holiday counts as open |
| Stop at the US open | A stop on a weekday holiday can be charged as if the market opened |
| The line beside a trade | Not shown after the last day: it would be a guess |

To extend it, add the new dates and move `to`. NYSE publishes them a few years ahead.

## An ATR that ignores closed hours

Weekend candles shrink a 14 candle ATR to a median 0.38 of its size by Monday, so the next stop sits
too close and the size is too big just before the real open. In a strategy:

```yaml
inputs: [market_open]
```

```python
from dashboard.indicators import atr_active
a = atr_active(candles, 14)[-1]
```

`market_open` is how much of a candle had outside prices, 0 to 1. A candle less than half open is
left out of the average. Every other candle keeps the true range it has in a plain ATR, so the first
open candle is measured from the candle just before it: the jump at the reopening counts in full,
once, because a stop can meet it. The slow weekend drift is not added on top: no single candle made
it. Nights stay in: outside prices exist then and a normal night is part of every day. An existing
strategy changes only when its own files do.

## A stop hit at the US open

In a backtest or a new paper run, a stop hit inside the candle that holds the 09:30 ET open fills up
to **0.25 R past the stop**, so the trade loses 1.25 times the plan. It is its own cost line.

Measured on 18 Phoenix stock markets, June to December 2026, 1889 opens, a stop 2 ATR away with the
ATR of the last cash close. In 116 of them the opening hour closed beyond the stop:

| Past the stop, in R | |
|---|---|
| Median | 0.25 |
| 95% range of the median | 0.18 to 0.30 |
| Middle half | 0.10 to 0.52 |
| One in ten | 0.83 or more |
| Mean | 0.36 |
| First two thirds, then the last third held back | 0.27, then 0.19 |

* The candle limits it: a fill is never worse than the worst price that candle shows.
* A candle that opens beyond the stop fills at its open and pays nothing more. Candles that start
  exactly at 09:30 (1m, 5m, 15m, 30m) show the jump themselves, so no flat number is used on them.
* The hour's close stands in for the real fill. A candle does not say when inside it the stop was hit.
  On 4h candles, 46 of 76 charged stops on three large stocks were first touched in the opening hour, and
  46/76 of the mean of 0.36 R is about 0.22 R, so 0.25 R is close to fair there. On 1h candles nearly
  every charged stop is one at the open, so they may be charged a little too little.

The setting is `execution.open_stop_extra_r` in `config.yaml` (0.25; `0` or `off` charges none), or
`--open-stop-cost R` for one backtest. The number is kept with the run (`costs.open_stop`), an older
run of such a market is marked as made without it. A test plan keeps the number too, and a run that
uses another one says so. A paper run keeps the number it started with; one that started
before this cost existed is never charged it. A live order is never touched.

It is charged once. The slippage of a stop comes on top of the worse price, as on every stop, and when that
slippage is measured from your own fills, the stops that filled in the candle of the open are left out of
the mean: they are this cost, not the usual slippage. `costs.charged_usd` has it on its own line.

Where it is charged, always by the same function:

| Result | Open cost |
|---|---|
| Backtest, `--holdout`, walk-forward, pooled run, nearby check, random entries | Charged: the same engine and the same rule |
| Paper | Charged from the start of each new run, at the number it started with |
| Strategies the news check held back | Charged, at the setting now: worked out afresh each time |
| Live strategy card, live vs backtest | Charged on the simulated side only. Signals and exit times do not move |
| What if | Charged on new outcomes. A finished one saved before is kept and marked |
| Odds, floor odds, losing streaks | They draw on saved trades, so they have it when the run has it. They do not say when that run is older |
| Variants, lessons, shared reports | They only read saved runs |
| Ranked-market strategies | Not needed: they trade to weights and have no stop |
| Why-few funnel | Not needed: it counts entries, no simulated stop |
| Practice run | Not needed: a real order at the venue, with its real fill |

## Beside an open trade

"US market opens Mon 8:00 PM", "US market open now, closes Tue 2:30 AM" or "US market closed for
Christmas, opens Mon 8:00 PM", in your own time zone: under the market in the Positions table, the
Desk and a strategy's live page. `opentradingagents trading` and `paper` carry it as `market_hours`,
with the times in UTC beside the sentence.
