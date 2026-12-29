"""The market screener: from markets you can actually trade, which ones are worth TESTING a
strategy on, and why each one is in or out.

It suggests what to test, never what to buy. Every rule is visible and can be changed, every
market carries its reasons, and the answer always says how many markets were screened, how many
had too little data, and the two warnings that matter most: a list of today's markets leaves out
the ones that died (survivorship), and each rule tried and each market tested is one more try, so
keeping only the best of many overstates the edge.

Where the markets come from:

* a candle source's own market list (``--source phoenix``; also hyperliquid, tradexyz, pacifica,
  jupiter-perps, and a source of your own that defines ``markets()``), or
* a named list (``--universe``), or markets you type (``--symbols``).

An asset class filter (stocks, etfs, crypto, commodities, fx) narrows them first.

What is measured, from daily candles only:

* ``dollar_volume``: the average dollars traded a day over the last 20 days: the source's own
  quote-currency volume when it gives one (Phoenix does), else base volume times the close.
* ``volume_vs_order``: that, divided by YOUR usual position (``--order-usd``; else the median of
  your last real entries; else the smaller of ``limits.max_notional_usd`` and what your connected
  account could hold; else ``limits.max_notional_usd``; else $1,000; the answer says which). 50
  means your order is 2% of a normal day's trading. The presets judge volume this way, because a
  small venue can be fine for a small order; ``dollar_volume`` stays available as a rule.
* History: a preset asks only for what its own measures need (200 days for the 200-day average, a
  year for the one-year high, else 120 days). A market with under 250 days can pass, and its row
  then carries a plain warning that the history is short.
* ``typical_move_pct``: the median absolute daily change over the last 60 days.
* ``cost_share``: a round trip's cost (fee and slippage, both sides) as a share of the typical
  daily move, with the costs of the venue you name (``costs.py``, as backtests use them); with no
  venue, the usual cost, marked as assumed.
* ``trend_vs_200d_pct``: the last close against its 200-day average.
* ``from_1y_high_pct``: the last close against the highest high of the last 252 days.
* ``history_days``: how many daily candles there are (up to the number read).
* ``alike_running``: the highest correlation of daily changes over 90 days with a market a
  strategy already runs on.

Markets are taken in alphabetical order, the first ``--max`` of them (default 80, enough for a
whole asset class of a venue): Phoenix's list carries no volume, so the busiest cannot come first. When none or few pass, the answer names the rule that removed the
most and the closest misses.

Requests are bounded (``--max``, at most :data:`MAX_MARKETS` markets), made one at a time through
each source's own pacing and cache, and the run stops cleanly at a recorded back-off. Only a
command the user or their agent ran starts it; a page only reads the last result.

A first run is slow on purpose: Phoenix is read at one request in two seconds, shared with the live
dashboard's own price reads, which go first. Daily candles are kept, so markets read already cost no
request, and those are looked at first. While a run goes, what it has found so far is kept in
:data:`PART_FILE`; only a run that looked at everything it was asked to replaces the last full result.
"""
import contextlib
import json
import math
import os
import time
from typing import Callable, Dict, List, Optional, Tuple

from . import costs as costs_mod
from . import certs, data, markets, ratelimit, state, universes

#: Enough for a whole asset class of a venue (Phoenix lists about 50 stocks and about 60 crypto
#: markets); at Phoenix's paced 0.5 requests a second that is under three minutes, once a day.
DEFAULT_MAX = 80
MAX_MARKETS = 150
#: The typical position when neither --order-usd nor limits.max_notional_usd says one.
DEFAULT_ORDER_USD = 1000.0
#: Under this many days of history a market can pass, but its row says the history is short.
SHORT_HISTORY_DAYS = 250
DAILY_FILE = "cache/screen-daily-{source}-{symbol}.json"
DAILY_FRESH_S = 12 * 3600
BARS = 400
MIN_BARS = 60
RESULT_FILE = "screen-last.json"
#: The run going on, or one that ended early: how far it is and what it found so far.
PART_FILE = "screen-run.json"
#: A run of another process (the command line) not heard from for this long is taken as ended.
PART_QUIET_S = 300
#: Reads left out when the pace is worked out: a source lets the first few through at once.
PACE_SKIP = 5
PACE_FROM = 3
_DAY_MS = 86_400_000
LIST_FILE = "cache/screen-markets-{source}.json"
LIST_FRESH_S = 24 * 3600
MAX_RUNNING = 8

CLASSES = ("stocks", "etfs", "crypto", "commodities", "fx")
_CLASS_OF = {"us_equity": "stocks", "etf": "etfs", "crypto": "crypto", "commodity": "commodities",
             "fx": "fx", "index": "index", "unknown": "unknown"}

#: Each measure, its words and unit, for the reasons and for the page.
MEASURES: Dict[str, Dict[str, str]] = {
    "dollar_volume": {"words": "average daily dollar volume (20 d)", "unit": "USD"},
    "volume_vs_order": {"words": "a day's trading measured in your orders (dollar volume / your position)",
                        "unit": "times your order"},
    "typical_move_pct": {"words": "typical daily move (median, 60 d)", "unit": "%"},
    "cost_share": {"words": "round-trip cost as a share of the typical move", "unit": "fraction"},
    "trend_vs_200d_pct": {"words": "last close against its 200-day average", "unit": "%"},
    "from_1y_high_pct": {"words": "last close against its one-year high", "unit": "%"},
    "history_days": {"words": "days of daily history", "unit": "days"},
    "alike_running": {"words": "highest correlation with a market already running", "unit": "-1 to 1"},
}

#: Named presets. Plain names, rules visible, each one changeable with --rule.
PRESETS: Dict[str, Dict] = {
    "liquid-and-cheap": {
        "says": "Your order is at most 2% of a normal day's trading (volume_vs_order of 50 or more), "
                "costs are small next to the usual daily move, and there are at least 120 days to test on.",
        "rules": ["volume_vs_order>=50", "cost_share<=0.25", "history_days>=120"]},
    "above-200-day-average": {
        "says": "Liquid for your order size, and the last close is above its 200-day average "
                "(so it needs 200 days).",
        "rules": ["volume_vs_order>=50", "cost_share<=0.3", "history_days>=200",
                  "trend_vs_200d_pct>=0"]},
    "below-200-day-average": {
        "says": "Liquid for your order size, and the last close is below its 200-day average "
                "(so it needs 200 days).",
        "rules": ["volume_vs_order>=50", "cost_share<=0.3", "history_days>=200",
                  "trend_vs_200d_pct<=0"]},
    "near-one-year-high": {
        "says": "Liquid for your order size, and within 5% of its one-year high (so it needs a year).",
        "rules": ["volume_vs_order>=50", "cost_share<=0.3", "history_days>=252",
                  "from_1y_high_pct>=-5"]},
    "unlike-what-runs": {
        "says": "Liquid for your order size, and moves unlike the markets your strategies already run on.",
        "rules": ["volume_vs_order>=50", "cost_share<=0.3", "history_days>=120",
                  "alike_running<=0.5"]},
}
DEFAULT_PRESET = "liquid-and-cheap"

WARNINGS = [
    "This suggests markets to TEST a strategy on. It is not a list of what to buy.",
    "Survivorship: the list is today's markets. Markets that were delisted or closed are missing, so "
    "a backtest on these looks better than trading would have.",
    "Many tries: each rule you try and each market you test is one more try. Keeping only the best "
    "of many results overstates the edge; the backtest's try count and deflated Sharpe allow for it.",
]


class ScreenError(ValueError):
    pass


# ------------------------------------------------------------------ rules

def parse_rule(text: str) -> Dict:
    """``"cost_share<=0.25"`` to ``{measure, op, value}``. Raises with the next step."""
    t = "".join(str(text or "").split())
    for op in (">=", "<="):
        if op in t:
            m, _, v = t.partition(op)
            if m not in MEASURES:
                raise ScreenError(f"unknown measure {m!r}; measures: {', '.join(MEASURES)}")
            try:
                val = float(v.replace(",", "").replace("_", ""))
            except ValueError:
                raise ScreenError(f"rule {text!r}: {v!r} is not a number") from None
            if not math.isfinite(val):
                raise ScreenError(f"rule {text!r}: the number must be finite")
            return {"measure": m, "op": op, "value": val, "text": f"{m}{op}{val:g}"}
    raise ScreenError(f"rule {text!r} must look like measure>=number or measure<=number, "
                      f"e.g. cost_share<=0.25")


def rules_for(preset: Optional[str], extra: Optional[List[str]] = None,
              drop: Optional[List[str]] = None) -> Tuple[str, List[Dict]]:
    """The preset's rules, then each ``--rule`` (a rule on the same measure and direction replaces
    the preset's), minus each ``--no-rule`` measure."""
    name = preset or DEFAULT_PRESET
    if name not in PRESETS:
        raise ScreenError(f"no preset {name!r}; presets: {', '.join(PRESETS)}")
    rules = [parse_rule(r) for r in PRESETS[name]["rules"]]
    for r in (parse_rule(x) for x in (extra or [])):
        rules = [x for x in rules if not (x["measure"] == r["measure"] and x["op"] == r["op"])] + [r]
    for m in drop or []:
        if m not in MEASURES:
            raise ScreenError(f"unknown measure {m!r}; measures: {', '.join(MEASURES)}")
        rules = [x for x in rules if x["measure"] != m]
    return name, rules


def _fmt(m: str, v) -> str:
    if v is None:
        return "unknown"
    if m == "dollar_volume":
        return f"${v:,.0f}"
    if m == "history_days":
        return f"{v:,.0f}"
    if m == "volume_vs_order":
        return f"{v:,.1f}x"
    return f"{v:.3g}" if abs(v) < 1 else f"{v:,.2f}"


def judge(measures: Dict, rules: List[Dict]) -> Tuple[bool, List[str]]:
    """In or out, and one plain reason per rule. An unknown measure fails its rule."""
    ok, reasons = True, []
    for r in rules:
        v = measures.get(r["measure"])
        words = MEASURES[r["measure"]]["words"]
        want = f"{'at least' if r['op'] == '>=' else 'at most'} {_fmt(r['measure'], r['value'])}"
        if v is None:
            ok = False
            reasons.append(f"out: {words} is unknown (needs {want})")
            continue
        passed = v >= r["value"] if r["op"] == ">=" else v <= r["value"]
        ok = ok and passed
        reasons.append(f"{'in' if passed else 'out'}: {words} is {_fmt(r['measure'], v)} (needs {want})")
    return ok, reasons


# ------------------------------------------------------------------ the measures

def _returns(c: List[dict]) -> List[float]:
    return [c[i]["close"] / c[i - 1]["close"] - 1.0 for i in range(1, len(c))
            if c[i - 1]["close"] > 0 and c[i]["close"] > 0]


def _median(xs: List[float]) -> Optional[float]:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _corr(a: List[float], b: List[float]) -> Optional[float]:
    n = min(len(a), len(b))
    if n < 30:
        return None
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def _aligned_returns(c: List[dict], days: int = 90) -> Dict[int, float]:
    out = {}
    tail = c[-(days + 1):]
    for i in range(1, len(tail)):
        if tail[i - 1]["close"] > 0 and tail[i]["close"] > 0:
            out[int(tail[i]["ts"] // 86_400_000)] = tail[i]["close"] / tail[i - 1]["close"] - 1.0
    return out


def _day_dollars(x: dict) -> float:
    """One day's traded dollars: the source's own quote-currency volume when it gives one, else
    base volume times the close."""
    q = x.get("quote_volume")
    if q is not None:
        return float(q)
    return x["close"] * (x.get("volume") or 0.0)


def measure(candles: List[dict], round_trip_pct: float,
            running: Optional[Dict[str, Dict[int, float]]] = None,
            order_usd: Optional[float] = None) -> Dict:
    """Every price measure of one market from its daily candles, oldest first."""
    c = [x for x in candles if x.get("close") and x["close"] > 0]
    out: Dict = {"history_days": len(c)}
    if len(c) < MIN_BARS:
        return out
    last = c[-1]["close"]
    tail = c[-20:]
    out["dollar_volume"] = round(sum(_day_dollars(x) for x in tail) / len(tail), 2)
    out["volume_from"] = ("the source's quote volume" if all(x.get("quote_volume") is not None for x in tail)
                          else "base volume times the close")
    if order_usd:
        out["volume_vs_order"] = round(out["dollar_volume"] / order_usd, 2)
    rets = _returns(c[-61:])
    move = _median([abs(r) for r in rets])
    out["typical_move_pct"] = round(100 * move, 4) if move is not None else None
    if move:
        out["cost_share"] = round(round_trip_pct / (100 * move), 4)
    if len(c) >= 200:
        sma = sum(x["close"] for x in c[-200:]) / 200
        out["trend_vs_200d_pct"] = round(100 * (last / sma - 1), 2)
    if len(c) >= 252:
        hi = max(x.get("high") or x["close"] for x in c[-252:])
        out["from_1y_high_pct"] = round(100 * (last / hi - 1), 2) if hi > 0 else None
    if running:
        mine = _aligned_returns(c)
        best = None
        for sym, theirs in running.items():
            days = sorted(set(mine) & set(theirs))
            r = _corr([mine[d] for d in days], [theirs[d] for d in days])
            if r is not None and (best is None or r > best[1]):
                best = (sym, r)
        if best:
            out["alike_running"] = round(best[1], 3)
            out["alike_running_market"] = best[0]
    return out


# ------------------------------------------------------------------ where the markets come from

def _class_of_phoenix(m: Dict) -> str:
    meta = m.get("metadata") or {}
    ac = str(meta.get("assetClass") or "").lower()
    tags = [str(x).lower() for x in (meta.get("classifications") or [])]
    if "fx" in tags:
        return "fx"
    if ac == "crypto":
        return "crypto"
    if ac == "commodities":
        return "commodities"
    if ac == "equities":
        return "etfs" if "etf" in tags else "stocks"
    return _CLASS_OF.get(markets.asset_class(str(m.get("symbol") or "")), "unknown")


def _valid_symbol(s) -> bool:
    """A symbol is kept only when it fully matches :data:`_SYMBOL_RE`. ``fullmatch`` (not ``match``,
    whose trailing ``$`` would let a newline through) blocks a crafted venue name from carrying shell
    text or extra lines into the page, the copy action or the agent request."""
    return isinstance(s, str) and _SYMBOL_RE.fullmatch(s) is not None


def _fetch_list(source: str) -> List[Dict]:
    """``[{symbol, class}]`` from a candle source's market list, with every symbol checked by
    ``_valid_symbol`` before it is stored or shown; a name that does not match is dropped, never
    kept, so an outside list can never inject text downstream."""
    return [m for m in _fetch_list_raw(source) if _valid_symbol(m.get("symbol"))]


def _fetch_list_raw(source: str) -> List[Dict]:
    """``[{symbol, class}]`` from a candle source's own market list (one request), or raise with
    the next step for a source that has none here."""
    if source == "phoenix":
        from .providers import phoenix
        res = phoenix._fetch(phoenix.API + "/v1/view/exchange")
        rows = (res or {}).get("markets") if isinstance(res, dict) else None
        if not isinstance(rows, list):
            raise ScreenError("Phoenix did not return a market list; try --universe or --symbols")
        return [{"symbol": str(m["symbol"]).upper(), "class": _class_of_phoenix(m)}
                for m in rows if isinstance(m, dict) and m.get("symbol")
                and str(m.get("marketStatus") or "active").lower() == "active"]
    from .providers import hyperliquid
    if source in hyperliquid.DEXES:
        dex = hyperliquid.DEXES[source]
        res = _hl_meta(dex)
        out = []
        for m in res:
            name = str(m.get("name") or "")
            if not name or m.get("isDelisted"):
                continue
            sym = name.split(":", 1)[1] if ":" in name else name
            cls = "crypto" if not dex else _CLASS_OF.get(markets.asset_class(sym), "unknown")
            out.append({"symbol": sym.upper(), "class": cls})
        return out
    if source == "pacifica":
        from .providers import pacifica
        res = pacifica._fetch(pacifica.API + "/api/v1/info")
        rows = res.get("data") if isinstance(res, dict) else None
        if not isinstance(rows, list):
            raise ScreenError("Pacifica did not return a market list; try --universe or --symbols")
        return [{"symbol": str(m["symbol"]).upper(), "class": "crypto"} for m in rows
                if isinstance(m, dict) and m.get("symbol")]
    if source == "jupiter-perps":
        from .providers import jupiter_perps
        return [{"symbol": s, "class": "crypto"} for s in sorted(jupiter_perps.MINTS)]
    mod = data._local(source) if source not in data.BUILTIN else None
    if mod is not None and hasattr(mod, "markets"):
        return [{"symbol": str(s).upper(), "class": _CLASS_OF.get(markets.asset_class(str(s)), "unknown")}
                for s in list(mod.markets())[:2000]]
    raise ScreenError(f"{source} has no market list here. Use --universe NAME (see list --universes) "
                      f"or --symbols A,B,C with --candles {source}")


def _hl_meta(dex: str) -> List[Dict]:
    """Hyperliquid's ``meta`` (one POST): the perp universe of the main dex or a HIP-3 dex."""
    from .providers import hyperliquid
    import urllib.request
    body = {"type": "meta", **({"dex": dex} if dex else {})}
    req = urllib.request.Request(hyperliquid.URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "opentradingagents/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read(5_000_001) or b"{}")
    except Exception as e:  # noqa: BLE001
        raise ScreenError(f"Hyperliquid's market list could not be read: {certs.brief(e, 150)}") from None
    uni = res.get("universe") if isinstance(res, dict) else None
    if not isinstance(uni, list):
        raise ScreenError("Hyperliquid did not return a market list; try --universe or --symbols")
    return [u for u in uni if isinstance(u, dict)]


def market_list(source: str, fresh: bool = False) -> Tuple[List[Dict], bool]:
    """A source's market list, cached a day. ``(rows, fetched_now)``."""
    name = LIST_FILE.format(source="".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in source))
    got = state.read_json(name, None)
    if not fresh and isinstance(got, dict) and time.time() - got.get("at", 0) < LIST_FRESH_S:
        # re-check a cached list too: it may predate this guard, so never show an unchecked symbol
        return [m for m in got["rows"] if _valid_symbol(m.get("symbol"))], False
    rows = _fetch_list(source)
    (state.home() / "cache").mkdir(parents=True, exist_ok=True)
    state.write_json(name, {"at": int(time.time()), "rows": rows})
    return rows, True


# ------------------------------------------------------------------ input from the page (HTTP)

import re as _re

_SYMBOL_RE = _re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,23}$")
_NAME_RE = _re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def _source_name_ok(name, what: str) -> str:
    """A candle source named over HTTP must be exactly one of ``data.sources()``: never ``-``
    (stdin), never ``csv:<path>``, never anything with a path in it. Those stay CLI only."""
    if not isinstance(name, str) or not name:
        raise ScreenError(f"{what} must be a source name")
    if name == "-" or name.lower().startswith("csv:") or "/" in name or "\\" in name or ".." in name:
        raise ScreenError(f"{what} {name[:40]!r} is not allowed from the page; use a source name such as phoenix")
    if name not in data.sources():
        raise ScreenError(f"{what} {name[:40]!r} is not a known source; known: {', '.join(data.sources())}")
    return name


def check_page_input(kw: Dict) -> Dict:
    """The keyword arguments of :func:`run` as the page sent them, checked: plain names and symbols
    only, so a request can never make the dashboard read a local file. Raises :class:`ScreenError`
    with a plain message (answered 400)."""
    out = dict(kw)
    for k in ("source", "candles"):
        if out.get(k) is not None:
            _source_name_ok(out[k], f"--{k}")
    if out.get("universe") is not None:
        u = out["universe"]
        if not isinstance(u, str) or not _NAME_RE.fullmatch(u) or u not in universes.names():
            raise ScreenError(f"universe must be the name of a list (see list --universes)")
        if out.get("candles") is None:
            hint = universes.get(u).get("source_hint")
            if hint is not None:
                _source_name_ok(hint, f"the list's source_hint")
    syms = out.get("symbols")
    if syms is not None:
        if not isinstance(syms, list) or len(syms) > MAX_MARKETS or not all(
                isinstance(x, str) and _SYMBOL_RE.fullmatch(x.strip()) for x in syms):
            raise ScreenError(f"symbols must be up to {MAX_MARKETS} market symbols such as NVDA or BTCUSDT")
    for k in ("classes", "rules", "drop"):
        v = out.get(k)
        if v is not None and (not isinstance(v, list) or len(v) > 30 or not all(isinstance(x, str) and len(x) <= 60 for x in v)):
            raise ScreenError(f"{k} must be a short list of words")
    for k in ("preset", "venue"):
        v = out.get(k)
        if v is not None and (not isinstance(v, str) or not _NAME_RE.fullmatch(v)):
            raise ScreenError(f"{k} must be a plain name")
    try:
        out["max_markets"] = int(out.get("max_markets", DEFAULT_MAX))
    except (TypeError, ValueError):
        raise ScreenError("max must be a whole number") from None
    if out.get("order_usd") is not None:
        try:
            out["order_usd"] = float(out["order_usd"])
        except (TypeError, ValueError):
            raise ScreenError("order_usd must be an amount in US dollars") from None
        if not math.isfinite(out["order_usd"]) or out["order_usd"] <= 0:
            raise ScreenError("order_usd must be an amount above zero")
    rules_for(out.get("preset"), out.get("rules"), out.get("drop"))      # a bad rule fails now
    return out


# ------------------------------------------------------------------ your order size, daily candles

#: Real entries needed before their median is taken as your usual size, and how many recent ones count.
MIN_ENTRIES = 5
RECENT_ENTRIES = 20


def _finite_pos(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _recent_entries() -> List[float]:
    """The dollar size (quantity x fill price) of your most recent real entries, from the trade
    journal on this computer. Paper is not in it. Never a request."""
    from . import trader
    p = state.home() / trader.JOURNAL
    sizes: List[Tuple[float, float]] = []
    try:
        with open(p) as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(e, dict) or e.get("event") != "opened":
                    continue
                q, px = _finite_pos(abs(float(e.get("qty") or 0))), _finite_pos(e.get("entry"))
                if q and px:
                    sizes.append((float(e.get("at") or e.get("opened_at") or 0), q * px))
    except (OSError, ValueError, TypeError):
        return []
    sizes.sort()
    return [v for _, v in sizes[-RECENT_ENTRIES:]]


def _account_room() -> Optional[Tuple[float, int]]:
    """``(the most one connected account could hold, how many accounts were read)``: its last stored
    equity times its leverage, from local files only (connections.json, accounts.json); never a
    venue request. With several, the largest. None when nothing is stored."""
    from . import accounts, trader
    try:
        conns = state.read_json(trader.CONNECTIONS, {}) or {}
        acc = accounts.load(strict=False)
    except Exception:  # noqa: BLE001 - nothing stored is a fine answer
        return None
    best, n = None, 0
    for name, conn in conns.items():
        eq = _finite_pos(((acc.get("connections") or {}).get(name) or {}).get("last_equity"))
        lev = _finite_pos((conn or {}).get("leverage") or 1)
        if eq and lev:
            n += 1
            best = max(best or 0.0, eq * lev)
    return (best, n) if best else None


def order_size(cfg: Dict, order_usd: Optional[float] = None) -> Tuple[float, str]:
    """``(usd, how it was worked out)``, the first of these that is known:

    1. ``--order-usd``;
    2. the median size of your last real entries (trade journal, at least :data:`MIN_ENTRIES`);
    3. the smaller of ``limits.max_notional_usd`` and what a connected account could hold (its last
       stored equity times its leverage; local files only);
    4. ``limits.max_notional_usd``;
    5. :data:`DEFAULT_ORDER_USD`.

    The words never carry an account or connection name."""
    if order_usd is not None:
        v = _finite_pos(order_usd)
        if v is None:
            raise ScreenError("--order-usd must be an amount above zero")
        return v, "--order-usd"
    sizes = _recent_entries()
    if len(sizes) >= MIN_ENTRIES:
        med = _median(sizes)
        return round(med, 2), (f"the median size of your last {len(sizes)} real entries (trade journal); "
                               f"give --order-usd for another size")
    lim = _finite_pos((cfg.get("limits") or {}).get("max_notional_usd"))
    room = _account_room()
    if lim and room:
        cap, n = room
        if cap < lim:
            return round(cap, 2), (f"what your connected account could hold (last stored equity times leverage"
                                   f"{', the largest of ' + str(n) if n > 1 else ''}), under your "
                                   f"limits.max_notional_usd; give --order-usd for your usual size")
        return lim, ("limits.max_notional_usd, under what your connected account could hold; give "
                     "--order-usd for your usual size")
    if lim:
        return lim, "the largest position your limits allow (limits.max_notional_usd); give --order-usd for your usual size"
    return DEFAULT_ORDER_USD, f"a stated default of ${DEFAULT_ORDER_USD:,.0f}; give --order-usd for your usual size"


def _phoenix_daily(symbol: str, bars: int) -> List[dict]:
    """Phoenix daily candles WITH its quote-currency volume (``volumeQuote``), read for the screen
    only (one request, through Phoenix's own pacing and back-off). The shared candle cache keeps
    base volume and is not changed."""
    import urllib.parse
    from .providers import phoenix
    res = phoenix._fetch(phoenix.URL + urllib.parse.quote(phoenix.market(symbol)) + "?"
                         + urllib.parse.urlencode({"timeframe": "1d", "limit": bars + 1}))
    if not isinstance(res, list):
        raise ValueError("Phoenix did not return candles")
    out = []
    for r in res:
        try:
            out.append({"ts": int(r["time"]), "open": float(r["open"]), "high": float(r["high"]),
                        "low": float(r["low"]), "close": float(r["close"]),
                        "volume": float(r.get("volume") or 0.0),
                        "quote_volume": float(r["volumeQuote"]) if r.get("volumeQuote") is not None else None})
        except (KeyError, TypeError, ValueError):
            continue
    out.sort(key=lambda x: x["ts"])
    now_ms = int(time.time() * 1000)
    out = [x for x in out if x["ts"] + 86_400_000 <= now_ms]          # closed days only
    return phoenix._drop_prelisting(out)[-bars:]


#: Candle sources whose own daily candles carry quote-currency volume, read for the screen only.
QUOTE_VOLUME_READERS = {"phoenix": _phoenix_daily}


def _daily_name(source: str, symbol: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in f"{source}")
    return DAILY_FILE.format(source=safe, symbol="".join(ch if ch.isalnum() else "_" for ch in symbol.upper()))


def saved_daily(source: str, symbol: str) -> Optional[List[dict]]:
    """The daily candles kept here that are still good, or None. Good for half a day, and after that
    for as long as no newer day has closed: asking again before then would bring nothing new."""
    if source not in QUOTE_VOLUME_READERS:
        return None
    got = state.read_json(_daily_name(source, symbol), None)
    rows = got.get("rows") if isinstance(got, dict) else None
    if not rows:
        return None
    now = time.time()
    try:
        newest = float(rows[-1]["ts"])
    except (KeyError, TypeError, ValueError):
        return None
    if now - got.get("at", 0) < DAILY_FRESH_S or now * 1000 < newest + 2 * _DAY_MS:
        return rows
    return None


def daily(source: str, symbol: str, bars: int = BARS) -> Tuple[List[dict], bool]:
    """``(daily candles, fetched_now)``. A source with quote volume is read by its own reader and
    kept (:func:`saved_daily`); any other through ``data.load`` and its cache."""
    reader = QUOTE_VOLUME_READERS.get(source)
    if reader is None:
        return data.load(source, symbol, "1d", bars), True
    got = saved_daily(source, symbol)
    if got is not None:
        return got[-bars:], False
    rows = reader(symbol, bars)
    (state.home() / "cache").mkdir(parents=True, exist_ok=True)
    state.write_json(_daily_name(source, symbol), {"at": int(time.time()), "rows": rows})
    return rows, True


def _shortfall(r: Dict, v) -> float:
    """How far a value is from passing a rule, relative to the rule's number (0 = just passes)."""
    if v is None:
        return float("inf")
    base = abs(r["value"]) or 1.0
    gap = (r["value"] - v) if r["op"] == ">=" else (v - r["value"])
    return max(0.0, gap) / base


def why_few(rows: List[Dict], rules: List[Dict], limit: int = 3) -> Dict:
    """For a run where nothing or few pass: the rule that removed the most markets, and the
    closest misses (out on the fewest rules, then by the smallest shortfall)."""
    judged = [r for r in rows if not r.get("too_little_data")]
    fails: Dict[str, int] = {}
    misses = []
    for row in judged:
        if row["in"]:
            continue
        failed = [ru for ru in rules if _shortfall(ru, row["measures"].get(ru["measure"])) > 0]
        for ru in failed:
            fails[ru["text"]] = fails.get(ru["text"], 0) + 1
        if failed:
            misses.append((len(failed), sum(min(_shortfall(ru, row["measures"].get(ru["measure"])), 99.0)
                                            for ru in failed), row, failed))
    misses.sort(key=lambda x: (x[0], x[1], x[2]["symbol"]))
    top = max(fails.items(), key=lambda kv: kv[1]) if fails else None
    close = [{"symbol": row["symbol"], "failed": [
        f"{ru['measure']} is {_fmt(ru['measure'], row['measures'].get(ru['measure']))}, needs "
        f"{'at least' if ru['op'] == '>=' else 'at most'} {_fmt(ru['measure'], ru['value'])}" for ru in failed]}
        for _, _, row, failed in misses[:limit]]
    return {"removed_most": {"rule": top[0], "markets": top[1]} if top else None, "closest_misses": close}


# ------------------------------------------------------------------ the run

def _running_symbols() -> List[str]:
    try:
        from . import deployments
        return sorted({w["symbol"].upper() for w in deployments.watched()})[:MAX_RUNNING]
    except Exception:  # noqa: BLE001 - no running markets is a fine answer
        return []


def _in_background(source: str):
    """Phoenix's reads for the screen go behind the live dashboard's own (``phoenix.background``)."""
    if source == "phoenix":
        from .providers import phoenix
        return phoenix.background()
    return contextlib.nullcontext()


def _running_name(source: str, symbol: str) -> str:
    """A running market as the source names it (BTCUSDT is BTC on Phoenix), so its candles are the
    very ones the screen reads and keeps, never a second request."""
    if source == "phoenix":
        from .providers import phoenix
        return phoenix.market(symbol)
    return symbol


class _Progress:
    """How far a run is, for the page and the command line: told to ``tell`` and kept in
    :data:`PART_FILE` with the rows so far. The time left comes from the reads this run has made."""

    def __init__(self, total: int, reads: int, tell: Optional[Callable], keep: bool):
        self.total, self.reads, self.tell, self.keep = total, reads, tell, keep
        self.done, self.symbol, self.phase = 0, None, "markets"
        self.started = time.time()
        self._times: List[float] = []      # when each request came back
        self._kept_at = 0.0

    def read_made(self) -> None:
        self._times.append(time.time())

    def pace(self) -> Optional[float]:
        """Seconds for one market that must be read, over this run's own reads; None at the start."""
        t = self._times[PACE_SKIP:]
        return (t[-1] - t[0]) / (len(t) - 1) if len(t) > PACE_FROM else None

    def left_s(self) -> Optional[int]:
        if self.reads <= 0:
            return 0
        p = self.pace()
        return None if p is None else int(math.ceil(p * self.reads))

    def view(self) -> Dict:
        return {"done": self.done, "total": self.total, "symbol": self.symbol, "phase": self.phase,
                "reads_left": max(0, self.reads), "left_s": self.left_s()}

    def say(self, status: str, build: Callable[[], Dict], force: bool = False, **more) -> None:
        # a read takes about two seconds, saved markets milliseconds: a write a second is enough
        if self.keep and (force or time.time() - self._kept_at >= 1.0):
            self._kept_at = time.time()
            state.write_json(PART_FILE, {"status": status, "pid": os.getpid(), "started_at": int(self.started),
                                         "at": int(time.time()), **self.view(), **more,
                                         "result": build() if self.done else None})
        if self.tell and status == "running":
            self.tell(self.done, self.total, self.symbol)


def _listed(source: Optional[str], universe: Optional[str], symbols: Optional[List[str]],
            candles: Optional[str], rows: Optional[List[Dict]] = None) -> Tuple[List[Dict], Optional[str], str]:
    """``(markets, the candle source, words for where they come from)``."""
    if source is not None:
        return rows or [], candles or source, f"the {source} market list"
    if universe is not None:
        u = universes.get(universe)
        return ([{"symbol": s, "class": _CLASS_OF.get(markets.asset_class(s), "unknown")} for s in u["symbols"]],
                candles or u.get("source_hint"), f"the list {universe}")
    return ([{"symbol": s.strip().upper(), "class": _CLASS_OF.get(markets.asset_class(s.strip()), "unknown")}
             for s in symbols or [] if s.strip()], candles, "the markets you named")


def _choose(listed: List[Dict], classes: Optional[List[str]], max_markets: int) -> Tuple[List[Dict], List[Dict]]:
    """``(those to look at, those left for later)``, alphabetical: Phoenix's list carries no volume,
    so there is no honest way to put the busiest first before their candles are read."""
    if classes:
        listed = [m for m in listed if m["class"] in classes]
    listed = sorted({m["symbol"]: m for m in listed}.values(), key=lambda m: m["symbol"])
    return listed[:max_markets], listed[max_markets:]


def plan(*, source: Optional[str] = None, universe: Optional[str] = None, symbols: Optional[List[str]] = None,
         candles: Optional[str] = None, classes: Optional[List[str]] = None, max_markets: int = DEFAULT_MAX) -> Dict:
    """How many markets a run would look at, how many of them are kept here already, and about how
    long that takes. From local files only: a source whose list was never read says so."""
    rows = None
    if source is not None:
        name = LIST_FILE.format(source="".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in source))
        got = state.read_json(name, None)
        rows = got.get("rows") if isinstance(got, dict) else None
        if not rows:
            return {"known": False, "max": max_markets}
    listed, candle_src, _ = _listed(source, universe, symbols, candles, rows)
    todo, later = _choose([m for m in listed if _valid_symbol(m.get("symbol"))], classes, max_markets)
    keeps = candle_src in QUOTE_VOLUME_READERS
    to_read = [m for m in todo if saved_daily(candle_src, m["symbol"]) is None] if keeps else todo
    out: Dict = {"known": True, "markets": len(todo), "later": len(later), "to_read": len(to_read), "keeps": keeps}
    pace = (last() or {}).get("read_pace_s") if (last() or {}).get("candles") == candle_src else None
    if to_read and pace:
        out["about_s"] = [int(pace * len(to_read))] * 2          # as measured in the last full run
    elif to_read and candle_src == "phoenix":
        from .providers import phoenix
        alone = len(to_read) / phoenix.RATE_PER_SEC              # nothing else reading: the shortest it can be
        out["about_s"] = [int(alone), int(alone * 2)]            # and with the live dashboard reading beside it
    return out


def run(*, source: Optional[str] = None, universe: Optional[str] = None,
        symbols: Optional[List[str]] = None, candles: Optional[str] = None,
        classes: Optional[List[str]] = None, preset: Optional[str] = None,
        rules: Optional[List[str]] = None, drop: Optional[List[str]] = None,
        venue: Optional[str] = None, max_markets: int = DEFAULT_MAX, cfg: Optional[Dict] = None,
        save: bool = True, order_usd: Optional[float] = None,
        progress: Optional[Callable[[int, int, Optional[str]], None]] = None,
        should_stop: Optional[Callable[[], bool]] = None) -> Dict:
    """Screen the markets and say why each one is in or out. See the module text.

    ``progress(done, total, symbol)`` is called before each market is looked at and once at the end.
    ``should_stop()`` is asked between two markets; a yes ends the run and keeps what was found. A run
    that ends early, or fails, never replaces the last full result (:func:`last`)."""
    if sum(x is not None for x in (source, universe, symbols)) != 1:
        raise ScreenError("say where the markets come from: --source NAME, --universe NAME or "
                          "--symbols A,B,C (one of them)")
    for k in classes or []:
        if k not in CLASSES:
            raise ScreenError(f"unknown asset class {k!r}; use {', '.join(CLASSES)}")
    max_markets = max(1, min(int(max_markets), MAX_MARKETS))
    preset_name, rule_list = rules_for(preset, rules, drop)
    cfg = cfg if cfg is not None else state.load_config()
    order, order_how = order_size(cfg, order_usd)
    fetched_list = False
    listed_rows = None
    if source is not None:
        with _in_background(source):
            listed_rows, fetched_list = market_list(source)
    listed, candle_src, origin = _listed(source, universe, symbols, candles, listed_rows)
    if not candle_src:
        raise ScreenError("say which candle source to read daily candles from: --candles NAME")
    # Every origin funnels through here: drop any symbol that does not fully match _SYMBOL_RE (a
    # crafted venue name, a trailing newline) before it is screened, stored or shown, and count how
    # many were dropped for the answer.
    kept = [m for m in listed if _valid_symbol(m.get("symbol"))]
    invalid_symbols = len(listed) - len(kept)
    todo, later = _choose(kept, classes, max_markets)
    left_out, n_listed = len(later), len(todo) + len(later)
    # the markets kept here cost no request: look at those first, so the first answers come at once
    saved_syms = {m["symbol"] for m in todo if saved_daily(candle_src, m["symbol"]) is not None}
    todo.sort(key=lambda m: (m["symbol"] not in saved_syms, m["symbol"]))
    charge = costs_mod.charge(cfg, venue=venue)
    rt_pct = 2 * (charge["fee_bps"] + charge["slippage_bps"]) / 100.0
    requests = 1 if fetched_list else 0
    running: Dict[str, Dict[int, float]] = {}
    rows: List[Dict] = []
    asked = {k: v for k, v in {"source": source, "universe": universe, "symbols": symbols, "candles": candles,
                               "classes": classes, "preset": preset_name, "rules": rules, "drop": drop,
                               "venue": venue, "order_usd": order_usd}.items() if v}
    prog = _Progress(len(todo), len(todo) - len(saved_syms), progress, save)

    def build(stopped: Optional[str] = None) -> Dict:
        return _result(list(rows), rule_list, preset_name, charge, rt_pct, order, order_how, origin, candle_src,
                       classes, max_markets, n_listed, left_out, invalid_symbols, requests, running, stopped,
                       len(todo), asked, prog.pace())

    stopped = stopped_by = None
    try:
        with _in_background(candle_src):
            prog.phase = "running"
            for sym in _running_symbols():
                if ratelimit.blocked_until(candle_src) or (should_stop and should_stop()):
                    break
                prog.symbol = sym
                prog.say("running", build, force=not running)
                try:
                    c, fetched = daily(candle_src, _running_name(candle_src, sym), BARS)
                    running[sym] = _aligned_returns(c)
                    requests += 1 if fetched else 0
                except Exception:  # noqa: BLE001 - a running market the source lacks is skipped
                    continue
            prog.phase = "markets"
            # a running market just read is kept now, so it is not read again below
            prog.reads = sum(1 for m in todo if saved_daily(candle_src, m["symbol"]) is None)
            for i, m in enumerate(todo):
                until = ratelimit.blocked_until(candle_src)
                if until:
                    stopped_by = "source"
                    stopped = (f"{candle_src} asked us to slow down until {ratelimit.until_text(until)}; the "
                               f"run stopped after {len(rows)} of {len(todo)} markets")
                    break
                if should_stop and should_stop():
                    stopped_by = "you"
                    stopped = f"you stopped it after {len(rows)} of {len(todo)} markets; what was found is kept"
                    break
                prog.symbol = m["symbol"]
                prog.say("running", build, force=i == 0)
                row, fetched, asked_for = _one(m, candle_src, running, rt_pct, order, rule_list)
                requests += 1 if fetched else 0
                if asked_for:
                    prog.reads -= 1
                    prog.read_made()
                rows.append(row)
                prog.done = len(rows)
    except KeyboardInterrupt:              # Ctrl-C on the command line is the same as Stop on the page
        stopped_by = "you"
        stopped = f"you stopped it after {len(rows)} of {len(todo)} markets; what was found is kept"
    except BaseException as e:
        prog.say("failed", build, force=True, error=certs.say(e, limit=200))
        raise
    res = build(stopped)
    res["stopped_by"] = stopped_by
    prog.symbol = None
    if stopped:
        prog.say("stopped", lambda: res, force=True, stopped=stopped, stopped_by=stopped_by)
    else:
        if progress:
            progress(prog.done, prog.total, None)
        if save:
            state.write_json(RESULT_FILE, res)
            (state.home() / PART_FILE).unlink(missing_ok=True)
    return res


def _one(m: Dict, candle_src: str, running: Dict, rt_pct: float, order: float,
         rule_list: List[Dict]) -> Tuple[Dict, bool, bool]:
    """``(the market's row, its candles came by a request, a request was tried)``."""
    row = {"symbol": m["symbol"], "asset_class": m["class"]}
    try:
        c, fetched = daily(candle_src, m["symbol"], BARS)
    except Exception as e:  # noqa: BLE001 - one market that fails is listed, not fatal
        row.update({"in": False, "too_little_data": True, "measures": {"history_days": 0},
                    "reasons": [f"out: its daily candles could not be read ({certs.brief(e, 120)})"]})
        return row, False, True
    others = {k: v for k, v in running.items() if k != m["symbol"]}
    ms = measure(c, rt_pct, others, order)
    if ms["history_days"] < MIN_BARS:
        row.update({"in": False, "too_little_data": True, "measures": ms,
                    "reasons": [f"out: only {ms['history_days']} daily candles, needs at least {MIN_BARS}"]})
        return row, fetched, fetched
    ok, why = judge(ms, rule_list)
    row.update({"in": ok, "too_little_data": False, "measures": ms, "reasons": why})
    if ok:
        # a short list of recent closes for the card's price line (no extra fetch; drawn only
        # for markets that pass). Rounded to keep the saved result small.
        tail = [x["close"] for x in c if x.get("close") and x["close"] > 0][-60:]
        row["closes"] = [round(v, 4) for v in tail]
    if ms["history_days"] < SHORT_HISTORY_DAYS:
        row["warning"] = (f"Only {ms['history_days']} days of history, under a year: a backtest "
                          f"on it sees fewer kinds of market than a year would.")
    return row, fetched, fetched


def _result(rows, rule_list, preset_name, charge, rt_pct, order, order_how, origin, candle_src, classes,
            max_markets, n_listed, left_out, invalid_symbols, requests, running, stopped, wanted, asked,
            pace) -> Dict:
    """The answer for the rows there are: of a finished run, or of one still going."""
    rows.sort(key=lambda r: (not r["in"], r["symbol"]))
    n_in = sum(1 for r in rows if r["in"])
    thin = sum(1 for r in rows if r.get("too_little_data"))
    few = why_few(rows, rule_list) if n_in < 3 else None
    few_says = ""
    if few and few["removed_most"]:
        few_says = (f" The rule that removed the most is {few['removed_most']['rule']} "
                    f"({few['removed_most']['markets']} markets)")
        if few["closest_misses"]:
            few_says += "; closest misses: " + "; ".join(
                f"{x['symbol']} ({', '.join(x['failed'])})" for x in few["closest_misses"])
        few_says += "."
    res = {
        "as_of": int(time.time()), "origin": origin, "candles": candle_src,
        "asset_classes": classes or [], "preset": preset_name,
        "preset_says": PRESETS[preset_name]["says"], "rules": rule_list,
        "measures": MEASURES, "presets": {k: v["rules"] for k, v in PRESETS.items()},
        "venue": charge.get("venue"), "costs_assumed": bool(charge.get("assumed")),
        "costs_says": charge.get("says"), "round_trip_cost_pct": round(rt_pct, 4),
        "order_usd": order, "order_from": order_how,
        "order_screened": f"alphabetical by symbol; the first {max_markets} of {n_listed} are screened",
        "why_few": few, "asked": asked, "wanted": wanted,
        "read_pace_s": round(pace, 2) if pace else None,
        "running_compared": sorted(running), "listed": n_listed, "screened": len(rows),
        "left_out_by_max": left_out, "invalid_symbols": invalid_symbols, "too_little_data": thin, "in_count": n_in,
        "out_count": len(rows) - n_in, "requests": requests, "stopped": stopped,
        "rows": rows, "warnings": list(WARNINGS),
        "says": (f"{n_in} of {len(rows)} screened markets from {origin} meet the rules of "
                 f"{preset_name}; {thin} had too little data"
                 + (f"; {left_out} more were not screened (raise --max, at most {MAX_MARKETS})" if left_out else "")
                 + (f"; {invalid_symbols} were dropped as their names did not look like market symbols" if invalid_symbols else "")
                 + (f". Stopped early: {stopped}" if stopped else "")
                 + f". Order size ${order:,.0f} ({order_how.split(';')[0]})."
                 + few_says
                 + " These are markets to test, not to buy."),
    }
    if charge.get("assumed"):
        res["warnings"].append("Costs are assumed, not your venue's: name the venue with --venue to use its costs.")
    return res


def last() -> Optional[Dict]:
    """The last full screen run on this computer, for the page. Never runs one."""
    return state.read_json(RESULT_FILE, None)


def _alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError, OverflowError):
        return False


def part(running_here: bool = False) -> Optional[Dict]:
    """The run going on, or the last one that ended early, with what it found so far; None when the
    newest run is a full one. ``running_here``: this process has a run going. A run that says it is
    going but whose process is gone was cut off (a restart), so the page never waits for it."""
    p = state.read_json(PART_FILE, None)
    if not isinstance(p, dict) or p.get("status") not in ("running", "stopped", "failed"):
        return None
    if p["status"] == "running":
        mine = p.get("pid") == os.getpid()
        going = running_here if mine else (_alive(p.get("pid")) and time.time() - (p.get("at") or 0) < PART_QUIET_S)
        if not going:
            p = {**p, "status": "stopped", "stopped_by": "restart",
                 "stopped": f"stopped by a restart, {p.get('done', 0)} of {p.get('total', 0)} done"}
        elif not mine:
            p["elsewhere"] = True          # the command line runs it: it cannot be stopped from here
    return p


def save_universe(res: Dict, name: str) -> Dict:
    """Keep the markets that are in as a named list, so ``backtest --universe NAME`` can use them."""
    import re
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", name):
        raise ScreenError("a list name is 2 to 41 lowercase letters, digits and dashes")
    if res.get("stopped"):
        raise ScreenError("this run stopped early, so its list is not the one asked for; run it again "
                          "after the back-off, then save")
    syms = [r["symbol"] for r in res["rows"] if r["in"]]
    if len(syms) < 2:
        raise ScreenError(f"only {len(syms)} market(s) are in; a list needs at least two. Loosen a "
                          f"rule with --rule or --no-rule")
    if len(syms) > universes.MAX_SYMBOLS:
        raise ScreenError(f"{len(syms)} markets are in; a list holds at most {universes.MAX_SYMBOLS}. "
                          f"Tighten a rule with --rule")
    obj = {"name": name,
           "description": f"Screened {time.strftime('%Y-%m-%d', time.gmtime(res['as_of']))} from "
                          f"{res['origin']} with {res['preset']}: "
                          + ", ".join(r["text"] for r in res["rules"]),
           "symbols": syms, "source_hint": res["candles"], "timeframe_hint": "1d",
           "as_of": time.strftime("%Y-%m-%d", time.gmtime(res["as_of"])),
           "note": "Today's markets that met the rules, so a backtest over them carries survivorship "
                   "bias; each list you try is one more try. Markets to test, not to buy."}
    bad = universes.validate(obj)
    if bad:
        raise ScreenError("; ".join(bad))
    d = universes.user_dir()
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.json"
    p.write_text(json.dumps(obj, indent=2))
    return {"saved": str(p), "name": name, "markets": len(syms),
            "says": f"Saved {len(syms)} markets as {name}. Test with: opentradingagents backtest "
                    f"STRATEGY --universe {name}"}
