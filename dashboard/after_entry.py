"""After the entry: where was the price one candle later, and one day later?

A strategy loses in two ways. Its entry is weak: the price goes against it right away. Or its exit is bad: the price first goes
its way, and then the trade gives it back. The result of a trade does not tell the two apart. This looks at each entry alone, live
trades and paper trades apart, and measures how far the price went for the trade, as "$ for each $1 risked": the way from the fill
to the first stop is the $1.

**What is measured** (``look``)

* from the real fill (live) or paper's own fill, never from the signal's price;
* **one candle later** and **one day later**: at the close of the first candle that ends then. The trade may be closed by that
  time: the price goes on counting, since the question is the entry;
* **at most our way and against us** before the exit, and what the trade itself brought.

**Three traps**

* *Drift.* In a rising market every long looks good. So each move is compared with ``any moment``: entering at every candle of the
  same market, on the same side, over the same period, for the same time and with the same slippage. Only the difference counts.
* *One move, many trades.* Entries of one market within one day share the price that follows, markets that move together share it
  too (``effective_bets``), and trades of one week count together in the uncertainty (``late_entry.spread``). Under
  ``late_entry.MIN_SEPARATE`` separate trades nothing is said: the move after one entry is about as large as the $1 itself, so the
  average of 12 is off by some $0.30 either way, more than any entry is worth, and that of 30 by about $0.18.
* *The fill's own candle.* A live fill falls inside a candle, and the high and low of that candle may lie before it. So only its
  close counts, and the way "at most" is a least: it can have been more, never less. The candle of the exit counts to the exit only.

Left out and counted: an entry without a stop, one whose prices are not there (too old, or a hole in the candles) and one whose fill
is not near its candle's prices (another market's prices). Where the market was closed at that time, the next candle counts, up to
``CLOSED_DAYS``. An entry whose day is not over yet waits.

**The answer** (``judge``): *weak entry*, *bad exit*, *entry and exit do their work*, *costs take it*, or *cannot tell yet*. How often it
is right on made-up markets: ``tools/entry_check.py`` and ``tools/entry_check.json``.

It measures only: no trade, size, limit or verdict reads it. ``refresh`` does the reading, on a slow thread of its own or for the
command line, a few markets at a time, and keeps what it found in ``after_entry.json``; ``build`` reads files only.
"""
import bisect
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import backtest, data, effective_bets, pooled, ratelimit, state
from .late_entry import MIN_SEPARATE, Z_FIRST, mean, spread, sure
from .plain_words import per_dollar

FILE = "after_entry.json"
DAY_MS = 86_400_000
#: A market that keeps hours may be closed this long over a long weekend; a longer gap is a hole in the prices.
CLOSED_DAYS = 4
#: The period "any moment" is measured over: the time of the trades themselves, and never less than this.
LEAST_DAYS, LEAST_CANDLES = 30, 200
#: As in slippage.py: a fill further than this share of its stop distance outside its candle belongs to other prices.
FILL_TOLERANCE = 0.25
#: A fill this soon after a candle opened, in ms, is taken as at its open (never more than half a candle): a tenth of the candle, within these.
NEAR_OPEN = (120_000, 300_000)
#: Two looks (a candle, a day) at one question: each is asked for more than one alone would be.
Z_TWO = 1.96
#: An entry that brings less than this for each $1 risked is no better than any moment, for what a trade costs.
WORTH = 0.15
MAX_BARS = 5000
PAPER_EVERY = 3600           # a paper track is a replay: not more often than this
KEEP_ENTRIES = 50
MEASURES_ONLY = "This only measures. It changes no trade, no size and no setting."
WORDS = {"weak_entry": "Looks like a weak entry", "bad_exit": "Looks like a bad exit", "both_work": "Entry and exit do their work",
         "costs": "Costs take what it makes", "cannot_tell": "Cannot tell yet"}
KINDS = ("live", "paper")
#: A page asked and something is missing: the slow thread looks now and not at its next turn.
asked = threading.Event()


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


# ================================================================== one entry

class Prices:
    """The candles of one market, ready for many looks."""

    def __init__(self, candles: List[dict], timeframe: str):
        self.c, self.bar = candles, data.timeframe_ms(timeframe)
        self.ts = [c["ts"] for c in candles]
        self.always_open = self._around_the_clock()
        self.wait = self.bar + (0 if self.always_open else CLOSED_DAYS * DAY_MS)
        self.slack = min(max(NEAR_OPEN[0], min(NEAR_OPEN[1], self.bar / 10)), self.bar / 2)
        self._usual: Dict[Tuple[int, int, int], float] = {}

    def _around_the_clock(self) -> bool:
        """Whether this market prints candles all week, read from its usual week, so a hole in the prices does not look like closed hours."""
        if len(self.ts) < 2 or self.bar >= backtest.WEEK_MS:
            return True
        weeks = backtest._window_counts(self.ts, backtest.WEEK_MS, self.bar // 2)
        if weeks:
            return max(weeks) >= 0.97 * backtest.WEEK_MS / self.bar
        return len(self.ts) >= 0.97 * (self.ts[-1] + self.bar - self.ts[0]) / self.bar      # less than a week of them

    def first_after(self, at: int) -> Tuple[Optional[int], bool]:
        """The first candle that says something about a fill at ``at``, and whether the fill fell inside it."""
        i = bisect.bisect_right(self.ts, at) - 1
        if i < 0:
            return None, False
        if at < self.ts[i] + self.bar:
            return i, at > self.ts[i]
        return (i + 1, False) if i + 1 < len(self.ts) and self.ts[i + 1] - at < self.wait else (None, False)

    def ends(self, i: int) -> int:
        return self.ts[i] + self.bar

    def usual(self, lo: int, hi: int, k: int) -> float:
        """The average move over ``k`` candles, as a share of the price, from the open of every candle in ``lo..hi``."""
        key = (lo, hi, k)
        if key not in self._usual:
            # a window across a hole in the prices is longer than it says, so it is left out
            most = (k - 1) * self.bar if self.always_open else None
            got = [self.c[i + k - 1]["close"] / self.c[i]["open"] - 1 for i in range(lo, min(hi, len(self.c) - k + 1))
                   if most is None or self.ts[i + k - 1] - self.ts[i] == most]
            self._usual[key] = mean(got)
        return self._usual[key]

    def period(self, first: int, last: int) -> Tuple[int, int]:
        """The candles "any moment" may start on: the time of the trades, made longer when it is short, backwards first."""
        lo, hi = bisect.bisect_left(self.ts, first), bisect.bisect_right(self.ts, last + DAY_MS)
        least = max(LEAST_CANDLES, int(LEAST_DAYS * DAY_MS / self.bar) if self.always_open else 0)
        lo = max(0, min(lo, hi - least))
        return lo, min(len(self.c), max(hi, lo + least))


def look(e: Dict, p: Prices, period: Tuple[int, int], now_ms: int) -> Dict:
    """One entry. ``e``: ``side``, ``at`` (ms), ``fill``, ``stop`` (the first one), and once closed ``exit``, ``exit_at`` (ms) and ``whole_exit``
    (it closed at the end of that candle). ``slip`` is the usual slippage, a share of the price. Pure."""
    d = 1 if e["side"] == "long" else -1
    fill, stop, at = e["fill"], e.get("stop"), e["at"]
    if stop is None or (fill - stop) * d <= 0:
        return {"status": "no_stop"}
    risk = abs(fill - stop)
    start, inside = p.first_after(at)
    if start is None:
        late = bool(p.ts) and at >= p.ends(len(p.ts) - 1)
        return {"status": "waiting" if late and now_ms - at < p.wait + 2 * p.bar else "no_prices"}
    if start == bisect.bisect_right(p.ts, at) - 1:
        c, room = p.c[start], FILL_TOLERANCE * risk
        if not c["low"] - room <= fill <= c["high"] + room:
            return {"status": "prices_differ"}

    def after(h: int) -> Optional[Dict]:
        """The price ``h`` ms after the fill. None: that time has not come. ``{}``: there is no price then."""
        due = at + h - p.slack
        j = max(start, bisect.bisect_left(p.ts, due - p.bar))
        if j >= len(p.ts):
            return None if now_ms < at + h + p.wait + 2 * p.bar else {}
        if p.ends(j) - due >= p.wait + p.slack:
            return {}
        k = j - start + 1
        usual = p.usual(period[0], period[1], k) * (min(1.0, (p.ends(j) - at) / (p.ends(j) - p.ts[start])) if inside else 1.0)
        return {"move": round(d * (p.c[j]["close"] - fill) / risk, 4),
                "any": round((d * usual - (e.get("slip") or 0.0)) * fill / risk, 4)}
    out: Dict[str, Any] = {"status": "ok", "candle": after(p.bar), "day": after(DAY_MS) if p.bar <= DAY_MS else {}}
    if out["candle"] is None or out["day"] is None:
        out["status"] = "waiting"
    if out["candle"] == {}:
        return {"status": "no_prices"}

    # how far it went, from the fill to the exit and no further
    exit_at, leave = e.get("exit_at"), _num(e.get("exit"))
    until = now_ms if exit_at is None else exit_at + (p.bar if e.get("whole_exit") else 0)
    seen = [0.0]
    for j in range(start, len(p.c)):
        c = p.c[j]
        if p.ends(j) <= until:
            seen += [c["close"] - fill] if inside and j == start else [c["high"] - fill, c["low"] - fill]
            continue
        if c["ts"] <= until and not (inside and j == start):
            seen.append(c["open"] - fill)
        break
    if exit_at is not None and leave is not None:
        seen.append(leave - fill)
        out["result"] = round(d * (leave - fill) / risk, 4)
        # what entering at any moment would have brought in the time it was held
        k = max(1, bisect.bisect_left(p.ts, until) - start)
        out["held_any"] = round((d * p.usual(period[0], period[1], k) - (e.get("slip") or 0.0)) * fill / risk, 4)
    seen = [d * x / risk for x in seen]
    out.update(best=round(max(seen), 4), worst=round(min(seen), 4))
    return out


# ================================================================== many entries

def separate(rows: Sequence[Dict], returns: Dict[str, Dict[int, float]]) -> float:
    """How many entries count on their own: in one market those a day apart (a candle, when candles are longer), and over markets that move
    together only their share (``effective_bets``). ``returns``: daily returns for each market."""
    by: Dict[str, List[Dict]] = {}
    for r in sorted(rows, key=lambda r: r["at"]):
        mine = by.setdefault(r["symbol"], [])
        if not mine or r["at"] - mine[-1]["at"] >= max(DAY_MS, data.timeframe_ms(r["timeframe"])) - 300_000:
            mine.append(r)
    n = sum(len(v) for v in by.values())
    if len(by) < 2:
        return float(n)
    got = effective_bets.effective_bets([{"label": m, "symbol": m, "side": "long", "returns": returns.get(m) or {}} for m in by])
    return n * min(1.0, got["n_eff"] / len(by))


def _above(rows: Sequence[Dict], a: Callable[[Dict], float], z: float) -> bool:
    return len(rows) > 1 and sure([{"r": a(r), "entry_ts": r["at"]} for r in rows], z)


def _at(rows: Sequence[Dict], when: str) -> Optional[Dict]:
    """The average of one horizon, and the range its difference from any moment honestly has."""
    got = [r for r in rows if r.get(when)]
    if not got:
        return None
    diff = [{"r": r[when]["move"] - r[when]["any"], "entry_ts": r["at"]} for r in got]
    better, se = mean([x["r"] for x in diff]), spread(diff)
    known = se != float("inf")
    return {"trades": len(got), "move": round(mean([r[when]["move"] for r in got]), 3), "any_moment": round(mean([r[when]["any"] for r in got]), 3),
            "better": round(better, 3), "low": round(better - Z_TWO * se, 3) if known else None,
            "high": round(better + Z_TWO * se, 3) if known else None, "our_way": sum(r[when]["move"] > 0 for r in got)}


def judge(rows: Sequence[Dict], returns: Optional[Dict[str, Dict[int, float]]] = None) -> Dict:
    """What these measured entries (``look``, with ``symbol``, ``at``, ``timeframe`` and, once closed, ``net``) say about entry and exit. Pure."""
    done = [r for r in rows if r.get("candle")]
    whens = [w for w in ("candle", "day") if any(r.get(w) for r in done)]
    least = min((separate([r for r in done if r.get(w)], returns or {}) for w in whens), default=0.0)
    closed = [r for r in done if r.get("result") is not None]
    result, net = mean([r["result"] for r in closed]), mean([r["net"] for r in closed if r.get("net") is not None])
    enough = least >= MIN_SEPARATE
    out = {"trades": len(rows), "measured": len(done), "separate": round(least), "enough": enough, "candle": _at(done, "candle"), "day": _at(done, "day"),
           "best": round(mean([r["best"] for r in done]), 3) if done else None, "worst": round(mean([r["worst"] for r in done]), 3) if done else None,
           "closed": len(closed), "result": round(result, 3) if closed else None,
           "after_costs": round(net, 3) if any(r.get("net") is not None for r in closed) else None}

    def said(verdict: str, why: Optional[str] = None) -> Dict:
        return {**out, "verdict": verdict, "word": WORDS[verdict], "why": why}
    if not enough:
        return said("cannot_tell", f"only {round(least)} separate trade{'' if round(least) == 1 else 's'} so far, {MIN_SEPARATE} are needed")
    diff = {w: (lambda r, w=w: r[w]["move"] - r[w]["any"]) for w in whens}
    got = {w: [r for r in done if r.get(w)] for w in whens}
    good = [w for w in whens if _above(got[w], diff[w], Z_TWO)]
    against = [w for w in whens if _above(got[w], lambda r, w=w: -diff[w](r), Z_TWO)]
    flat = all(_above(got[w], lambda r, w=w: WORTH - diff[w](r), Z_FIRST) for w in whens)
    if not good:
        # a rule that earns later than in the first day is not called weak: only one that loses, or that earns what the market gave anybody
        nothing = bool(closed) and (net <= 0 or mean([r["result"] - r["held_any"] for r in closed]) <= 0)
        if against or flat and nothing:
            return said("weak_entry", "the price goes against it right after the entry" if against else
                        "after the entry the price does no better than at any other moment")
        return said("cannot_tell", "what it makes comes later than in the first day, so this check cannot judge the entry" if flat and closed else
                    "the prices after the entry are too uneven to say more")
    best = max(good, key=lambda w: mean([diff[w](r) for r in got[w]]))
    both = [r for r in closed if r.get(best)]
    if len(closed) < MIN_SEPARATE:
        return said("cannot_tell", "the entry looks good, and too few of its trades are closed to judge the exit")
    if result <= 0:
        if _above(both, lambda r: r[best]["move"] - r["result"], Z_FIRST):
            return said("bad_exit", "the price first goes its way, and the trades then give it back")
        return said("cannot_tell", "the entry looks good, and why the trades still lose is not clear yet")
    if out["after_costs"] is not None and net <= 0:
        return said("costs", "entry and exit make something, and costs take more than that")
    return said("both_work", "the price goes its way after the entry, and the exits keep part of it")


def says(g: Dict, kind: str) -> str:
    """One group in plain words."""
    if not g["measured"]:
        return f"No {kind} trade can be measured yet."
    x, when = (g["day"], "One day") if g["day"] else (g["candle"], "One candle")
    trades = f"{x['trades']} {kind} trade{'' if x['trades'] == 1 else 's'}"      # those this average is of: a new one has no day yet
    first = f"{when} after the entry the price stood at {per_dollar(x['move'])}, against {per_dollar(x['any_moment']).split(' for')[0]} for entering at any moment ({trades})."
    return f"{first} {g['word']}: {g['why']}."


# ================================================================== the trades to look at

def live_entries(trade_log: List[dict]) -> List[Dict]:
    """Every live entry of a strategy in these journal rows, open or closed."""
    from . import review
    ended = {}
    for t in review.build_trips(trade_log):
        ended[(t.connection, t.symbol, t.opened_at)] = t
    out = []
    for o in trade_log:
        if o.get("event") != "opened" or not o.get("strategy") or o.get("side") not in ("long", "short"):
            continue
        at = _num(o.get("opened_at") or o.get("at"))
        t = ended.get((o.get("connection"), o.get("symbol"), o.get("opened_at") or o.get("at")))
        fill = _num(o.get("entry"))
        if at is None or fill is None or not o.get("symbol"):
            continue
        stop = _num(o.get("initial_stop") if o.get("initial_stop") is not None else o.get("stop"))
        e = {"kind": "live", "strategy": o["strategy"], "symbol": str(o["symbol"]).upper(), "connection": o.get("connection"),
             "account": o.get("account"), "timeframe": o.get("timeframe"), "side": o["side"], "at": int(at * 1000), "fill": fill, "stop": stop}
        if t is not None and t.closed_at is not None:
            planned = abs(fill - stop) * float(t.qty) if stop is not None and _num(t.qty) else 0.0
            e.update(exit_at=int(t.closed_at * 1000), exit=_num(t.exit), net=round(t.pnl / planned, 4) if planned and t.pnl is not None else None)
        e["key"] = f"live|{e['connection']}|{e['symbol']}|{e['at']}"
        out.append(e)
    return out


def paper_entries(track: Dict) -> List[Dict]:
    """The entries of one paper track (``paper.track`` with its trades)."""
    out = []
    for t in track.get("closed") or []:
        e = {"kind": "paper", "strategy": track["strategy"], "symbol": track["symbol"], "connection": None, "account": None,
             "timeframe": track["timeframe"], "side": t["side"], "at": t["entry_ts"], "fill": t["entry"], "stop": t["stop"],
             "since": track["since"], "fingerprint": track.get("fingerprint"), "slip": (track.get("slippage_bps") or 0.0) / 1e4}
        if t["exit_reason"] != "end":
            e.update(exit_at=t["exit_ts"], exit=t["exit"], net=round(t["r"], 4), whole_exit=t["exit_reason"] == "time_limit")
        e["key"] = f"paper|{e['strategy']}|{e['symbol']}|{track['since']}|{e['at']}"
        out.append(e)
    return out


# ================================================================== the store and the reading

def _read() -> Dict:
    try:
        d = state.read_json(FILE, {})
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    return {k: d[k] if isinstance(d.get(k), dict) else {} for k in ("rows", "looked", "returns")}


def _name(e: Dict) -> str:
    """The live entries that are looked at together: one strategy, market and candle length."""
    return f"live|{e['strategy']}|{e['symbol']}|{e['timeframe'] or ''}"


def _final(row: Optional[Dict], e: Dict) -> bool:
    """Nothing more can be learned about this entry."""
    return bool(row) and row["status"] != "waiting" and (row["status"] != "ok" or row.get("exit_at") is not None) and row.get("exit_at") == e.get("exit_at")


def _measure(entries: List[Dict], candles: List[dict], now_ms: int) -> Dict[str, Dict]:
    """One market of one strategy: every entry looked at, against the same period."""
    p = Prices(candles, entries[0]["timeframe"])
    period = p.period(min(e["at"] for e in entries), max(e["at"] for e in entries))
    return {e["key"]: {**e, **look(e, p, period, now_ms)} for e in entries}


def refresh(cfg: Optional[Dict] = None, now: Optional[float] = None, kinds: Sequence[str] = KINDS, strategy: Optional[str] = None,
            symbol: Optional[str] = None, max_markets: Optional[int] = None, pause: float = 0.0, force: bool = False,
            fetch: Optional[Callable] = None, track: Optional[Callable] = None) -> Dict:
    """Look at the entries that still need it, one strategy and market at a time, and keep the result. Never called from a trading
    loop or a page's request. A source that asked for less traffic is left for the next time, so trading goes first. One market
    that fails stops nothing. ``force``: also a paper track that was looked at within the hour."""
    from . import costs, deployments, paper, review, spec, versions, whatif
    cfg, now = cfg if cfg is not None else state.load_config(), time.time() if now is None else now
    now_ms, had = int(now * 1000), _read()
    want = lambda strat, sym: (not strategy or strat == strategy) and (not symbol or sym == symbol.upper())   # noqa: E731
    jobs: List[Tuple[str, str, str, str, List[Dict]]] = []          # the name it is kept under, then what to look at
    if "live" in kinds:
        by: Dict[str, List[Dict]] = {}
        for e in live_entries(review._trade_log(state.home())):
            if want(e["strategy"], e["symbol"]):
                by.setdefault(_name(e), []).append(e)
        jobs += [(g, "live", es[0]["strategy"], es[0]["symbol"], es) for g, es in by.items() if not all(_final(had["rows"].get(e["key"]), e) for e in es)]
    if "paper" in kinds:
        jobs += [(f"paper|{r['strategy']}|{r['symbol'].upper()}", "paper", r["strategy"], r["symbol"].upper(), []) for r in deployments.summary()
                 if r["paper"] and want(r["strategy"], r["symbol"].upper())]
    # the one that waited longest first, so a limit on markets leaves nobody behind
    jobs.sort(key=lambda j: (had["looked"].get(j[0]) or {}).get("at", 0))
    looked, stopped, problems = 0, None, []
    for group, kind, strat, sym, es in jobs:
        seen, n = had["looked"].get(group) or {}, len(es)
        if now < (seen.get("next") or 0) and not (force and kind == "paper") and n == seen.get("entries"):      # nothing new to see yet
            continue
        if max_markets is not None and looked >= max_markets:
            stopped = "more markets follow in the next round"
            break
        if looked and pause:
            time.sleep(pause)
        looked += 1
        try:
            try:
                s = versions.paper_strategy(strat, sym, cfg) if kind == "paper" else spec.get(strat)
            except (spec.SpecError, ValueError):
                s = None
            source = whatif._refresh_source(s, cfg, sym)
            if source and ratelimit.blocked_until(source):
                stopped = f"{source} is busy, so its prices follow later"
                continue
            if kind == "paper":
                candles = (fetch or (lambda src, m, tf, n: paper._candles_for(s, strat, m, cfg)))(source, sym, s.timeframe, MAX_BARS)
                es = paper_entries((track or paper.track)(strat, sym, cfg, candles=candles, with_trades=True))
            else:
                tf = es[0]["timeframe"] or s.timeframe
                es = [{**e, "timeframe": tf} for e in es]
                bar = data.timeframe_ms(tf)
                back = max(LEAST_DAYS * DAY_MS, now_ms - min(e["at"] for e in es)) // bar + LEAST_CANDLES
                candles = (fetch or data.load)(source, sym, tf, int(min(MAX_BARS, back)))
                for e in es:
                    e["slip"] = _slip(costs, cfg, strat, sym, e["connection"])
            if not candles:
                raise ValueError("no candles")
            rows = _measure(es, candles, now_ms) if es else {}
            wait = data.timeframe_ms(es[0]["timeframe"]) / 1000 if es else PAPER_EVERY
            days = pooled._daily_returns(candles[-MAX_BARS:])
            _store(group, rows, {"at": int(now), "entries": n, "next": now + max(wait, PAPER_EVERY if kind == "paper" else 300)},
                   {sym: {str(k): round(v, 5) for k, v in sorted(days.items())[-120:]}})
        except Exception as e:  # noqa: BLE001 - one market must not stop the rest
            problems.append(f"{strat} on {sym}: {type(e).__name__}")
            _store(group, {}, {"at": int(now), "entries": n, "next": now + PAPER_EVERY, "problem": type(e).__name__}, {})
    return {"looked": looked, "markets": len(jobs), "stopped": stopped, "problems": problems, "done": stopped is None}


def _slip(costs: Any, cfg: Dict, strategy: str, symbol: str, connection: Optional[str]) -> float:
    try:
        return float(costs.charge(cfg, strategy, symbol, venue=connection)["slippage_bps"]) / 1e4
    except Exception:  # noqa: BLE001 - the usual cost then, as elsewhere
        return data.DEFAULT_COSTS["slippage_bps"] / 1e4


def _store(group: str, rows: Dict[str, Dict], looked: Dict, returns: Dict[str, Dict]) -> None:
    """Keep one market's rows. What was measured once and is out of the candles' reach now keeps its numbers."""
    with state.exclusive(FILE):
        d = _read()
        for k, r in rows.items():
            old = d["rows"].get(k)
            if r["status"] == "no_prices" and old and old["status"] == "ok":
                continue
            d["rows"][k] = r
        d["looked"][group] = looked
        d["returns"].update(returns)
        state.write_json(FILE, d)


# ================================================================== the report

def _group(rows: List[Dict], waiting: int, kind: str, returns: Dict) -> Dict:
    by = lambda st: sum(r["status"] == st for r in rows)   # noqa: E731
    g = judge([r for r in rows if r["status"] in ("ok", "waiting")], returns)
    g.update(trades=len(rows) + waiting, left_out={"no_stop": by("no_stop"), "no_prices": by("no_prices"), "prices_differ": by("prices_differ")},
             waiting=waiting + by("waiting"))
    return {**g, "says": says(g, kind)}


def build(strategy: Optional[str] = None, symbol: Optional[str] = None, kinds: Sequence[str] = KINDS, account: Optional[str] = "current",
          trade_log: Optional[List[dict]] = None) -> Dict:
    """The answer for a page and the command line, from the files alone. ``account`` (``accounts.scope``) picks the live trades; paper
    has no account. Entries nobody looked at yet are counted in ``catching_up``."""
    from . import accounts, deployments, review
    stored = _read()
    returns = {m: {int(k): v for k, v in x.items()} for m, x in stored["returns"].items()}
    out: Dict[str, Any] = {"at": int(time.time()), "account": account or "all", "live": None, "paper": None, "catching_up": 0, "note": MEASURES_ONLY}
    want = lambda r: (not strategy or r["strategy"] == strategy) and (not symbol or r["symbol"] == symbol.upper())   # noqa: E731
    for kind in kinds:
        missing: Dict[str, int] = {}
        if kind == "live":
            log = review._trade_log(state.home()) if trade_log is None else trade_log
            rows = []
            for e in filter(want, live_entries(accounts.scope(accounts.attribute(log), account))):
                r = stored["rows"].get(e["key"])
                if r:
                    rows.append({**r, "account": e["account"]})
                elif (stored["looked"].get(_name(e)) or {}).get("problem"):        # tried, and there are no prices for it
                    rows.append({**e, "status": "no_prices"})
                else:
                    missing[e["strategy"]] = missing.get(e["strategy"], 0) + 1
        else:
            now_on = {(r["strategy"], r["symbol"].upper()): r["paper"] for r in deployments.summary() if r["paper"]}
            rows = [r for r in stored["rows"].values() if r["kind"] == "paper" and want(r)
                    and (now_on.get((r["strategy"], r["symbol"])) or {}).get("since") == r["since"]]
            out["catching_up"] += sum(f"paper|{a}|{b}" not in stored["looked"] for a, b in now_on if want({"strategy": a, "symbol": b}))
        out["catching_up"] += sum(missing.values())
        rows.sort(key=lambda r: r["at"])
        each = []
        for name in sorted({r["strategy"] for r in rows} | set(missing)):
            mine = [r for r in rows if r["strategy"] == name]
            each.append({"strategy": name, "symbols": sorted({r["symbol"] for r in mine}), **_group(mine, missing.get(name, 0), kind, returns)})
        out[kind] = {**_group(rows, sum(missing.values()), kind, returns), "strategies": each,
                     "entries": [{k: r.get(k) for k in ("strategy", "symbol", "side", "at", "status", "candle", "day", "best", "worst", "result")}
                                 for r in rows[::-1][:KEEP_ENTRIES]]}
    parts = [f"{k.capitalize()}: {out[k]['says']}" for k in KINDS if out[k]]
    if out["catching_up"]:
        parts.append("Some prices are still being read.")
    out["says"] = " ".join(parts)
    return out
