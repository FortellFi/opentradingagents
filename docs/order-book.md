# Order book check and book recorder

Both are off by default. With both off, no order book is read and every order and request is
what it was before they existed (`tests/test_book_check.py::test_off_sends_the_same_orders_and_makes_no_request`).

## Where the book comes from

`dashboard/orderbook.py` is venue-neutral. A price source registers a reader; an adapter names the
book its orders fill against in `BOOK_SOURCE` and maps a symbol with `book_market`. A venue
without one has no book: the check says "no order book for this venue" and changes nothing.

Phoenix is the first source (`dashboard/providers/phoenix.py`):

- `GET https://perp-api.phoenix.trade/v1/view/orderbook/{symbol}`: public, no key. `bids` and
  `asks` are `[price, size]`, price in USD and size in base units (BTC, shares, ounces), every
  level shown (about 450 for BTC, about 90 for a stock). The only time it carries is `slot`, the
  Solana slot; there is no clock time and no open interest.
- Trading hours: `GET /v1/market/{symbol}/next-market-calendar-transition` gives `currentState`
  (`open` or `afterHours`) and the next change; a market with no hours (crypto) answers 404
  `market_calendar_not_configured`. The answer is kept until the next change (a day for a market
  with no hours), about one request per market per open or close. Out of hours Phoenix prices from
  its own oracle and caps fills to a band around the last outside price, so the book is real but
  quotes around that price; the check says so.
- Stale: a book more than 30 s behind the newest slot seen in the last 10 minutes (at the slowest
  normal slot pace), or one whose slot has not moved for 30 s, is stale and never used.
- Every read goes through the same back-off record and shared request budget as the candles, with
  its own short time limit; a 429 sets the back-off for every Phoenix reader.
- At a candle close every watched market reads its candles in the same second. The read before an
  entry goes first for the next budget token, and while the check is on 2 tokens of the burst of 5
  are kept for it (candle reads get the other 3, then the same 30 a minute as before). The total
  rate and burst do not change. At most 10 entry reads a minute go first, so candle reads are never
  starved. An entry read may wait up to 10 s for a token; only then is the book "cannot be read".
  With the check off nothing is kept and candle reads are exactly as before. While it is on, a candle
  read that comes in the same seconds as an entry read can wait a few seconds longer for its token.

The Fortell adapter trades Phoenix perps, so its orders are checked against Phoenix's book.

## The check

Just before a new entry is sent (first send only; a retry after a proven no-fill is not looked at
again), one read gives the spread, the average price this order's size pays walking the book, the
cost of that against the middle price, and the dollars within the depth band on the side it takes.

| Setting | Default | Why |
| --- | --- | --- |
| `mode` | `off` | off for everyone until chosen; `watch` first shows what it would do |
| `max_cost_bps` | 20 | four times the 5 bps of slippage a backtest charges on most venues |
| `max_cost_share_of_risk` | 0.10 | a fill costing a tenth of the stop distance makes the trade 10% worse at any size |
| `max_cost_usd` | none | the two above already scale with the order |
| `spread_multiple` | 3 | three times the usual width is a book that stepped back, not noise (spreads under 5 bps never count) |
| `max_spread_bps` | 50 | always holds, whatever is usual for the market; only a broken or empty book passes it |
| `depth_band_bps`, `min_depth_multiple` | 50, 3 | the order takes at most a third of what rests within 0.5% |
| `unreadable` | `refuse` | fail closed like every entry check; an outage then stops new entries on that venue |
| `timeout_s` | 2 | a read took about 0.5 s in tests |

The cost limit is the smaller of `max_cost_bps` of the order, `max_cost_share_of_risk` of the
trade's own risk, and `max_cost_usd`. The usual spread is the median of recorded snapshots over 14
days in the same kind of session (in hours or out), once there are 24. It can only make the spread
limit tighter: with the recorder off, or too few snapshots, `max_spread_bps` alone counts.

Extra time and requests per entry while on: one book read (about 0.5 s, at most `timeout_s`), plus
the trading-hours read when its kept answer has run out, plus up to 10 s of waiting for room in the
shared request budget. The read is taken before the engine's lock (`Trader.handle_signal`,
`Trader.decide`), so exits, stops, targets, closes and the kill switch never wait for it; nothing in
the check reads the network while the lock is held. A signal that first closes a position (a reversal,
or a short for a strategy that only buys) closes it before the book is read.

After the read the entry goes through every check as always, so what changed during the read wins: a
kill switch or a stop of new trades refuses it, and a strategy that was set to Ask or Off, removed, or
switched to another version sends nothing, and Activity says so. A refused entry is not retried and
not looked at again: one look, refused, and said so.

The journal keeps `book_check` on the `opened` row: the expected average price and cost, the
middle, and `real_cost_usd` from the real fill, so the check can be proven right or wrong later. A
refused, missed or failed entry keeps it too.

A setting file that cannot be read means `block` with the default limits, and the status says so.

Backtests cannot replay it: past books are not known for these markets, and a backtest says so.

## The recorder

One snapshot a market at a fixed time each hour (7 s past the hour, the markets 3 s apart), while
the dashboard runs. Markets: those the strategies run on, or a named list, at most 50 (100 at
most). It leaves 2 tokens of the shared budget for trading and waits, gives up after 10 minutes as
a `busy` gap, and pauses on a rate limit. Requests a day: markets x 24, plus at most 2 trading-hours
reads a market (1,300 at most for 50 markets).

Files: `~/.opentradingagents/book-history/<source>/<market>/<YYYY-MM>.csv`, finished months as
`.csv.gz`. About 0.75 MB a market a year, 37 MB a year for 50 markets; 200 MB cap with a warning
from 80%; month files older than 24 months are deleted.

Columns: `known_ms, seq, session, bid, ask, mid, spread_bps, bid_10, ask_10, bid_25, ask_25, bid_50,
ask_50, bid_100, ask_100, bid_200, ask_200, levels_bid, levels_ask, open_interest, gap, gap_to_ms`.
`open_interest` is empty: the book read does not carry it. A gap row has `gap` (why) and `gap_to_ms`.

Reading it back:

```python
from dashboard import book_record
h = book_record.history("phoenix", "BTC", start_ms=..., end_ms=...)
usable = [r for r in h["rows"] if r["known_ms"] <= t]   # only what was known at time t
h["gaps"]                                              # [{"from_ms", "to_ms", "why"}]
```

Nothing builds strategy inputs from it yet.

## Commands and routes

```
opentradingagents book SYMBOL [--order-usd N ...] [--source S] [--connection C]
opentradingagents book-check [--mode off|watch|block] [--max-cost-bps N] [--max-cost-share F]
                             [--max-cost-usd N | --no-cost-usd] [--spread-multiple F]
                             [--max-spread-bps N] [--depth-band-bps 10|25|50|100|200]
                             [--min-depth-multiple F] [--unreadable refuse|allow] [--timeout S]
                             [--history] [--now --symbol S --order-usd N --risk-usd N]
opentradingagents book-record status|on|off|size|markets [SOURCE:MARKET ...] [--strategies]
                              [--cap N] [--every 15|30|60] [--size-cap-mb N] [--keep-months N]
```

`GET /api/book-check` and `GET /api/book-record` read local files only. `POST /api/book-check` makes
the check stricter for any caller and looser only for the page (403 with the next step otherwise).
`POST /api/book-record` changes the recorder; it never touches trading.

On the dashboard the check is a card on Your profile, and the recorder is a card on the Data page.
