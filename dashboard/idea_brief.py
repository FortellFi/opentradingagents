"""The brief of one account for Auto ideas, and whether an idea fits it.

``build`` puts together what this computer already knows: the goal and the loss limit of the whole account, the costs of the
venue, the markets it offers with their history, the data beside price, and what already runs. It
reads stored files and caches only, so it never waits for a venue and never needs a key. What is not known
is left out as ``None`` and said in ``says``. ``fresh`` may ask one open market list again, and
``measure_history`` may read candles from an open source: both are for the engine, never for a page.

``fit`` looks at a direction before an idea is written, with hard facts only. ``fit_after`` looks at a
tested idea with measured ones. Both say in plain words why not and what would change it. A fact that is
not known never makes a "no"; it is listed under ``unknown``.

The two sums behind it:

* cost in R = the cost of a round trip / the distance to the stop. With costs of 0.11% and a stop 1% away
  a trade starts 0.11 R behind. So a stop has to be far enough away.
* order size = what a trade risks / the distance to the stop. With $1 at risk and a stop 10% away the
  order is $10. So a stop must not be so far away that the order falls below the venue's smallest one.
"""
import copy
import math
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import accounts, auto_draft, costs, data, deployments, effective_bets, ideas, inputs, markets, screen, state, universes

KINDS = ("crypto", "stocks", "commodities")
HOLDS = ("hours", "days", "weeks")
TIMEFRAMES = ("4h", "1d")
WORDS = {"crypto": "crypto", "stocks": "stocks", "commodities": "commodities"}
ONE = {"crypto": "crypto", "stocks": "stock", "commodities": "commodity"}       # before "market"
_KIND = {"crypto": "crypto", "stocks": "stocks", "etfs": "stocks", "commodities": "commodities",
         "us_equity": "stocks", "etf": "stocks", "commodity": "commodities"}

#: Costs may take about this much of the risk. A realistic edge is about 0.1 to 0.2 R a trade.
COST_R_MAX = 0.1
#: Days of history a holding time needs: the sealed 183 days, and before them enough for about 80 trades on
#: four markets with a third of the time in a trade (hours: plenty in half a year; days, about 5 each: a
#: year; weeks, about 20 each: three and a half years). Arithmetic on the count of trades, not a taste.
NEED_DAYS = {"hours": 365, "days": 550, "weeks": 1500}
#: The widest stop that still belongs to a holding time, in typical candles (average true range).
STOP_CANDLES = {"hours": 1.5, "days": 3.0, "weeks": 6.0}
#: A result of one market is not a result.
MIN_MARKETS = 2
ATR_BARS = 100

HISTORY_FILE = "idea_history.json"      # how far back a source goes, as measured
VENUE_FILE = "idea_venue.json"          # what an adapter said about a venue's markets, when it was asked anyway
NOT_FOUND_S = 86_400                    # a market a source did not have is asked again after a day

#: What the family "funding and positioning" is built on, whatever the kind of market.
POSITIONING = ("funding",)

#: What an idea can fail on, and how much its change asks of the person (small: least).
CHANGE_COST = {"allowed": 2, "room": 2, "risk": 3, "order_limit": 4, "market": 5, "min_markets": 5,
               "short": 5, "costs": 6, "history": 7, "timeframe": 9, "need": 9}


def _num(v: Any) -> Optional[float]:
    try:
        return float(v) if v is not None and not isinstance(v, bool) and math.isfinite(float(v)) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _stored(name: str) -> Dict:
    """A stored object, or {} when it is missing or cannot be read: one bad file never stops the brief."""
    try:
        got = state.read_json(name, {})
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _usd(v: float) -> str:
    return f"${v:,.2f}"


def _pct(v: float) -> str:
    return f"{v:.3g}%"


def base(symbol: Any) -> str:
    """BTC for BTCUSDT: the same market under two spellings."""
    return effective_bets.base_symbol(str(symbol or "").upper())


# ------------------------------------------------------------------ what is stored about history

_files: Dict[str, Tuple[Tuple[int, int], Optional[Dict]]] = {}


def _cache_file(source: str, symbol: str, timeframe: str) -> Optional[Path]:
    """Where a built-in source keeps its candles of a market on this computer."""
    if source not in data.BUILTIN:
        return None
    fn = getattr(getattr(data, source.replace("-", "_"), None), "_cache_path", None)     # its module, as ``data`` has it
    try:
        if fn is None:
            return state.home() / "cache" / f"{source}-{symbol}-{timeframe}.csv"
        if source == auto_draft.LONG:
            return fn(symbol) if timeframe == "1d" else None
        return fn(symbol, timeframe)
    except Exception:  # noqa: BLE001 - a market this source cannot spell has no file here
        return None


def _candles_on_disk(path: Optional[Path]) -> Optional[Dict]:
    """``{"since", "atr_pct"}`` of a stored candle file: its first real candle (seconds) and the typical
    candle of the last 100. Only the ends of the file are parsed, and once until it changes."""
    try:
        st = path.stat() if path else None
    except OSError:
        st = None
    if st is None:
        return None
    key, mark = str(path), (st.st_mtime_ns, st.st_size)
    hit = _files.get(key)
    if hit and hit[0] == mark:
        return hit[1]
    out = None
    try:
        lines = path.read_text().splitlines()
        head = lines[0].split(",")

        def row(line: str) -> Dict:
            return data._norm(dict(zip(head, line.split(","))))
        first = None
        for line in lines[1:]:
            c = row(line)
            if c["volume"] or not c["open"] == c["high"] == c["low"] == c["close"]:   # before that it was not listed
                first = c
                break
        if first:
            last = [row(x) for x in lines[1:][-(ATR_BARS + 1):]]
            widths = [100 * max(b["high"] - b["low"], abs(b["high"] - a["close"]), abs(b["low"] - a["close"])) / b["close"]
                      for a, b in zip(last, last[1:]) if b["close"] > 0]
            out = {"since": first["ts"] / 1000, "atr_pct": round(sum(widths) / len(widths), 4) if len(widths) >= 20 else None}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        out = None
    _files[key] = (mark, out)
    return out


def history(source: Optional[str], symbol: str, timeframe: str, measured: Optional[Dict] = None,
            now: Optional[float] = None) -> Dict:
    """``{"source", "days", "all", "atr_pct"}`` from what is stored. ``days`` is None when nothing is.
    ``all`` False: at least so many days, the source may have more."""
    now = time.time() if now is None else now
    measured = _stored(HISTORY_FILE) if measured is None else measured
    out: Dict = {"source": source, "days": None, "all": False, "atr_pct": None}
    if not source:
        return out
    disk = _candles_on_disk(_cache_file(source, symbol, timeframe))
    since = disk["since"] if disk else None
    if disk:
        out["atr_pct"] = disk["atr_pct"]
    rec = measured.get(f"{source}|{base(symbol)}|{timeframe}")
    if isinstance(rec, dict):
        at, begin = _num(rec.get("at")) or 0, _num(rec.get("since"))
        if begin is None:
            if since is None and now - at < NOT_FOUND_S:
                return {**out, "days": 0, "all": True}
        else:
            since = begin if since is None or rec.get("all") else min(since, begin)
            out["all"] = bool(rec.get("all"))
    if timeframe == "1d" and since is None:      # the screener's own daily candles
        try:
            rows = state.read_json(screen._daily_name(source, symbol), {}).get("rows") or []
            if rows:
                since, out["all"] = rows[0]["ts"] / 1000, len(rows) < screen.BARS
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    if since is not None:
        out["days"] = max(0, int((now - since) / 86_400))
    return out


def bars_for(timeframe: str, days: float, source: Optional[str] = None) -> int:
    a_day = 86_400_000 / data.timeframe_ms(timeframe)
    return int(math.ceil(days * a_day * (252 / 365 if source == auto_draft.LONG else 1)))


def measure_history(brief: Dict, symbols: Iterable[str], timeframe: str, hold: str = "days", stop=None) -> Dict[str, Optional[int]]:
    """Ask how far back the candles of a few markets go, one after another, each in a process of its own.
    For the engine, before a test that needs the same candles. ``{symbol: days}``, and kept for the brief."""
    rows = {base(m["symbol"]): m for m in brief["markets"]}
    out: Dict[str, Optional[int]] = {}
    for sym in symbols:
        h = ((rows.get(base(sym)) or {}).get("history") or {}).get(timeframe) or {}
        src = h.get("source")
        if src not in auto_draft.OPEN_SOURCES and src not in _own_sources():
            out[sym] = None
            continue
        want = bars_for(timeframe, NEED_DAYS[hold], src)
        got = auto_draft.bars_of(src, sym, timeframe, want, stop)
        now = time.time()
        days = got / (bars_for(timeframe, 1000, src) / 1000)
        rec = {"since": now - days * 86_400 if got else None, "all": got < want * 0.98, "at": int(now)}
        disk = _candles_on_disk(_cache_file(src, sym, timeframe))
        if disk and got:
            rec["since"] = disk["since"]
        with state.exclusive(HISTORY_FILE):
            state.write_json(HISTORY_FILE, {**_stored(HISTORY_FILE), f"{src}|{base(sym)}|{timeframe}": rec})
        out[sym] = history(src, sym, timeframe)["days"]
        if h:
            h.update(history(src, sym, timeframe))
            _sum_up(rows[base(sym)])
    return out


def _own_sources() -> List[str]:
    try:
        return [s for s in data.sources() if s not in data.BUILTIN]
    except OSError:
        return []


# ------------------------------------------------------------------ the parts of the brief

def _goal(connection: Optional[str], cfg: Dict) -> Dict:
    """``goals.for_account``; without it (or when it cannot answer) the same shape from the limits."""
    lim = cfg.get("limits") or {}
    out = {"connection": connection, "account": None, "label": connection, "make_usd": None,
           "lose_usd": _num(lim.get("max_total_loss_usd")), "made_usd": None, "left_to_make": None, "left_to_lose": None,
           "risk_usd": _num(lim.get("max_risk_per_trade_usd")), "max_open": lim.get("max_open_positions"), "says": ""}
    try:
        from . import goals  # lazy: only when it is needed
        got = goals.for_account(connection)
        if isinstance(got, dict):
            out.update(goals.from_the_start(got))
    except Exception:  # noqa: BLE001 - the brief stands without a goal
        out["says"] = "The goal of this account could not be read, so only your limits are known."
    return out


def _venue(name: Optional[str], conn: Optional[Dict], cfg: Dict) -> Dict:
    """Costs, and which open price source has this venue's own markets."""
    try:
        c = costs.charge(cfg, venue=name if conn else None)
    except Exception:  # noqa: BLE001 - the usual costs, and it says that they are a guess
        c = {"venue": None, **data.DEFAULT_COSTS, "assumed": True, "says": "The costs of this venue are not known."}
    src = own = None
    if conn:
        try:
            from .dashboard import _conn_price_source  # lazy: dashboard imports nearly everything
            own = _conn_price_source(conn)
        except Exception:  # noqa: BLE001
            own = None
        src = own if own in auto_draft.OPEN_SOURCES or own in _own_sources() else None
        if src is None:    # a venue that trades on another one's market says so on its adapter
            try:
                from . import adapters
                book = getattr(adapters.adapter_class(conn), "BOOK_SOURCE", None)
                src = book if book in auto_draft.OPEN_SOURCES else None
            except Exception:  # noqa: BLE001
                src = None
    elif c.get("venue") in auto_draft.OPEN_SOURCES:
        src = c["venue"]
    equity = _num(((accounts.load(strict=False).get("connections") or {}).get(name) or {}).get("last_equity")) if conn else None
    caps = [v for v in (_num((cfg.get("limits") or {}).get("max_notional_usd")),
                        equity * (_num(conn.get("leverage")) or 1) if equity else None) if v]
    return {"name": c.get("venue"), "source": src, "fee_bps": c["fee_bps"], "slippage_bps": c["slippage_bps"],
            "min_order_usd": None, "max_order_usd": round(min(caps), 2) if caps else None,
            "assumed": bool(c.get("assumed")), "says": c.get("says") or ""}


def learn_venue(connection: str, told: Dict[str, Any]) -> None:
    """Keep what an adapter said about markets while it was asked for something else: ``{symbol: Market or
    its dict}``. The app holds the adapter then; nothing here ever asks one."""
    rows = {}
    for sym, m in (told or {}).items():
        d = m.as_dict() if isinstance(m, markets.Market) else m
        if isinstance(d, dict) and screen._valid_symbol(sym):
            rows[sym.upper()] = {"min_notional": _num(d.get("min_notional")), "kind": str(d.get("kind") or "unknown")[:20],
                                 "at": int(time.time())}
    if rows:
        with state.exclusive(VENUE_FILE):
            d = _stored(VENUE_FILE)
            d[connection] = {**(d.get(connection) or {}), **rows}
            state.write_json(VENUE_FILE, d)


def _smallest_orders(connection: Optional[str]) -> Dict[str, float]:
    """The venue's smallest order per market, where the app has seen it: in what an adapter said
    (``learn_venue``) and in the orders that waited for an answer."""
    out: Dict[str, float] = {}
    if not connection:
        return out
    for a in _stored("approvals.json").values():
        if isinstance(a, dict) and a.get("connection") == connection and isinstance(a.get("order"), dict):
            v = _num(((a["order"].get("market") or {}) if isinstance(a["order"].get("market"), dict) else {}).get("min_notional"))
            if v and v > 0:
                out[base(a["order"].get("symbol"))] = v
    for sym, m in (_stored(VENUE_FILE).get(connection) or {}).items():
        v = _num((m or {}).get("min_notional"))
        if v and v > 0:
            out[base(sym)] = v
    return out


def _listed(source: Optional[str], fresh: bool) -> Tuple[List[Dict], Optional[float], Optional[str]]:
    """``(rows, when it was read, problem)`` of the venue's market list, from the kept copy unless ``fresh``."""
    if not source:
        return [], None, None
    said = None
    if fresh:
        try:
            screen.market_list(source, fresh=True)
        except Exception as e:  # noqa: BLE001 - the kept copy still counts
            said = auto_draft.plain(f"The market list of {source} could not be read again: {e}", 200)
    kept = _stored(screen.LIST_FILE.format(source="".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in source)))
    rows = [m for m in kept.get("rows") or [] if isinstance(m, dict) and screen._valid_symbol(m.get("symbol"))]
    return rows, _num(kept.get("at")), said


def _usual() -> List[Tuple[str, str]]:
    """``(symbol, kind)`` of the lists that ship with the app: long listed markets, best known first."""
    out = []
    for kind in KINDS:
        try:
            out += [(s, kind) for s in auto_draft.markets_of(kind)]
        except (KeyError, ValueError):
            pass
    return out


def _key_of(symbol: str, kind: str) -> str:
    """The app's own spelling: BTC on a venue is BTCUSDT here, AAPL stays AAPL."""
    s = symbol.upper()
    return s if kind != "crypto" or base(s) != s else s + "USDT"


def _long_source(symbol: str, kind: str, venue: Optional[str]) -> Optional[str]:
    """An open source with a long history of the same market, else the venue's own."""
    if kind == "crypto":
        return state.DEFAULT_CONFIG["data"]["source"]
    return auto_draft.LONG if _KIND.get(markets.asset_class(symbol)) == kind else venue


def _sum_up(row: Dict) -> None:
    days = [h["days"] for h in row["history"].values() if h["days"] is not None]
    row["history_days"] = max(days) if days else None


def _markets(venue: Dict, listed: List[Dict], smallest: Dict[str, float], shorts: Optional[bool], cfg: Dict) -> Tuple[List[Dict], Dict]:
    allowed = {base(s) for s in (cfg.get("limits") or {}).get("allowed_symbols") or []}
    usual = _usual()
    order = {base(s): i for i, (s, _) in enumerate(usual)}
    names = [(m["symbol"], _KIND.get(str(m.get("class")))) for m in listed] or usual
    left = {"allowed": {k: 0 for k in KINDS}, "other": 0}
    known = set(smallest.values())
    measured, seen, out = _stored(HISTORY_FILE), set(), []
    cost = round(2 * (venue["fee_bps"] + venue["slippage_bps"]) / 100, 4)
    for sym, kind in names:
        if kind is None:
            left["other"] += 1
            continue
        if base(sym) in seen:
            continue
        seen.add(base(sym))
        if allowed and base(sym) not in allowed:
            left["allowed"][kind] += 1
            continue
        s = _key_of(sym, kind)
        long = _long_source(s, kind, venue["source"])
        hist: Dict[str, Dict] = {}
        for tf in TIMEFRAMES:
            if long and not (long == auto_draft.LONG and tf != "1d"):
                hist[tf] = history(long, s, tf, measured)
            elif venue["source"]:       # only daily candles go far back: here the venue's own have to do
                h = history(venue["source"], s, tf, measured)
                if (h["days"] or 0) >= min(NEED_DAYS.values()):
                    hist[tf] = h
                else:
                    hist[tf] = {**h, "short": True}
        row = {"symbol": s, "kind": kind, "long_source": long, "history_days": None,
               "timeframes": [tf for tf in TIMEFRAMES if tf in hist and not hist[tf].get("short")], "short": shorts,
               "min_order_usd": smallest.get(base(sym), next(iter(known)) if len(known) == 1 else None),
               "cost_pct": cost, "history": hist}
        _sum_up(row)
        out.append(row)
    out.sort(key=lambda m: (order.get(base(m["symbol"]), len(order)), -(m["history_days"] or 0), m["symbol"]))
    return out, left


def _beside_price(source: Optional[str]) -> List[str]:
    """The inputs a price source has far enough back for a test ("the last 29 days only" is not)."""
    try:
        said = (data.input_source(source) or {}).get("history") or {} if source else {}
        out = []
        for n in inputs._have(source) if source else []:
            short = re.search(r"(\d+) days only", str(said.get(n) or ""))
            if not short or int(short.group(1)) >= min(NEED_DAYS.values()):
                out.append(n)
        return out
    except Exception:  # noqa: BLE001 - a broken source of the person's own
        return []


def _running() -> List[Dict]:
    try:
        from . import example     # the one that came with the app is no strategy of the person's
        rows = [w for w in deployments.watched() if w["strategy"] not in example.names()]
    except Exception:  # noqa: BLE001
        return []
    return [{"name": w["strategy"], "symbol": w["symbol"], "kind": _KIND.get(markets.asset_class(w["symbol"])),
             "family": ideas.label(ideas.front_matter(w["strategy"]))["family"],
             "mode": "live" if any(t["mode"] != "off" for t in w["trades"]) else "paper"} for w in rows]


def build(connection: Optional[str] = None, fresh: bool = False) -> Dict:
    """The brief of one account, or of the one that trades. See the module's first lines."""
    cfg = state.load_config()
    goal = _goal(connection, cfg)
    conns = _stored("connections.json")
    name = connection or goal.get("connection") or (next(iter(conns)) if len(conns) == 1 else None)
    conn = conns.get(name) if name else None
    conn = conn if isinstance(conn, dict) else None
    venue = _venue(name, conn, cfg)
    smallest = _smallest_orders(name)
    if smallest and len(set(smallest.values())) == 1:
        venue["min_order_usd"] = next(iter(smallest.values()))
    listed, read_at, problem = _listed(venue["source"], fresh)
    # the venues with known costs all trade perpetuals: there a short is as easy as a long
    shorts = True if venue["name"] in costs.venues() else None
    rows, left = _markets(venue, listed, smallest, shorts, cfg)
    by_source = {src: _beside_price(src) for src in {h["source"] for m in rows for h in m["history"].values()} if src}
    on = {n for names in by_source.values() for n in names}
    out = {"at": int(time.time()), "goal": goal, "venue": venue, "markets": rows, "markets_known": bool(listed), "markets_at": read_at,
           "left_out": left, "data": [n for n in inputs.NAMES if n in on], "data_by_source": by_source, "running": _running()}
    count = {k: sum(m["kind"] == k for m in rows) for k in KINDS}
    says = [goal.get("says"), venue["says"]]
    if name and conn is None:
        says.append("This account is not connected any more, so its venue is not known.")
    says.append(f"{'Markets' if listed else 'Markets it may offer'}: " + ", ".join(f"{count[k]} {WORDS[k]}" for k in KINDS) + ".")
    if not listed:
        says.append("The list of markets of this venue is not known here, so the usual lists stand in.")
    elif read_at and time.time() - read_at > 7 * 86_400:
        says.append(f"The list of markets is {int((time.time() - read_at) / 86_400)} days old.")
    if problem:
        says.append(problem)
    if any(left["allowed"].values()):
        says.append(f"{sum(left['allowed'].values())} more are not in your allowed markets.")
    no_min = sum(m["min_order_usd"] is None for m in rows)
    if no_min:
        says.append("The smallest order of this venue is not known yet." if no_min == len(rows) else
                    f"The smallest order is not known yet for {no_min} of {len(rows)} markets.")
    no_past = sum(m["history_days"] is None for m in rows)
    if no_past:
        says.append(f"How far back prices go is not known yet for {no_past} of {len(rows)} markets.")
    says.append("Data beside price: " + (", ".join(inputs.WORDS[n] for n in out["data"]) or "none") + ".")
    out["says"] = [s for s in says if s]
    return out


# ------------------------------------------------------------------ before the idea

def _no(cause: str, why: str, do: str, unknown: Iterable[str] = (), **more: Any) -> Dict:
    """``do`` completes "the cheapest change is to ..."."""
    return {"ok": False, "why": why, "change": do[:1].upper() + do[1:] + ".", "cause": cause, "do": do,
            "unknown": sorted(set(unknown)), "markets": [], **more}


def _up(v: float) -> float:
    return math.ceil(round(v * 100, 6)) / 100


def _needs(direction: Dict) -> List[str]:
    """The inputs a direction cannot do without."""
    want = direction.get("needs")
    if want is None and direction.get("reason"):
        try:
            from . import blocks  # lazy: only when it is needed
            b = next((x for x in blocks.load("reason") if x.get("id") == direction["reason"]), {})
            want = b.get("needs")
        except Exception:  # noqa: BLE001 - without the blocks only the family speaks
            want = None
    want = [n for n in want or [] if n in inputs.NAMES and n not in inputs.COMPUTED]
    return want or (list(POSITIONING) if direction.get("family") == "funding_positioning" else [])


def _has(name: str, rows: List[Dict], timeframe: str, brief: Dict) -> bool:
    """Whether an input can be used on these markets, on the prices the test reads."""
    if name not in brief["data"]:
        return False
    by = brief.get("data_by_source")
    if by is None:
        return True
    read = {((m.get("history") or {}).get(timeframe) or {}).get("source") or m.get("long_source") for m in rows}
    return any(name in by.get(src, ()) for src in read)


def stop_range(market: Dict, brief: Dict) -> Tuple[float, Optional[float]]:
    """How far from the price a stop may be, in %: ``(nearest, farthest)``. Nearer, costs take more than a
    tenth of the risk; farther, the order is below the venue's smallest. The second is None if not known."""
    near = market["cost_pct"] / COST_R_MAX
    risk, small = _num(brief["goal"].get("risk_usd")), market.get("min_order_usd")
    return near, 100 * risk / small if risk and small else None


def _market_problem(m: Dict, direction: Dict, brief: Dict) -> Tuple[Optional[Dict], List[str]]:
    """The first hard fact that rules one market out, and which facts are not known."""
    unknown: List[str] = []
    tf, hold, sym = direction["timeframe"], direction["hold"], m["symbol"]
    h = (m.get("history") or {}).get(tf) or {}
    if tf not in m["timeframes"]:
        had = f"There are only {h['days']} days of {tf} prices of {sym}." if h.get("days") else f"No long history of {tf} prices of {sym} is known."
        other = next(iter(m["timeframes"]), None)
        return _no("timeframe", had,
                   f"use {other} candles" if other else f"wait until {sym} has more history"), unknown
    need = NEED_DAYS[hold]
    days = h.get("days", m.get("history_days"))
    if days is None or (days < need and not h.get("all", True)):
        unknown.append("history")
    elif days < need:
        return _no("history", f"{sym} has {days} days of {tf} prices, and holding for {hold} needs about {need}.",
                   f"wait about {need - days} days, or hold for a shorter time"), unknown
    if direction.get("side") == "short":
        if m.get("short") is False:
            return _no("short", f"{sym} cannot be sold short here.", "allow long trades too"), unknown
        if m.get("short") is None:
            unknown.append("short")
    near, far = stop_range(m, brief)
    width = h.get("atr_pct")
    if width is None:
        unknown.append("costs")
    elif STOP_CANDLES[hold] * width < near:
        cost = m["cost_pct"]
        return _no("costs", f"A round trip costs {_pct(cost)} of the trade, and {sym} moves about {_pct(width)} in one {tf} candle. "
                   f"With a stop for {hold}, costs take more than a tenth of what a trade risks.",
                   "hold for longer, or trade where costs are lower"), unknown
    small, top = m.get("min_order_usd"), brief["venue"].get("max_order_usd")
    if small is None:
        unknown.append("order_size")
    else:
        if top and top < small:
            return _no("order_limit", f"The smallest order is {_usd(small)}, and your largest is {_usd(top)}.",
                       f"allow orders of at least {_usd(small)} in your limits", need_usd=small), unknown
        risk = _num(brief["goal"].get("risk_usd"))
        if far is None:
            unknown.append("order_size")
        elif far < max(near, width or 0):
            least = _up(small * max(near, width or 0) / 100)
            room = _num(brief["goal"].get("left_to_lose"))
            if room is not None and least >= room:
                return _no("market", f"The smallest order is {_usd(small)}. That puts about {_usd(least)} at risk, and only {_usd(room)} may still be lost.",
                           "use a venue with a smaller smallest order"), unknown
            return _no("risk", f"At {_usd(risk)} a trade the order would be below the smallest one here, {_usd(small)}.",
                       f"risk at least {_usd(least)} a trade", need_risk=least), unknown
    return None, unknown


def fit(direction: Dict, brief: Dict) -> Dict:
    """Before an idea is written: can this kind of idea be tested and traded here at all?
    ``{"ok", "why", "change"}``, and beside them ``cause``, ``markets`` (those that fit), ``unknown`` and
    ``stop_pct`` (how near and how far a stop may be, for the idea to be written with)."""
    d = {"family": None, "kind": None, "hold": "days", "timeframe": "4h", **{k: v for k, v in (direction or {}).items() if v is not None}}
    if d["kind"] not in KINDS or d["hold"] not in HOLDS or d["timeframe"] not in TIMEFRAMES:
        return _no("need", "This direction names a market, a holding time or a candle size that is not known.", "pick another direction")
    goal, kind = brief["goal"], d["kind"]
    risk, room = _num(goal.get("risk_usd")), _num(goal.get("left_to_lose"))
    unknown = [] if risk else ["risk"]
    if room is None:
        unknown.append("room")
    elif room <= 0:
        return _no("room", "Nothing may be lost any more on this account.", "use an account that has room to lose", unknown)
    elif risk and risk >= room:
        return _no("room", f"One loss of {_usd(risk)} would use up the {_usd(room)} that may still be lost.",
                   f"risk less than {_usd(room / 3)} a trade", unknown, need_risk_max=room / 3)
    rows = [m for m in brief["markets"] if m["kind"] == kind]
    if d.get("markets"):
        want = {base(s) for s in d["markets"]}
        rows = [m for m in rows if base(m["symbol"]) in want]
    if not brief.get("markets_known", True):
        unknown.append("market")
    if len(rows) < MIN_MARKETS:
        out = ((brief.get("left_out") or {}).get("allowed") or {}).get(kind, 0)
        have = f"only {rows[0]['symbol']}" if rows else "no market"
        if out:
            return _no("allowed", f"Your allowed markets have {have} for {WORDS[kind]}, and one market alone proves nothing.",
                       f"allow more {ONE[kind]} markets in your limits", unknown, need_kind=kind)
        return _no("market" if not rows else "min_markets", f"This venue has {have} for {WORDS[kind]}" +
                   (", and one market alone proves nothing." if rows else "."), f"use a venue that offers {WORDS[kind]}", unknown)
    missing = [n for n in _needs(d) if not _has(n, rows, d["timeframe"], brief)]
    if missing:
        return _no("need", f"This needs {inputs.WORDS[missing[0]]}, and there is none with a long history for {WORDS[kind]} here.",
                   "pick a direction without it", unknown)
    good, bad = [], []
    for m in rows:
        p, u = _market_problem(m, d, brief)
        (bad if p else good).append((m, p, u))
    if len(good) < MIN_MARKETS:
        causes = [p["cause"] for _, p, _ in bad]
        top = max(sorted(set(causes)), key=causes.count)
        mine = [p for _, p, _ in bad if p["cause"] == top]
        p = min(mine, key=lambda x: x.get("need_risk", 0))
        if len(bad) > 1:
            p = {**p, "why": p["why"] + f" {len(bad)} of {len(rows)} {ONE[kind]} markets do not fit."}
        # the risk that opens enough markets, not only the easiest one
        if top == "risk":
            steps = sorted(x["need_risk"] for x in mine)
            least = steps[min(MIN_MARKETS - len(good), len(steps)) - 1]
            do = f"risk at least {_usd(least)} a trade"
            p.update(need_risk=least, do=do, change=do[:1].upper() + do[1:] + ".")
        return {**p, "unknown": sorted(set(unknown))}
    for _, _, u in good:
        unknown += u
    ranges = [stop_range(m, brief) for m, _, _ in good]
    fars = [f for _, f in ranges if f is not None]
    return {"ok": True, "why": f"{len(good)} {ONE[kind]} market{'' if len(good) == 1 else 's'} fit.", "change": None, "cause": None,
            "unknown": sorted(set(unknown)), "markets": [m["symbol"] for m, _, _ in good],
            "stop_pct": [round(max(n for n, _ in ranges), 3), round(min(fars), 3) if fars else None]}


# ------------------------------------------------------------------ after the test

def fit_after(judged: Dict, brief: Dict) -> Dict:
    """After the test: the measured cost in R, the order size at the measured stops, and the drop against
    what may still be lost. The same shape as ``fit``. The drop is taken in R and put at today's risk."""
    goal, unknown = brief["goal"], []
    risk, room = _num(goal.get("risk_usd")), _num(goal.get("left_to_lose"))
    cost, gross = _num(judged.get("cost_r")), _num(judged.get("gross_r"))
    if cost is None:
        unknown.append("costs")
    elif cost > COST_R_MAX and not (gross and cost <= gross / 3):      # a big edge can carry a big cost
        return _no("costs", f"Costs took ${cost:.2f} of each $1 risked. About ${COST_R_MAX:.2f} is what a normal idea can carry.",
                   "trade less often with wider stops, or where costs are lower", unknown)
    rows = {base(m["symbol"]): m for m in brief["markets"]}
    small, seen, least = [], 0, []
    for sym, got in (judged.get("markets") or {}).items():
        m, got = rows.get(base(sym)), got if isinstance(got, dict) else {}
        floor = (m or {}).get("min_order_usd")
        stop = _num(got.get("stop_pct"))
        if stop is None and m and _num(got.get("cost_r")):
            stop = m["cost_pct"] / _num(got["cost_r"])       # the same sum the other way round
        if not (floor and stop and stop > 0 and risk):
            unknown.append("order_size")
            continue
        seen += 1
        if 100 * risk / stop < floor:
            small.append(sym)
            least.append(_up(floor * stop / 100))
    if small and seen - len(small) + (len(judged.get("markets") or {}) - seen) < MIN_MARKETS:
        need = sorted(least)[min(MIN_MARKETS, len(least)) - 1]
        if room is not None and need >= room:
            return _no("market", f"With its stops, orders of {', '.join(sorted(small)[:3])} are below the smallest one here, and a larger risk does not fit the {_usd(room)} that may still be lost.",
                       "use a venue with a smaller smallest order", unknown)
        return _no("risk", f"With its stops, at {_usd(risk)} a trade, orders of {', '.join(sorted(small)[:3])} are below the smallest one here.",
                   f"risk at least {_usd(need)} a trade", unknown, need_risk=need)
    drop_r = _num(judged.get("drop_r"))
    drop = abs(drop_r) * risk if drop_r is not None and risk else _num(judged.get("drop_usd"))
    if drop is None or room is None:
        unknown.append("room")
    elif abs(drop) >= room:
        drop = abs(drop)
        why = f"Its largest drop was {_usd(drop)} at your size, and {_usd(room)} may still be lost."
        if not risk or room <= 0:
            return _no("room", why, "use an account with more room to lose", unknown)
        less = math.floor(100 * risk * room / drop * 0.99) / 100
        if less <= 0:
            return _no("room", why, "use an account with more room to lose", unknown)
        return _no("room", why, f"risk {_usd(less)} or less a trade", unknown, need_risk_max=less)
    return {"ok": True, "why": "Costs, order size and drop fit this account." if not unknown else
            "Nothing measured speaks against it on this account.", "change": None, "cause": None, "unknown": sorted(set(unknown)),
            "markets": [s for s in judged.get("markets") or {} if s not in small]}


# ------------------------------------------------------------------ nothing fits

def directions() -> List[Dict]:
    """One of each kind of direction, for the question whether anything fits at all."""
    return [{"family": f, "kind": k, "hold": h, "timeframe": tf, "reason": None}
            for f in ("trend", "funding_positioning") for k in KINDS for h in HOLDS for tf in TIMEFRAMES]


def _changed(brief: Dict, no: Dict) -> Optional[Dict]:
    """The brief as it would be after a change that can be tried on paper, else None."""
    b = copy.deepcopy(brief)
    if "need_risk" in no or "need_risk_max" in no:
        b["goal"]["risk_usd"] = no.get("need_risk") or no["need_risk_max"] * 0.99
    elif "need_usd" in no:
        b["venue"]["max_order_usd"] = no["need_usd"]
    else:
        return None
    return b


def nothing_fits(brief: Dict, tried: Optional[Iterable[Dict]] = None) -> Optional[str]:
    """None while something fits, else one sentence with the cheapest change. ``tried``: the directions
    that are open (what the person picked, for example); without it every kind. A change that would only
    run into the next "no" is not offered while another one really opens something."""
    tried = list(tried) if tried is not None else directions()
    noes = []
    for d in tried:
        got = fit(d, brief)
        if got["ok"]:
            return None
        noes.append(got)
    if not noes:
        return "Nothing fits this account now: no direction is open. Pick at least one kind of idea."
    best = None
    for text in {n["do"]: None for n in noes}:
        same = [n for n in noes if n["do"] == text]
        after = _changed(brief, same[0])
        opens = sum(fit(d, after)["ok"] for d in tried) if after else None
        rank = (1 if opens == 0 else 0, CHANGE_COST[same[0]["cause"]], same[0].get("need_risk", 0), -(opens or 0), -len(same))
        if best is None or rank < best[0]:
            best = (rank, same[0], opens)
    _, no, opens = best
    if opens == 0:
        return f"Nothing fits this account now, and no single change is enough; the first step is to {no['do']}."
    return f"Nothing fits this account now; the cheapest change is to {no['do']}."
