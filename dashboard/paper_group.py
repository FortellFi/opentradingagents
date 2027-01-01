"""Paper group: many solo paper accounts under one rule set, each one strategy on one market.

It answers "which of all these strategies would hold up on an account with these rules, going
forward from now", without paying for anything or connecting anything. Like the paper account
(``paper_account.py``, whose engine every solo account here uses) it never sends an order: this
module imports no adapter and no trader, and a test checks that.

A group is three files under the app home, ``paper-account/groups``:

* ``<id>.json``: the group as started. Rules, risk, start time, every pair (strategy, market,
  pinned version), the selection rule with its inputs, and the promotion rule with its digest.
  Nothing in it changes after the start except ``stopped_at``.
* ``<id>.status.json``: what the last refresh found, for the page. Summary, one small row per
  strategy, per family and per pair.
* ``<id>.detail/<strategy>.json``: one strategy in full (curve, trades, rules progress), read on
  request only.

How it is read:

* **Shared prices.** Pairs share one candle cache and one funding cache, so each market is fetched
  once per timeframe, one request after another, and after the first time only the bars that are
  new. A series is fetched only when one of its bars has closed since the last time.
* **Solo accounts.** Each pair is played alone from the start with ``paper_account.simulate``. A
  pair whose strategy errors, has too little history or no data is marked with its reason; the
  others go on.
* **Incremental.** A strategy's answer at one bar is a pure function of the bars before it, so the
  answers are kept on disk and a refresh only asks about new bars. Pairs whose prices did not
  change keep their last result.
* **One at a time.** A refresh takes its own lock file (never a lock the trader uses) and skips
  when another refresh holds it. The CLI runs it as its own low-priority process.

How it is judged (fixed before the start, see ``PROMOTION``): per strategy pooled over its markets,
per family (variations of one idea), with trades that close on the same UTC day counted as one,
and beside how many would pass by luck alone.
"""
from __future__ import annotations

import bisect
import errno
import hashlib
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import (data, deflated, exits as exits_mod, fingerprint, markets, paper_account as pa, ratelimit, spec,
               state, versions)

try:
    import fcntl
except ImportError:  # pragma: no cover - not on Windows
    fcntl = None  # type: ignore
try:
    import resource
except ImportError:  # pragma: no cover - not on Windows
    resource = None  # type: ignore

DAY_MS = pa.DAY_MS
WEEK_MS = 7 * DAY_MS
GROUPS = "groups"
TIMEFRAMES = ("1h", "4h", "1d")
#: A saved backtest counts for the market choice only with at least this many trades.
MIN_RUN_TRADES = 30
#: The most distinct markets one group may fetch.
MAX_MARKETS = 60
#: Markets per strategy by default; more is a setting (``markets_per_strategy``).
DEFAULT_MARKETS = 1
#: Funding is read again for a market at most this often (results replay from the start, so a
#: late funding row corrects itself at the next read).
FUNDING_EVERY_MS = 6 * pa.HOUR_MS
#: How long to stay away from the price source after a rate limit, in seconds.
BACKOFF_S = 1800
#: Points kept of each equity curve.
CURVE_POINTS = 200
NICE = 10
#: Seconds after a candle close before the loop reads it.
AFTER_CLOSE_S = 90
#: How late the next refresh may be before the page says that nothing refreshes the group.
LATE_MS = 20 * 60_000
SEED = 1729

#: Listed names that are traded under another name on Hyperliquid's xyz dex. The ETF names go to
#: the index or commodity they follow: close, not the same instrument, and each pair says so.
ALIASES = {"OIL": "CL", "WTI": "CL", "CRUDE": "CL", "USO": "CL", "BRENT": "BRENTOIL", "GLD": "GOLD",
           "XAU": "GOLD", "XAUUSD": "GOLD", "SLV": "SILVER", "XAG": "SILVER", "XAGUSD": "SILVER",
           "UNG": "NATGAS", "NG": "NATGAS", "SPY": "SP500", "SPX": "SP500", "ES": "SP500", "QQQ": "XYZ100",
           "NDX": "XYZ100", "NQ": "XYZ100", "EURUSD": "EUR", "GBPUSD": "GBP", "HG": "COPPER", "CPER": "COPPER"}
#: The class of each xyz market that is not a single stock. Anything else on xyz is a stock,
#: except the private companies, which are never added to a strategy.
XYZ_CLASS = {
    **dict.fromkeys(("SP500", "XYZ100", "JP225", "KR200", "IBOV", "NIFTY", "DXY", "VIX", "VOL", "VXX", "TLT",
                     "SMH", "XLE", "XBI", "KRE", "EWJ", "EWT", "EWY", "EWZ", "SOXL", "SOXS", "TQQQ", "MAGS", "URNM",
                     "KORU"), "index"),
    **dict.fromkeys(("GOLD", "SILVER", "CL", "BRENTOIL", "NATGAS", "COPPER", "PLATINUM", "PALLADIUM", "ALUMINIUM",
                     "URANIUM", "WHEAT", "CORN", "HO", "TTF"), "commodity"),
    **dict.fromkeys(("EUR", "GBP", "JPY", "KRW"), "fx"),
    **dict.fromkeys(("ANT", "OPENAI", "SPCX", "STRIPE", "ANDURIL", "KALSHI", "POLY", "KRAKEN", "SHEIN", "DEEPSEEK",
                     "MINIMAX", "ZHIPU", "UNITREE", "CXMT", "YMTC", "JIO", "OURA", "H100", "PURRDAT"), "private"),
}
#: The class a strategy was written for, from ``markets.asset_class`` of its listed markets.
WRITTEN_CLASS = {"crypto": "crypto", "us_equity": "equity", "etf": "index", "index": "index",
                 "commodity": "commodity", "fx": "fx"}
#: Kind of bet, from the strategy's tags, first match wins.
KIND_TAGS = (("breakout", "breakout"), ("mean-reversion", "reversion"), ("mean_reversion", "reversion"),
             ("reversion", "reversion"), ("reversal", "reversion"),
             ("pullback", "pullback"), ("momentum", "momentum"), ("trend", "trend"),
             ("volatility", "volatility"), ("seasonality", "calendar"), ("calendar", "calendar"),
             ("pattern", "pattern"), ("price-action", "pattern"), ("volume", "volume"), ("levels", "levels"),
             ("regime", "regime"))

SELECTION_RULE = [
    "Strategies: every built strategy in the folders given, in folder order; a name already taken by an "
    "earlier folder is left out.",
    "Kept when it loads, has a signal.py, trades one market at a time, runs on 1h, 4h or 1d, and has a listed "
    "market on Hyperliquid or its xyz dex (names mapped by ALIASES).",
    "No cut by past results: a strategy that failed its backtest bar is kept, and its row says so.",
    "Market order for each strategy: its listed markets that have a costed saved backtest with at least "
    f"{MIN_RUN_TRADES} trades, best Sharpe first (the latest run for each market); then its other listed markets "
    "in listed order; then, only when more than one market per strategy is asked for, the markets of the same "
    "asset class it was written for, by 24h volume in the saved snapshot. Never another class.",
    "Each strategy takes the first markets of that order with enough closed bars for its lookback, up to "
    "markets_per_strategy.",
    f"At most {MAX_MARKETS} distinct markets: markets are ranked by how many pairs chose them, then by 24h volume; "
    "pairs on a market past that rank move to their next market, or are left out.",
    "Pairs given as must_include are always in.",
]

#: The promotion rule. Copied into the group file at the start, with its digest, and read from
#: there ever after: a change here never reaches a group already started.
PROMOTION = {
    "version": 1,
    "min_effective_trades": 30,
    "effective_trades": "distinct UTC days with a closed trade, over all markets of the strategy (or all "
                        "members of the family): trades that close on the same day count once",
    "mean_r_above": 0.0,
    "mean_r": "mean R per closed trade after fees, slippage and funding",
    "test": "deflated Sharpe (deflated.py) of the day-by-day sum of R, trials = every strategy tried; variance "
            "= the zero-edge fallback 1/(T-1)",
    "deflated_sharpe_min": 0.95,
    "family": {"positive_share_above": 0.5, "median_mean_r_above": 0.0,
               "says": "most variations with a closed trade have a mean R above 0, and the middle one does too; "
                       "a strategy without variations is a family of one and is judged on its own figures"},
    "labels": {"worth a closer look": "all of the above hold",
               "too early": "fewer effective trades than the minimum",
               "no": "enough trades, and the mean R, the test or the family does not hold"},
    "switches_on_nothing": True,
}


class RateLimited(RuntimeError):
    pass


class Busy(RuntimeError):
    pass


# ---------------------------------------------------------------- small helpers

def _root() -> Path:
    return state.home() / pa.DIR / GROUPS


def _dir() -> Path:
    d = _root()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> int:
    return int(time.time() * 1000)


def _digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _read(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


_write = pa._write  # noqa: SLF001 - replaced in one step, also when two processes write


def _median(xs: Sequence[float]) -> Optional[float]:
    return round(statistics.median(xs), 4) if xs else None


def _mean(xs: Sequence[float]) -> Optional[float]:
    return round(sum(xs) / len(xs), 4) if xs else None


def _day(ms: int) -> int:
    return int(ms // DAY_MS)


def next_day_start(now_ms: int) -> int:
    """The next 00:00 UTC: every timeframe has a bar opening then, so all pairs start together."""
    return (now_ms // DAY_MS + 1) * DAY_MS


# ---------------------------------------------------------------- markets

def snapshot_from_meta(main: Any, xyz: Any, at_ms: int) -> Dict:
    """The market lists and their 24h volume, from Hyperliquid's ``metaAndAssetCtxs`` answers
    for the main dex and the xyz dex. Delisted markets are left out."""
    def rows(doc):
        uni, ctx = doc[0]["universe"], doc[1]
        out = [[m["name"], round(float(c.get("dayNtlVlm") or 0.0), 2)]
               for m, c in zip(uni, ctx) if not m.get("isDelisted")]
        return sorted(out, key=lambda r: (-r[1], r[0]))
    return {"at": at_ms, "source": "Hyperliquid metaAndAssetCtxs, main dex and xyz dex, dayNtlVlm",
            "main": rows(main), "xyz": rows(xyz)}


def fetch_snapshot(post: Optional[Callable] = None) -> Dict:
    """Two public requests, one after the other."""
    if post is None:
        from .providers import hyperliquid
        post = hyperliquid._post  # noqa: SLF001 - the same polite client the candles use
    main = post({"type": "metaAndAssetCtxs"})
    time.sleep(pa.REQUEST_GAP_S)
    xyz = post({"type": "metaAndAssetCtxs", "dex": "xyz"})
    return snapshot_from_meta(main, xyz, _now())


def _universe(snap: Dict) -> Dict[str, float]:
    """Market key (as ``paper_account.market_key`` writes it) -> 24h volume. Names with lower case
    letters (kPEPE) are left out: the engine upper-cases plain names."""
    out = {}
    for name, vol in snap.get("main", []):
        if name == name.upper():
            out[pa.market_key(name)] = vol
    for name, vol in snap.get("xyz", []):
        out[pa.market_key(name)] = vol
    return out


def hl_market(listed: str, universe: Dict[str, float]) -> Optional[Tuple[str, Optional[str]]]:
    """``(market key, note)`` of a listed market on Hyperliquid or xyz, or None. The note says when
    the name was mapped (SPY traded as xyz:SP500)."""
    s = str(listed).strip()
    if not s:
        return None
    if ":" in s:
        key = pa.market_key(s)
        return (key, None) if key in universe else None
    up = s.upper()
    base = pa.market_key(up)
    if up.endswith(("USDT", "USDC")) or markets.asset_class(up) == "crypto":
        return (base, None) if base in universe and ":" not in base else None
    name = ALIASES.get(up, up)
    key = f"xyz:{name}"
    if key in universe:
        return key, (None if name == up else f"{listed} traded as {key}")
    if up in universe:
        return up, None
    return None


def market_class(key: str) -> str:
    """crypto, equity, index, commodity, fx or private, for a market key."""
    if ":" not in key:
        return "crypto"
    return XYZ_CLASS.get(key.split(":", 1)[1], "equity")


GIVEN_CLASS = {"stock": "equity", "stocks": "equity", "equities": "equity", "equity": "equity",
               "us_equity": "equity", "etf": "index", "index": "index", "indices": "index", "crypto": "crypto",
               "commodity": "commodity", "commodities": "commodity", "fx": "fx", "forex": "fx"}


def written_class(listed: Sequence[str], given: Optional[str] = None) -> Optional[str]:
    """The asset class a strategy was written for: the manifest's word for it, else its first
    listed market that the tables can place (an ``xyz:`` name by ``XYZ_CLASS``)."""
    if given and GIVEN_CLASS.get(str(given).lower().replace("-", "_")):
        return GIVEN_CLASS[str(given).lower().replace("-", "_")]
    for m in listed:
        if ":" in str(m):
            c = market_class(pa.market_key(str(m)))
            if c != "private":
                return c
            continue
        c = markets.asset_class(str(m).split(":")[-1])
        if c in WRITTEN_CLASS:
            return WRITTEN_CLASS[c]
    return None


def kind_of(tags: Iterable[str]) -> str:
    tags = {str(t).lower() for t in tags or []}
    for tag, kind in KIND_TAGS:
        if tag in tags:
            return kind
    return "other"


# ---------------------------------------------------------------- saved backtests

def runs_index(rows: Iterable[Dict], universe: Dict[str, float]) -> Dict[str, Dict]:
    """Per strategy: the latest costed saved backtest of each market (single runs, and each market
    of a pooled run), and the verdict of its latest costed run against the pass bar."""
    out: Dict[str, Dict] = {}
    for r in rows:
        costs = r.get("costs") or {}
        if not (isinstance(costs, dict) and (costs.get("fee_bps") or 0) > 0):
            continue
        name, at = r.get("strategy"), r.get("started_at") or 0
        if not name:
            continue
        entry = out.setdefault(name, {"markets": {}, "latest": None})
        if entry["latest"] is None or at >= entry["latest"]["at"]:
            entry["latest"] = {"at": at, "verdict": r.get("verdict")}
        syms = r.get("symbols") or []
        per = []
        if len(syms) == 1:
            m = r.get("metrics") or {}
            per.append((syms[0], m.get("sharpe"), m.get("trades"), r.get("from_ts"), r.get("verdict")))
        for p in ((r.get("pooled") or {}).get("per_symbol") or []):
            per.append((p.get("symbol"), p.get("sharpe"), p.get("trades"), p.get("from_ts"), None))
        for sym, sharpe, trades, from_ts, verdict in per:
            hm = hl_market(str(sym or ""), universe)
            if hm is None or sharpe is None:
                continue
            key = hm[0]
            old = entry["markets"].get(key)
            if old is None or at >= old["at"]:
                weeks = max(1e-9, ((r.get("to_ts") or 0) - (from_ts or 0)) / WEEK_MS)
                entry["markets"][key] = {"at": at, "sharpe": sharpe, "trades": trades, "source": r.get("data_source"),
                                         "verdict": verdict, "listed_as": sym,
                                         "trades_per_week": round((trades or 0) / weeks, 3) if from_ts else None}
    return out


def read_runs(path: Path) -> List[Dict]:
    rows = []
    try:
        with open(path) as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


# ---------------------------------------------------------------- candidates

def read_manifest(folder: Path) -> Dict[str, Dict]:
    """``{name: entry}`` from ``manifest.json`` in a strategies folder or beside it: a list, or
    ``{"strategies": [...]}``. Optional: it says what the files do not. An entry has ``name`` and
    any of ``family`` (the idea it is a variation of), ``style``, ``markets``, ``asset_class`` and
    ``fingerprint`` (the version it was written for)."""
    out: Dict[str, Dict] = {}
    for p in (folder.parent / "manifest.json", folder / "manifest.json"):
        doc = _read(p)
        items = doc.get("strategies") if isinstance(doc, dict) else doc
        for e in items if isinstance(items, list) else []:
            if isinstance(e, dict) and e.get("name"):
                out[str(e["name"])] = e
    return out


def candidates(folders: Sequence[Path], loader: Callable[[Path], spec.Strategy] = spec.load_strategy
               ) -> Tuple[List[Dict], List[Dict]]:
    """Every strategy folder found, read once. Returns ``(candidates, left_out)``."""
    cands, left, seen = [], [], {}
    for fi, folder in enumerate(folders):
        folder = Path(folder)
        if not folder.is_dir():
            left.append({"strategy": None, "folder": str(folder), "why": "folder not found"})
            continue
        man = read_manifest(folder)
        for child in sorted(folder.iterdir()):
            if not (child / "strategy.md").exists():
                continue
            name = child.name
            if name in seen:
                left.append({"strategy": name, "folder": str(folder), "why": f"name already used in {seen[name]}"})
                continue
            seen[name] = str(folder)
            entry = man.get(name, {})
            try:
                s = loader(child)
            except Exception as e:  # noqa: BLE001 - one broken folder never stops the rest
                left.append({"strategy": name, "folder": str(folder), "why": f"does not load: {str(e)[:160]}"})
                continue
            fp = fingerprint.of(s) if s.built else None
            family = str(entry.get("family") or name)
            cands.append({
                "strategy": s.name, "folder": str(child), "source_folder": str(folder), "folder_rank": fi,
                "built": s.built, "universe": s.is_universe, "timeframe": s.timeframe, "lookback": int(s.lookback),
                "markets": [str(m) for m in (entry.get("markets") or s.markets or [])],
                "tags": list(s.tags or []),
                "kind": kind_of(list(s.tags or []) + [str(entry.get("style") or "")]),
                "family": family, "variation": family != name,
                "asset_class": written_class(entry.get("markets") or s.markets or [], entry.get("asset_class")),
                "fingerprint": fp,
                "manifest_fingerprint": entry.get("fingerprint"),
                "idea": (s.description or "").strip()[:600],
            })
    return cands, left


def market_order(c: Dict, runs: Dict[str, Dict], universe: Dict[str, float], extra: bool) -> List[Dict]:
    """The markets a strategy may take, best first, by the selection rule."""
    listed, seen = [], set()
    for m in c["markets"]:
        hm = hl_market(m, universe)
        if hm and hm[0] not in seen:
            seen.add(hm[0])
            listed.append({"symbol": hm[0], "listed_as": m, "note": hm[1], "market_origin": "listed"})
    by = (runs.get(c["strategy"]) or {}).get("markets") or {}
    for x in listed:
        x["backtest"] = by.get(x["symbol"])
    ranked = [x for x in listed if x["backtest"] and (x["backtest"]["trades"] or 0) >= MIN_RUN_TRADES]
    ranked.sort(key=lambda x: -float(x["backtest"]["sharpe"]))
    rest = [x for x in listed if x not in ranked]
    order = ranked + rest
    if extra and c["asset_class"]:
        pool = sorted(((v, k) for k, v in universe.items() if market_class(k) == c["asset_class"]),
                      key=lambda t: (-t[0], t[1]))
        for _vol, k in pool:
            if k not in seen:
                seen.add(k)
                order.append({"symbol": k, "listed_as": None, "note": None, "market_origin": "added",
                              "backtest": by.get(k)})
    return order


def choose(cands: Sequence[Dict], runs: Dict[str, Dict], universe: Dict[str, float], history: Dict[str, int],
           markets_per_strategy: int = DEFAULT_MARKETS, must_include: Sequence[Tuple[str, str]] = (),
           max_markets: int = MAX_MARKETS) -> Tuple[List[Dict], List[Dict], List[Tuple[str, str]]]:
    """The pairs by the selection rule. Pure: the same inputs give the same pairs.

    ``history`` maps ``"MARKET|tf"`` to the closed bars held; a series not in it is unknown and is
    returned in ``need`` (fetch it and call again). Returns ``(pairs, left_out, need)``."""
    k = max(1, int(markets_per_strategy))
    must = {(n, pa.market_key(m)) for n, m in must_include}
    left, keep = [], []
    for c in cands:
        why = None
        if not c["built"]:
            why = "no signal.py"
        elif c["universe"]:
            why = "ranks several markets at once"
        elif c["timeframe"] not in TIMEFRAMES:
            why = f"timeframe {c['timeframe']} (the group takes {', '.join(TIMEFRAMES)})"
        elif c["manifest_fingerprint"] and c["fingerprint"] != c["manifest_fingerprint"]:
            why = "its files differ from the fingerprint in the manifest"
        if why:
            left.append({"strategy": c["strategy"], "folder": c["source_folder"], "why": why})
            continue
        order = market_order(c, runs, universe, extra=k > 1)
        if not order:
            left.append({"strategy": c["strategy"], "folder": c["source_folder"],
                         "why": f"no listed market on Hyperliquid or xyz (listed: {', '.join(c['markets'][:6]) or 'none'})"})
            continue
        keep.append((c, order))

    need_bars = {c["strategy"]: max(c["lookback"], 50) + 1 for c, _ in keep}
    need: List[Tuple[str, str]] = []

    def enough(c, sym):
        h = history.get(f"{sym}|{c['timeframe']}")
        if h is None:
            if (sym, c["timeframe"]) not in need:
                need.append((sym, c["timeframe"]))
            return None
        return h >= need_bars[c["strategy"]]

    banned: set = set()
    for _round in range(max_markets + 2):
        picks: Dict[str, List[Dict]] = {}
        short: Dict[str, List[str]] = {}
        for c, order in keep:
            got = []
            for x in order:
                if x["symbol"] in banned and (c["strategy"], x["symbol"]) not in must:
                    continue
                ok = enough(c, x["symbol"])
                if ok is None:
                    break           # unknown history: wait for it before looking further down
                if ok:
                    got.append(x)
                else:
                    short.setdefault(c["strategy"], []).append(
                        f"{x['symbol']} {history[x['symbol'] + '|' + c['timeframe']]} bars")
                if len(got) >= k:
                    break
            for n, m in must:
                if n == c["strategy"]:
                    enough(c, m)        # its history is read and kept, though the pair is in either way
                if n == c["strategy"] and m not in {g["symbol"] for g in got}:
                    hit = next((x for x in order if x["symbol"] == m), None)
                    got.append(hit or {"symbol": m, "listed_as": None, "note": "must include",
                                       "market_origin": "added", "backtest": None})
            picks[c["strategy"]] = got
        if need:
            return [], left, need
        count: Dict[str, int] = {}
        for got in picks.values():
            for x in got:
                count[x["symbol"]] = count.get(x["symbol"], 0) + 1
        ranked = sorted(count, key=lambda m: (-count[m], -universe.get(m, 0.0), m))
        over = [m for m in ranked[max_markets:] if m not in {mm for _n, mm in must}]
        if not over:
            break
        banned |= set(over)

    pairs = []
    for c, order in keep:
        got = picks.get(c["strategy"]) or []
        if not got:
            why = "too little history: " + ", ".join(short.get(c["strategy"], [])[:3]) if short.get(c["strategy"]) \
                else "its markets are outside the fetched set"
            left.append({"strategy": c["strategy"], "folder": c["source_folder"], "why": why})
            continue
        bar = ((runs.get(c["strategy"]) or {}).get("latest") or {}).get("verdict")
        for rank, x in enumerate(got, 1):
            pairs.append({
                "id": f"{c['strategy']}:{x['symbol']}", "strategy": c["strategy"], "symbol": x["symbol"],
                "timeframe": c["timeframe"], "lookback": c["lookback"], "fingerprint": c["fingerprint"],
                "folder": c["folder"], "family": c["family"], "variation": c["variation"],
                "kind": c["kind"], "asset_class": c["asset_class"] or market_class(x["symbol"]),
                "market_rank": rank, "market_origin": x["market_origin"], "listed_as": x["listed_as"], "note": x["note"],
                "backtest": x.get("backtest"),
                "backtest_bar": {"pass": "passed", "fail": "failed"}.get(bar, "no saved run"),
                "history_bars": history.get(f"{x['symbol']}|{c['timeframe']}"),
                "idea": c["idea"],
            })
    return pairs, left, []


# ---------------------------------------------------------------- prices, shared and incremental

def _backoff_path() -> Path:
    return pa._cache_dir() / "backoff.json"      # noqa: SLF001 - beside the prices, so no group can have its name


def backed_off(source: str, now_s: Optional[float] = None) -> Optional[float]:
    """Until when this module stays away from ``source``: its own back-off after a rate limit, or
    the app-wide block. Its own is kept apart so it never blocks the trader's reads."""
    now_s = time.time() if now_s is None else now_s
    mine = (_read(_backoff_path(), {}) or {}).get(source)
    if mine and mine > now_s:
        return float(mine)
    return ratelimit.blocked_until(source)


def _default_fetch(source: str, key: str, tf: str, since_ms: Optional[int]) -> List[dict]:
    if since_ms is None:
        return data.load(source, key, tf, pa.CANDLES_KEPT)
    n = int((_now() - since_ms) // data.timeframe_ms(tf)) + 2
    return data.load(source, key, tf, max(2, min(n, pa.CANDLES_KEPT)))


def series(source: str, key: str, tf: str, now_ms: int, refresh: bool = True,
           fetch: Optional[Callable] = None) -> Tuple[List[dict], Dict]:
    """Closed candles of one market, from the shared cache. When a bar has closed since the last
    read, only the new bars (and the last one held, to catch a correction) are asked for.
    Returns the bars and ``{"fetched", "new", "changed_from"}``."""
    path = pa.candle_path(source, key, tf)       # the same cache the paper accounts read
    have = data.read_csv(path) if path.exists() else []
    tfm = data.timeframe_ms(tf)
    info = {"fetched": False, "new": 0, "changed_from": None}
    due = not have or have[-1]["ts"] + 2 * tfm <= now_ms
    if refresh and due:
        until = backed_off(source)
        if until:
            raise RateLimited(f"{source} is backed off until {ratelimit.until_text(until)}")
        since = have[-1]["ts"] if have else None     # the last bar held is read again
        try:
            got = (fetch or _default_fetch)(source, key, tf, since)
        except Exception as e:  # noqa: BLE001
            if "429" in str(e) or "rate-limit" in str(e).lower():
                marks = _read(_backoff_path(), {}) or {}
                marks[source] = time.time() + BACKOFF_S
                _write(_backoff_path(), marks)
                raise RateLimited(f"{source} answered with a rate limit; staying away {BACKOFF_S // 60} minutes") from e
            raise
        info["fetched"] = True
        old = {c["ts"]: c for c in have}
        for c in got:
            o = old.get(c["ts"])
            if o is not None and any(abs(float(o[f]) - float(c[f])) > 1e-12 for f in ("open", "high", "low", "close")):
                info["changed_from"] = c["ts"] if info["changed_from"] is None else min(info["changed_from"], c["ts"])
        merged = sorted({**old, **{c["ts"]: c for c in got}}.values(), key=lambda c: c["ts"])
        info["new"] = len(merged) - len(have)
        if info["new"] or info["changed_from"] is not None or not path.exists():
            pa.write_candles(path, merged)
        have = merged
        time.sleep(pa.REQUEST_GAP_S)
    return [c for c in have if c["ts"] + tfm <= now_ms], info


# ---------------------------------------------------------------- decisions kept on disk

def _memo_path(p: Dict, source: str) -> Path:
    d = _dir() / "memo"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{pa._safe(source)}-{pa._safe(p['strategy'])}-{p['fingerprint']}-{pa._safe(p['symbol'])}-{p['timeframe']}.json"  # noqa: SLF001


def encode_memo(memo: Dict[Tuple[int, str], Optional[dict]], tf_ms: int) -> Dict:
    """Holds as runs of bars per side held, other answers as they are: small on disk."""
    holds: Dict[str, List[List[int]]] = {}
    acts = {}
    for (ts, pos) in sorted(memo, key=lambda k: (k[1], k[0])):
        v = memo[(ts, pos)]
        if v is None:
            runs = holds.setdefault(pos, [])
            if runs and runs[-1][1] + tf_ms == ts:
                runs[-1][1] = ts
            else:
                runs.append([ts, ts])
        else:
            acts[f"{pos}|{ts}"] = v
    return {"tf": tf_ms, "holds": holds, "acts": acts}


def decode_memo(doc: Optional[Dict]) -> Dict[Tuple[int, str], Optional[dict]]:
    out: Dict[Tuple[int, str], Optional[dict]] = {}
    if not doc:
        return out
    tf = int(doc.get("tf") or 0)
    for pos, runs in (doc.get("holds") or {}).items():
        for a, b in runs:
            t = a
            while t <= b and tf > 0:
                out[(t, pos)] = None
                t += tf
    for k, v in (doc.get("acts") or {}).items():
        pos, ts = k.split("|", 1)
        out[(int(ts), pos)] = v
    return out


class KeptLeg(pa.Leg):
    """A leg whose answers are also kept by bar time, so the next process can reuse them. Only an
    answer made on a full window of ``lookback`` bars is kept: it is then the same for every group
    that reads this market, whatever its start."""

    def __init__(self, *a, kept: Optional[Dict] = None, **kw):
        super().__init__(*a, **kw)
        self.kept = kept if kept is not None else {}

    def signal(self, i: int, position: str) -> Optional[dict]:
        key = (i, position)
        if key in self.memo:
            return self.memo[key]
        tkey = (self.c[i]["ts"], position)
        if tkey in self.kept:
            self.memo[key] = self.kept[tkey]
            return self.memo[key]
        v = super().signal(i, position)
        if "funding" in (self.s.inputs or []) and self.c[i].get("funding") is None:
            return v                      # not read yet: ask again once it is, never keep this answer
        if i + 1 >= self.s.lookback:      # only answers made on a full window are the same for every reader
            self.kept[tkey] = v
        return v


# ---------------------------------------------------------------- the group file

def _plan_rules(rules: Dict) -> Dict:
    return pa.validate_rules({k: v for k, v in rules.items() if k in pa.RULES or k in pa.OPTIONAL})


def make_plan(name: str, folders: Sequence[Path], rules: Dict, settings: Dict, snapshot: Dict,
              run_rows: Sequence[Dict], markets_per_strategy: int = DEFAULT_MARKETS,
              must_include: Sequence[Tuple[str, str]] = (), tried_extra: int = 0,
              history_for: Optional[Callable[[str, str], int]] = None,
              loader: Callable[[Path], spec.Strategy] = spec.load_strategy) -> Dict:
    """The group as it will start: pairs chosen by the fixed rule, the rules, and the promotion
    rule with its digest. Prices are read only to learn how much history each market has."""
    universe = _universe(snapshot)
    runs = runs_index(run_rows, universe)
    cands, left0 = candidates(folders, loader)
    history: Dict[str, int] = {}
    errors: Dict[str, str] = {}
    while True:
        pairs, left, need = choose(cands, runs, universe, history, markets_per_strategy, must_include)
        if not need:
            break
        for sym, tf in need:
            try:
                history[f"{sym}|{tf}"] = int(history_for(sym, tf)) if history_for else 0
            except RateLimited:
                raise
            except Exception as e:  # noqa: BLE001 - a market without data is a market with no history
                history[f"{sym}|{tf}"] = 0
                errors[f"{sym}|{tf}"] = str(e)[:160]
    strategies = sorted({p["strategy"] for p in pairs})
    families = sorted({p["family"] for p in pairs})
    tried = len(cands) + len(left0) + int(tried_extra or 0)
    promo = dict(PROMOTION, trials={"strategies_tried": tried, "pairs": len(pairs),
                                    "strategies_in_group": len(strategies), "families": len(families),
                                    "counts": "every strategy found in the folders (built or not, kept or "
                                              "not), plus tried_extra"})
    plan = {
        "kind": "paper-group-plan", "id": name, "paper_only": True, "made_at": _now(),
        "rules": rules, "settings": settings, "markets_per_strategy": int(markets_per_strategy),
        "selection": {"rule": SELECTION_RULE, "aliases": ALIASES, "xyz_class": XYZ_CLASS,
                      "min_run_trades": MIN_RUN_TRADES, "max_markets": MAX_MARKETS,
                      "folders": [str(f) for f in folders], "runs_rows": len(run_rows),
                      "runs_digest": _digest([(r.get("strategy"), r.get("started_at")) for r in run_rows]),
                      "must_include": [list(x) for x in must_include], "snapshot": snapshot,
                      "history": history, "history_errors": errors,
                      "left_out": sorted(left0 + left, key=lambda x: (str(x["strategy"]), x["why"]))},
        "promotion": promo, "promotion_digest": _digest(promo),
        "pairs": sorted(pairs, key=lambda p: p["id"]),
    }
    plan["selection"]["digest"] = _digest({"pairs": plan["pairs"], "rule": SELECTION_RULE})
    return plan


def start(plan: Dict, now_ms: Optional[int] = None, name: Optional[str] = None, start_ts: Optional[int] = None,
          past: bool = False, pin: Callable[[spec.Strategy], str] = versions.save,
          loader: Callable[[Path], spec.Strategy] = spec.load_strategy) -> Dict:
    """Save a group from a plan. It starts at the next 00:00 UTC (``start_ts`` for a check on past
    data, which is labelled so). Every pair is pinned: its files are copied by their fingerprint,
    and a pair whose files changed since the plan is left out and listed."""
    now_ms = _now() if now_ms is None else now_ms
    if _digest(plan["promotion"]) != plan.get("promotion_digest"):
        raise ValueError("the promotion rule in this plan does not match its digest: it was edited after the plan")
    gid = pa._safe(name or plan["id"])  # noqa: SLF001
    path = _dir() / f"{gid}.json"
    if path.exists():
        raise ValueError(f"a paper group called {gid} already exists")
    pairs, dropped, pinned = [], [], {}
    for p in plan["pairs"]:
        key = (p["strategy"], p["fingerprint"])
        if key not in pinned:
            try:
                s = loader(Path(p["folder"]))
                fp = fingerprint.of(s)
                pinned[key] = pin(s) if fp == p["fingerprint"] else f"its files changed since the plan ({fp})"
            except Exception as e:  # noqa: BLE001
                pinned[key] = f"could not be pinned: {str(e)[:120]}"
        if pinned[key] == p["fingerprint"]:
            pairs.append(p)
        else:
            dropped.append({"strategy": p["strategy"], "symbol": p["symbol"], "why": pinned[key]})
    st = int(start_ts) if start_ts is not None else next_day_start(now_ms)
    group = {
        "kind": "paper-group", "id": gid, "paper_only": True, "created_at": now_ms, "start_ts": st,
        "stopped_at": None, "past_data": bool(past),
        "label": ("past data: these strategies and markets were chosen on this same history, so it flatters them"
                  if past else "forward: every bar after the start is new to every strategy"),
        "rules": plan["rules"], "settings": plan["settings"], "markets_per_strategy": plan["markets_per_strategy"],
        "selection": plan["selection"], "promotion": plan["promotion"], "promotion_digest": plan["promotion_digest"],
        "pairs": pairs, "left_at_start": dropped, "plan_made_at": plan.get("made_at"),
    }
    _write(path, group)
    return group


def read_group(gid: str) -> Dict:
    g = _read(_dir() / f"{pa._safe(gid)}.json")  # noqa: SLF001
    if g is None:
        raise ValueError(f"no paper group {gid!r}. Known: {', '.join(list_groups()) or 'none yet'}")
    return g


def list_groups() -> List[str]:
    return sorted(p.name[:-5] for p in _dir().glob("*.json")
                  if not p.name.endswith((".status.json", ".state.json")))


def stop(gid: str, now_ms: Optional[int] = None) -> Dict:
    g = read_group(gid)
    if not g.get("stopped_at"):
        g["stopped_at"] = _now() if now_ms is None else now_ms
        _write(_dir() / f"{g['id']}.json", g)
    return g


# ---------------------------------------------------------------- the lock

class _Lock:
    """A lock file of this group's own: a second refresh skips instead of waiting."""

    def __init__(self, gid: str):
        self.path = _dir() / f"{gid}.lock"
        self.fd = None

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        if fcntl is not None:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                os.close(self.fd)
                self.fd = None
                if e.errno in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                    raise Busy("another refresh of this group is running") from e
                raise
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            if fcntl is not None:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
        return False


# ---------------------------------------------------------------- refresh

def _load_pair_strategy(p: Dict, cache: Dict) -> spec.Strategy:
    key = (p["strategy"], p["fingerprint"])
    if key not in cache:
        folder = versions.copy_dir(p["fingerprint"], p["strategy"])
        try:
            if (folder / "strategy.md").exists():
                s = spec.load_strategy(folder)
            else:
                s = spec.load_strategy(Path(p["folder"]))
            if fingerprint.of(s) != p["fingerprint"]:
                raise ValueError(f"the files of {p['strategy']} are no longer version {p['fingerprint']}")
            s.fingerprint = p["fingerprint"]
            cache[key] = s
        except Exception as e:  # noqa: BLE001
            cache[key] = e
    if isinstance(cache[key], Exception):
        raise cache[key]
    return cache[key]


def _trim(bars: List[dict], start_ts: int, tf_ms: int, warm: int, lookback: int) -> List[dict]:
    lo = start_ts - (warm + lookback + 2) * tf_ms
    return bars[bisect.bisect_left([c["ts"] for c in bars], lo):]


def _pair_row(p: Dict, res: Dict, rules: Dict) -> Dict:
    start = float(rules["start_balance"])
    target = start * (1 + rules["profit_target_pct"] / 100)
    floor = start * (1 - rules["max_loss"]["pct"] / 100)
    trades = res["trade_list"]
    rs = [t["r"] for t in trades]
    eq = res["final_equity"]
    op = res["open_positions"][0] if res["open_positions"] else None
    return {
        "id": p["id"], "strategy": p["strategy"], "symbol": p["symbol"], "market_origin": p["market_origin"],
        "status": res["status"], "reason": res["reason"], "days": res["days"],
        "return_pct": res["return_pct"], "worst_drop_pct": res["worst_drop_pct"], "trades": res["trades"],
        "wins": res["wins"], "mean_r": _mean(rs), "fees_usd": res["fees_usd"], "funding_usd": res["funding_usd"],
        "open": ({"side": op["side"], "entry": op["entry"], "stop": op["stop"], "target": op["target"],
                  "since": op["since"], "unrealized": op["unrealized"]} if op else None),
        "progress": {"equity": eq, "start_balance": round(start, 2), "target_equity": round(target, 2), "to_target_usd": round(target - eq, 2),
                     "target_done_pct": round(100 * (eq - start) / (target - start), 1),
                     "max_loss_floor": round(floor, 2), "room_to_floor_usd": round(eq - floor, 2),
                     "lowest_equity": res["lowest_equity"],
                     "daily_loss_pct": (rules["daily_loss"] or {}).get("pct")},
    }


def _dated(trades: Sequence[Dict]) -> List[Tuple[float, int]]:
    return [(float(t["r"]), _day(t["exit_ts"])) for t in trades]


def _blocks(dated: Sequence[Tuple[float, int]]) -> List[float]:
    """The sum of R of each UTC day with a closed trade."""
    by: Dict[int, float] = {}
    for r, d in dated:
        by[d] = by.get(d, 0.0) + r
    return [by[d] for d in sorted(by)]


def deflated_of(blocks: Sequence[float], trials: int) -> Optional[float]:
    if len(blocks) < 3:
        return None
    m = deflated.return_moments(list(blocks))
    if not m["sd"]:
        return None
    return round(deflated.deflated_sharpe_ratio(m["mean"] / m["sd"], int(m["n"]), m["skew"], m["kurtosis"],
                                                max(1, int(trials)), deflated.fallback_variance(int(m["n"]))), 4)


def no_edge_pass(n_trades: int, rules: Dict, risk_usd: float, rs: Optional[Sequence[float]] = None,
                 target_r: float = 3.0) -> float:
    """The chance that a trader with no edge passes within ``n_trades`` trades: the same trades
    moved to an average of zero (``odds.no_edge``) when there are 20 or more, else a coin that
    wins ``target_r`` R a share 1 / (1 + target_r) of the time and loses 1 R otherwise. Exact
    (a walk over a grid of half R steps), so the same inputs always give the same figure. The
    daily limit is left out, which makes a lucky pass a little more likely: a fair test, if harsh."""
    if n_trades <= 0 or risk_usd <= 0:
        return 0.0
    start = float(rules["start_balance"])
    up = start * rules["profit_target_pct"] / 100 / risk_usd
    down = start * rules["max_loss"]["pct"] / 100 / risk_usd
    step = 0.5
    if rs is not None and len(rs) >= 20:
        mean = sum(rs) / len(rs)
        moves: Dict[int, float] = {}
        for r in rs:
            k = int(round((r - mean) / step))
            moves[k] = moves.get(k, 0.0) + 1.0 / len(rs)
    else:
        w = 1.0 / (1.0 + target_r)
        moves = {int(round(target_r / step)): w, int(round(-1 / step)): 1 - w}
    hi, lo = int(round(up / step)), -int(round(down / step))
    dist = {0: 1.0}
    passed = 0.0
    for _ in range(int(n_trades)):
        nxt: Dict[int, float] = {}
        for x, px in dist.items():
            for mv, pm in moves.items():
                y = x + mv
                if y >= hi:
                    passed += px * pm
                elif y > lo:
                    nxt[y] = nxt.get(y, 0.0) + px * pm
        dist = nxt
        if not dist:
            break
    return round(passed, 9)


def luck(pair_rows: Sequence[Dict], pairs: Sequence[Dict], rules: Dict, settings: Dict, trials: int,
         rs_of: Dict[str, List[float]], draws: int = 4000) -> Dict:
    """How many pairs would pass by luck alone, beside how many did. The expected count does not
    depend on how related the pairs are; how far above it the count can land does, so the high
    end is given twice: as if every pair were independent, and as if the variations of one idea
    (a family) passed or failed together."""
    risk = float(rules["start_balance"]) * float(settings["risk_pct"]) / 100
    fam = {p["id"]: p["family"] for p in pairs}
    tr = float(settings.get("default_target_r") or 3.0)
    ps = {}
    for row in pair_rows:
        if row.get("status") in (None, "error"):
            continue
        ps[row["id"]] = no_edge_pass(row.get("trades") or 0, rules, risk, rs_of.get(row["id"]), tr)
    expected = sum(ps.values())
    rng = random.Random(SEED)
    idx = sorted(ps)
    indep = sorted(sum(1 for i in idx if rng.random() < ps[i]) for _ in range(draws))
    clusters: Dict[str, List[float]] = {}
    for i in idx:
        clusters.setdefault(fam.get(i, i), []).append(ps[i])
    keys = sorted(clusters)
    rel = sorted(sum(len(clusters[k]) for k in keys if rng.random() < sum(clusters[k]) / len(clusters[k]))
                 for _ in range(draws))
    actual = sum(1 for r in pair_rows if r.get("status") == "passed")
    hi_i, hi_r = indep[int(0.9 * draws)] if draws else 0, rel[int(0.9 * draws)] if draws else 0
    says = (f"With {trials} strategies tried, about {expected:.1f} of these {len(ps)} accounts would pass by luck "
            f"alone (up to {hi_i} as if unrelated, up to {hi_r} if related variations move together); "
            f"{actual} passed. Some will look good by chance, so a pass alone proves nothing.")
    return {"expected": round(expected, 2), "high_independent": hi_i, "high_related": hi_r, "actual": actual,
            "accounts": len(ps), "trials": trials, "method": "no-edge walk per account at its own trade count; "
            "90th percentile of 4000 draws, seed 1729", "says": says}


def _judge(rows_by_strategy: Dict[str, List[Dict]], trades_by_strategy: Dict[str, List[Dict]],
           meta: Dict[str, Dict], promo: Dict) -> Tuple[List[Dict], List[Dict]]:
    """Strategy rows and family rows, each labelled by the saved promotion rule."""
    trials = int((promo.get("trials") or {}).get("strategies_tried") or 1)
    need = int(promo["min_effective_trades"])
    srows = []
    for name in sorted(rows_by_strategy):
        rows = rows_by_strategy[name]
        trades = trades_by_strategy.get(name, [])
        dated = _dated(trades)
        rs = [r for r, _ in dated]
        ok_rows = [r for r in rows if r["status"] != "error"]
        statuses = {r["status"] for r in rows}
        if not ok_rows:
            status = "error"
        elif all(r["status"] == "not started" for r in ok_rows):
            status = "not started"
        elif "passed" in statuses:
            status = "passed"
        elif all(r["status"] == "failed" for r in ok_rows):
            status = "failed"
        else:
            status = "running"
        with_trades = [r for r in ok_rows if r["trades"]]
        m = meta[name]
        srows.append({
            "strategy": name, "family": m["family"], "variation": m["variation"],
            "timeframe": m["timeframe"], "asset_class": m["asset_class"], "kind": m["kind"],
            "backtest_bar": m["backtest_bar"], "markets": [r["symbol"] for r in rows], "status": status,
            "pace_trades_per_week": m.get("pace_trades_per_week"),
            "reasons": sorted({r["reason"] for r in rows if r.get("reason")}),
            "errors": [r["error"] for r in rows if r.get("error")][:3],
            "trades": len(rs), "effective_trades": len({d for _, d in dated}),
            "wins": sum(1 for r in rs if r > 0), "mean_r": _mean(rs),
            "positive_markets": f"{sum(1 for r in with_trades if (r['mean_r'] or 0) > 0)}/{len(ok_rows)}",
            "return_pct": _mean([r["return_pct"] for r in ok_rows]),
            "worst_drop_pct": max((r["worst_drop_pct"] for r in ok_rows), default=None),
            "fees_usd": round(sum(r["fees_usd"] for r in ok_rows), 2),
            "open": sum(1 for r in ok_rows if r.get("open")),
            "deflated_sharpe": deflated_of(_blocks(dated), trials),
        })
    fam: Dict[str, List[Dict]] = {}
    for r in srows:
        fam.setdefault(r["family"], []).append(r)
    frows = []
    fhold = {}
    fr = promo["family"]
    for f in sorted(fam):
        members = fam[f]
        traded = [r for r in members if r["trades"]]
        pos = sum(1 for r in traded if (r["mean_r"] or 0) > fr["median_mean_r_above"])
        med = _median([r["mean_r"] for r in traded])
        dated = [x for r in members for x in _dated(trades_by_strategy.get(r["strategy"], []))]
        share = pos / len(traded) if traded else None
        holds = bool(traded) and share > fr["positive_share_above"] and med is not None and med > fr["median_mean_r_above"]
        fhold[f] = (holds, pos, len(traded), med)
        eff = len({d for _, d in dated})
        frows.append({"family": f, "members": len(members), "with_trades": len(traded), "positive": pos,
                      "median_mean_r": med, "trades": len(dated), "effective_trades": eff,
                      "holds_up": holds if eff >= need else None,
                      "label": "too early" if eff < need else ("holds up" if holds else "does not hold up"),
                      "passed": sum(1 for r in members if r["status"] == "passed"),
                      "failed": sum(1 for r in members if r["status"] == "failed")})
    for r in srows:
        holds, pos, n, med = fhold[r["family"]]
        if r["status"] == "error":
            r["label"], r["label_why"] = None, "error: " + "; ".join(r["errors"])[:200]
        elif r["effective_trades"] < need:
            r["label"], r["label_why"] = "too early", f"{r['effective_trades']} of {need} trade days"
        elif (r["mean_r"] or 0) <= promo["mean_r_above"]:
            r["label"], r["label_why"] = "no", "mean R after costs is not above 0"
        elif (r["deflated_sharpe"] or 0) < promo["deflated_sharpe_min"]:
            r["label"], r["label_why"] = "no", (f"could be luck: {round(100 * (r['deflated_sharpe'] or 0))}% after "
                                                f"{trials} tries, needs {round(100 * promo['deflated_sharpe_min'])}%")
        elif not holds:
            r["label"], r["label_why"] = "no", (f"its family does not hold up: {pos} of {n} variations positive, "
                                                f"middle mean R {med}")
        else:
            r["label"], r["label_why"] = "worth a closer look", "every part of the rule holds; this switches nothing on"
    return srows, frows


def refresh(gid: str, now_ms: Optional[int] = None, fetch_prices: bool = True, force: bool = False,
            fetch: Optional[Callable] = None,
            funding_fetch: Optional[Callable] = None) -> Dict:
    """Read every pair of a group to now and write what it shows. Safe from a background thread:
    it holds only this group's own lock file, and skips (``Busy``) when another refresh holds it."""
    with _Lock(pa._safe(gid)):  # noqa: SLF001
        return _refresh(gid, now_ms, fetch_prices, force, fetch, funding_fetch)


def _refresh(gid, now_ms, fetch_prices, force, fetch, funding_fetch) -> Dict:
    t0, cpu0 = time.time(), time.process_time()
    g = read_group(gid)
    now_ms = _now() if now_ms is None else now_ms
    end = min(now_ms, g["stopped_at"]) if g.get("stopped_at") else now_ms
    rules = _plan_rules(g["rules"])
    settings = g["settings"]
    warm = int(settings.get("warmup_bars", pa.WARMUP_BARS))
    promo_ok = _digest(g["promotion"]) == g.get("promotion_digest")
    src = rules["price_source"]
    stp = _dir() / f"{g['id']}.state.json"
    st = _read(stp, {}) or {}
    st_series = st.setdefault("series", {})
    st_fund = st.setdefault("funding", {})
    old = _read(_dir() / f"{g['id']}.status.json", {}) or {}
    old_rows = {r["id"]: r for r in old.get("pairs", [])}
    old_rs = st.setdefault("rs", {})
    ddir = _dir() / f"{g['id']}.detail"
    ddir.mkdir(exist_ok=True)

    by_series: Dict[Tuple[str, str], List[Dict]] = {}
    for p in g["pairs"]:
        by_series.setdefault((p["symbol"], p["timeframe"]), []).append(p)
    requests = simulated = 0
    stale, limited = [], None
    dirty_series, dirty_market = set(), set()
    funding_rows: Dict[str, Optional[List]] = {}
    # 1. prices: one series after another, only what is new
    for (sym, tf) in sorted(by_series):
        skey = f"{sym}|{tf}"
        try:
            bars, info = series(src, sym, tf, end, refresh=fetch_prices and limited is None and end >= g["start_ts"] - DAY_MS,
                                fetch=fetch)
        except RateLimited as e:
            limited = str(e)
            bars, info = series(src, sym, tf, end, refresh=False)
        except Exception as e:  # noqa: BLE001 - a market without data is marked, the rest go on
            st_series[skey] = {**st_series.get(skey, {}), "error": str(e)[:160]}
            stale.append(skey)
            continue
        requests += info["fetched"]
        last = bars[-1]["ts"] if bars else None
        prev = st_series.get(skey, {})
        if info["changed_from"] is not None or last != prev.get("last") or prev.get("error"):
            dirty_series.add(skey)
        st_series[skey] = {"last": last, "bars": len(bars), "changed_from": info["changed_from"]}
    # 2. funding: once per market, from the start, not more than every few hours
    if rules["funding"]:
        since: Dict[str, int] = {}        # a strategy that reads funding needs it over its warm-up too
        cache0: Dict = {}
        for p in g["pairs"]:
            try:
                s = _load_pair_strategy(p, cache0)
            except Exception:  # noqa: BLE001 - said on its own row below
                continue
            if "funding" in (s.inputs or []):
                back = (warm + s.lookback + 2) * data.timeframe_ms(p["timeframe"])
                since[p["symbol"]] = min(since.get(p["symbol"], g["start_ts"]), g["start_ts"] - back)
        for sym in sorted({s for s, _ in by_series}):
            f_from = min(g["start_ts"] - DAY_MS, since.get(sym, g["start_ts"]))
            f = st_fund.get(sym, {})
            due = fetch_prices and limited is None and end > g["start_ts"] and (
                force or now_ms - (f.get("at") or 0) >= FUNDING_EVERY_MS)
            got = False
            try:
                rows = pa.funding(src, sym, f_from, end, refresh=due, fetch=funding_fetch)
                requests += bool(due)
                got = due
            except Exception as e:  # noqa: BLE001
                if "429" in str(e) or "rate-limit" in str(e).lower():
                    limited = limited or f"funding: {str(e)[:120]}"
                rows = pa.funding(src, sym, f_from, end, refresh=False, fetch=funding_fetch)
            funding_rows[sym] = rows
            n = len(rows or [])
            if n != f.get("rows") or rows is None:
                dirty_market.add(sym)
            st_fund[sym] = {"at": now_ms if got else f.get("at"), "rows": n}    # a failed read is tried again next time

    # 3. the solo accounts, series by series so only one market's bars are in memory at a time
    cache: Dict = {}
    rows_out: Dict[str, Dict] = {}
    trades_by: Dict[str, List[Dict]] = {}
    for (sym, tf) in sorted(by_series):
        skey = f"{sym}|{tf}"
        plist = by_series[(sym, tf)]
        redo = force or skey in dirty_series or sym in dirty_market or any(p["id"] not in old_rows for p in plist) \
            or any(old_rows.get(p["id"], {}).get("as_of_bar") != st_series.get(skey, {}).get("last") for p in plist)
        if skey in stale:
            why = st_series[skey]["error"]
            for p in plist:
                prev = old_rows.get(p["id"])
                rows_out[p["id"]] = ({**prev, "stale": why} if prev and prev.get("status") != "error"
                                     else _error_row(p, f"no data: {why}"))
                if prev and prev.get("status") != "error":
                    trades_by.setdefault(p["strategy"], []).extend(
                        (_read(ddir / f"{pa._safe(p['strategy'])}.json", {}) or {}).get("trades_of", {}).get(p["id"], []))  # noqa: SLF001
            continue
        if not redo:
            for p in plist:
                rows_out[p["id"]] = old_rows[p["id"]]
                trades_by.setdefault(p["strategy"], []).extend(
                    (_read(ddir / f"{pa._safe(p['strategy'])}.json", {}) or {}).get("trades_of", {}).get(p["id"], []))  # noqa: SLF001
            continue
        bars_all, _ = series(src, sym, tf, end, refresh=False)
        tfm = data.timeframe_ms(tf)
        changed = st_series.get(skey, {}).get("changed_from")
        for p in plist:
            try:
                if end < g["start_ts"]:
                    rows_out[p["id"]] = {**_base_row(p), "status": "not started", "as_of_bar": st_series[skey]["last"]}
                    continue
                s = _load_pair_strategy(p, cache)
                bars = _trim(bars_all, g["start_ts"], tfm, warm, s.lookback)
                if len(bars) < max(s.lookback, 50) + 1:
                    raise ValueError(f"too little history: {len(bars)} closed {tf} bars of {sym}")
                kept = decode_memo(_read(_memo_path(p, src)))
                if changed is not None:
                    kept = {k: v for k, v in kept.items() if k[0] < changed}
                cap, why = pa.leverage_cap(sym, rules)
                leg = KeptLeg(s, sym, bars, exits_mod.merge(settings.get("exits"), s.exits), cap, why,
                              funding_rows.get(sym), label=p["id"], kept=kept)
                res = pa.simulate([leg], rules, settings, g["start_ts"], end_ts=end, keep_curve=True)
                simulated += 1
                if leg.calls:
                    _write(_memo_path(p, src), encode_memo(leg.kept, tfm))
                row = {**_base_row(p), **_pair_row(p, res, rules), "as_of_bar": st_series[skey]["last"]}
                rows_out[p["id"]] = row
                trades_by.setdefault(p["strategy"], []).extend(res["trade_list"])
                old_rs[p["id"]] = [t["r"] for t in res["trade_list"]]
                _put_detail(ddir, p, row, res)
            except Exception as e:  # noqa: BLE001 - one bad strategy never breaks the group
                rows_out[p["id"]] = {**_error_row(p, str(e)[:200]), "as_of_bar": st_series[skey].get("last")}
    # 4. judge, count luck, write
    meta: Dict[str, Dict] = {}
    for p in g["pairs"]:
        m = meta.setdefault(p["strategy"], {**p, "pace_trades_per_week": None})
        tpw = (p.get("pace") or {}).get("trades_per_week")
        if tpw is not None:
            m["pace_trades_per_week"] = round((m["pace_trades_per_week"] or 0.0) + tpw, 3)
    by_strategy: Dict[str, List[Dict]] = {}
    for p in g["pairs"]:
        by_strategy.setdefault(p["strategy"], []).append(rows_out[p["id"]])
    srows, frows = _judge(by_strategy, trades_by, meta, g["promotion"])
    if not promo_ok:
        for r in srows:
            r["label"], r["label_why"] = None, "the promotion rule in the group file was edited: no labels"
    prow = [rows_out[p["id"]] for p in g["pairs"]]
    trials = int(g["promotion"]["trials"]["strategies_tried"])
    lk = luck(prow, g["pairs"], rules, settings, trials, old_rs)
    summary = _summary(g, srows, frows, prow, lk, promo_ok, end)
    summary["refresh"] = {"at": now_ms, "due_by": due_by(g, now_ms), "seconds": round(time.time() - t0, 2),
                          "cpu_seconds": round(time.process_time() - cpu0, 2), "max_rss_mb": _rss_mb(),
                          "requests": requests, "simulated_pairs": simulated, "stale_series": stale,
                          "rate_limited": limited,
                          "no_funding": sorted(s for s, rows in funding_rows.items() if not rows)}
    out = {"summary": summary, "strategies": srows, "families": frows, "pairs": prow}
    _write(_dir() / f"{g['id']}.status.json", out)
    _write(stp, st)
    return out


def _rss_mb() -> Optional[float]:
    if resource is None:
        return None
    unit = 1024 * 1024 if sys.platform == "darwin" else 1024     # bytes there, kilobytes elsewhere
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / unit, 1)


def due_by(g: Dict, now_ms: int) -> Optional[int]:
    """When the next refresh should be done at the latest: after the next candle close of the group's
    shortest timeframe. None for a stopped group, which needs none."""
    if g.get("stopped_at") or not g["pairs"]:
        return None
    return max(next_close(g, now_ms), g["start_ts"]) + AFTER_CLOSE_S * 1000 + LATE_MS


def next_close(g: Dict, now_ms: int) -> int:
    tf = min(data.timeframe_ms(p["timeframe"]) for p in g["pairs"])
    return now_ms // tf * tf + tf


def _base_row(p: Dict) -> Dict:
    return {"id": p["id"], "strategy": p["strategy"], "symbol": p["symbol"], "market_origin": p["market_origin"],
            "status": "running", "reason": None, "days": 0, "return_pct": 0.0, "worst_drop_pct": 0.0, "trades": 0,
            "wins": 0, "mean_r": None, "fees_usd": 0.0, "funding_usd": 0.0, "open": None, "progress": None}


def _error_row(p: Dict, why: str) -> Dict:
    return {**_base_row(p), "status": "error", "error": why}


def _put_detail(ddir: Path, p: Dict, row: Dict, res: Dict) -> None:
    path = ddir / f"{pa._safe(p['strategy'])}.json"  # noqa: SLF001
    d = _read(path, {}) or {}
    d.update({"strategy": p["strategy"], "family": p["family"], "idea": p.get("idea"), "timeframe": p["timeframe"],
              "kind": p["kind"], "asset_class": p["asset_class"], "fingerprint": p["fingerprint"]})
    d.setdefault("pairs", {})[p["id"]] = {
        **row, "listed_as": p.get("listed_as"), "note": p.get("note"), "backtest": p.get("backtest"),
        "curve": pa.backtest._downsample(res.get("curve") or [], CURVE_POINTS),  # noqa: SLF001
        "open_positions": res["open_positions"], "limited": res["limited"],
    }
    d.setdefault("trades_of", {})[p["id"]] = [
        {k: t[k] for k in ("side", "entry_ts", "exit_ts", "entry", "exit", "pnl", "r", "fees", "funding", "exit_reason")}
        for t in res["trade_list"]]
    _write(path, d)


def _summary(g: Dict, srows: List[Dict], frows: List[Dict], prow: List[Dict], lk: Dict, promo_ok: bool,
             as_of: int) -> Dict:
    def count(rows, key):
        out: Dict[str, int] = {}
        for r in rows:
            out[str(r.get(key))] = out.get(str(r.get(key)), 0) + 1
        return out
    top = sorted((r for r in srows if r["trades"]), key=lambda r: (-(r["mean_r"] or 0), r["strategy"]))[:10]
    return {
        "id": g["id"], "paper_only": True, "label": g["label"], "past_data": g.get("past_data", False),
        "rules": g["rules"].get("name"), "risk_pct": g["settings"]["risk_pct"],
        "default_target_r": g["settings"].get("default_target_r"), "start_ts": g["start_ts"],
        "start": pa._date(g["start_ts"]), "as_of": as_of, "stopped_at": g.get("stopped_at"),  # noqa: SLF001
        "markets_per_strategy": g.get("markets_per_strategy", 1),
        "strategies": len(srows), "families": len(frows), "pairs": len(prow),
        "markets": len({r["symbol"] for r in prow}),
        "pair_status": count(prow, "status"), "strategy_status": count(srows, "status"),
        "labels": count(srows, "label"), "family_labels": count(frows, "label"),
        "trades": sum(r["trades"] for r in prow), "luck": lk,
        "promotion": g["promotion"], "promotion_intact": promo_ok,
        "top_by_mean_r": [{"strategy": r["strategy"], "mean_r": r["mean_r"], "trades": r["trades"],
                           "label": r["label"]} for r in top],
        "says": _says(g, srows, prow, lk, as_of),
    }


def _says(g: Dict, srows: List[Dict], prow: List[Dict], lk: Dict, as_of: int) -> str:
    if as_of < g["start_ts"]:
        return f"Starts {pa._date(g['start_ts'])} 00:00 UTC. Paper only: no order is ever sent."  # noqa: SLF001
    n = {k: sum(1 for r in prow if r["status"] == k) for k in ("passed", "failed", "running", "error")}
    look = sum(1 for r in srows if r.get("label") == "worth a closer look")
    head = "Past data, chosen on it: " if g.get("past_data") else ""
    return (f"{head}{len(prow)} solo accounts: {n['passed']} passed, {n['failed']} failed, {n['running']} running, "
            f"{n['error']} with an error. {look} strategies worth a closer look. {lk['says']} Paper only.")


# ---------------------------------------------------------------- pace, before the start

def pace(plan: Dict, days: int = 60, now_ms: Optional[int] = None) -> Dict:
    """Trades per week of each pair over the last ``days`` of cached bars, with no account limits,
    from the same engine. Past data: a guide to timing only."""
    now_ms = _now() if now_ms is None else now_ms
    rules = _plan_rules({**plan["rules"], "profit_target_pct": 10_000, "max_loss": {"pct": 99, "kind": "static"},
                         "daily_loss": None})
    settings = plan["settings"]
    start_ts = (now_ms - days * DAY_MS) // DAY_MS * DAY_MS
    out, cache = {}, {}
    by_series: Dict[Tuple[str, str], List[Dict]] = {}
    for p in plan["pairs"]:
        by_series.setdefault((p["symbol"], p["timeframe"]), []).append(p)
    for (sym, tf), plist in sorted(by_series.items()):
        bars_all, _ = series(rules["price_source"], sym, tf, now_ms, refresh=False)
        for p in plist:
            try:
                s = _load_pair_strategy(p, cache)
                bars = _trim(bars_all, start_ts, data.timeframe_ms(tf), int(settings.get("warmup_bars", pa.WARMUP_BARS)),
                             s.lookback)
                if len(bars) < max(s.lookback, 50) + 1:
                    raise ValueError(f"too little history: {len(bars)} closed {tf} bars of {sym}")
                cap, why = pa.leverage_cap(sym, rules)
                leg = pa.Leg(s, sym, bars, exits_mod.merge(settings.get("exits"), s.exits), cap, why, None,
                             label=p["id"])
                res = pa.simulate([leg], {**rules, "funding": False}, settings, start_ts, end_ts=now_ms)
                tl = res["trade_list"]
                weeks = max(1e-9, (now_ms - start_ts) / WEEK_MS)
                out[p["id"]] = {"trades_per_week": round(len(tl) / weeks, 3),
                                "trade_days_per_week": round(len({_day(t["exit_ts"]) for t in tl}) / weeks, 3),
                                "mean_r": _mean([t["r"] for t in tl]), "trades": len(tl), "days": days}
            except Exception as e:  # noqa: BLE001
                out[p["id"]] = {"error": str(e)[:160]}
    return out


def timing(plan: Dict, paces: Dict[str, Dict], weeks: Sequence[int] = (2, 4, 8)) -> Dict:
    """Expected trades per week of the whole group, and how many strategies reach the minimum
    number of trade days within each number of weeks at their recent pace."""
    need = int(plan["promotion"]["min_effective_trades"])
    per: Dict[str, Dict[str, float]] = {}
    for p in plan["pairs"]:
        x = paces.get(p["id"]) or {}
        if "error" in x:
            continue
        agg = per.setdefault(p["strategy"], {"tpw": 0.0, "dpw": 0.0, "tf": p["timeframe"]})
        agg["tpw"] += x.get("trades_per_week", 0.0)
        agg["dpw"] = min(7.0, agg["dpw"] + x.get("trade_days_per_week", 0.0))
    reach = {f"{w} weeks": sum(1 for a in per.values() if a["dpw"] * w >= need) for w in weeks}
    by_tf = {}
    for a in per.values():
        t = by_tf.setdefault(a["tf"], {"strategies": 0, "trades_per_week": 0.0, "median_weeks_to_min": []})
        t["strategies"] += 1
        t["trades_per_week"] = round(t["trades_per_week"] + a["tpw"], 2)
        t["median_weeks_to_min"].append(need / a["dpw"] if a["dpw"] > 0 else float("inf"))
    for t in by_tf.values():
        xs = sorted(t["median_weeks_to_min"])
        mid = xs[len(xs) // 2] if xs else None
        t["median_weeks_to_min"] = None if mid is None or mid == float("inf") else round(mid, 1)
    return {"trades_per_week": round(sum(a["tpw"] for a in per.values()), 1), "strategies": len(per),
            "reach_min_effective": reach, "min_effective_trades": need, "by_timeframe": by_tf,
            "zero_trades": sum(1 for a in per.values() if a["tpw"] == 0)}


# ---------------------------------------------------------------- the page, files only

_CACHE: Dict[str, Tuple[float, Any]] = {}


def _cached(path: Path) -> Any:
    try:
        mt = path.stat().st_mtime
    except OSError:
        return None
    hit = _CACHE.get(str(path))
    if hit and hit[0] == mt:
        return hit[1]
    doc = _read(path)
    _CACHE[str(path)] = (mt, doc)
    return doc


def summaries() -> List[Dict]:
    """One small summary per group with a status file, for the paper account page."""
    out = []
    if not _root().is_dir():
        return out
    for gid in list_groups():
        doc = _cached(_root() / f"{gid}.status.json")
        if doc:
            s = dict(doc["summary"])
            s.pop("promotion", None)
            out.append(s)
    return out


SORTS = ("strategy", "family", "trades", "effective_trades", "mean_r", "return_pct", "worst_drop_pct", "status",
         "label", "deflated_sharpe", "timeframe", "asset_class", "fees_usd")
FAMILY_SORTS = ("family", "members", "with_trades", "positive", "median_mean_r", "trades", "effective_trades",
                "label", "passed", "failed")
#: Sorted high first unless the page asks otherwise.
HIGH_FIRST = ("trades", "effective_trades", "mean_r", "return_pct", "deflated_sharpe", "members", "with_trades",
              "positive", "median_mean_r", "passed", "failed", "fees_usd", "worst_drop_pct")
PER_PAGE = 50


def _match(r: Dict, q: Dict) -> bool:
    text = (q.get("q") or "").strip().lower()
    if text and text not in " ".join(str(r.get(k) or "") for k in ("strategy", "family", "kind")).lower() \
            and not any(text in str(m).lower() for m in r.get("markets") or []):
        return False
    for k in ("family", "timeframe", "asset_class", "status", "label", "kind"):
        if q.get(k) and str(r.get(k)) != q[k]:
            return False
    if q.get("variation") in ("true", "false") and bool(r.get("variation")) != (q["variation"] == "true"):
        return False
    return True


def _paged(rows: List[Dict], q: Dict, sorts: Sequence[str], name_key: str) -> Dict:
    """One page of rows: sorted (rows without the value last), then cut."""
    sort = q.get("sort") if q.get("sort") in sorts else name_key
    desc = (q.get("order") or ("desc" if sort in HIGH_FIRST else "asc")) == "desc"
    have = sorted((r for r in rows if r.get(sort) is not None), key=lambda r: (r[sort], r[name_key]), reverse=desc)
    rows = have + sorted((r for r in rows if r.get(sort) is None), key=lambda r: r[name_key])
    try:
        per = max(1, min(200, int(q.get("per_page") or PER_PAGE)))
        page_n = max(1, int(q.get("page") or 1))
    except ValueError:
        per, page_n = PER_PAGE, 1
    return {"total": len(rows), "page": page_n, "per_page": per, "pages": max(1, -(-len(rows) // per)),
            "sort": sort, "order": "desc" if desc else "asc", "rows": rows[(page_n - 1) * per: page_n * per]}


def page(q: Dict) -> Dict:
    """What the page asks for one group, read from its saved files only.

    ``view``: ``strategies`` (default; filters q, family, timeframe, asset_class, status, label, kind,
    variation; sort, order, page, per_page), ``families`` (q, sort, order, paging), ``family``
    (one family's members, ``family=``), ``strategy`` (one strategy in full, ``strategy=``)."""
    gid = pa._safe(q.get("group") or "")  # noqa: SLF001
    doc = _cached(_root() / f"{gid}.status.json") if gid else None
    if doc is None:
        return {"paper_only": True, "error": f"no paper group {q.get('group')!r} with a status yet"}
    view = q.get("view") or "strategies"
    base = {"paper_only": True, "group": gid, "view": view}
    if view == "strategy":
        name = q.get("strategy") or ""
        row = next((r for r in doc["strategies"] if r["strategy"] == name), None)
        if row is None:
            return {**base, "error": f"no strategy {name!r} in this group"}
        d = _cached(_root() / f"{gid}.detail" / f"{pa._safe(name)}.json") or {}  # noqa: SLF001
        pairs = []
        for pr in [r for r in doc["pairs"] if r["strategy"] == name]:
            full = (d.get("pairs") or {}).get(pr["id"]) or pr
            pairs.append({**full, **{k: pr[k] for k in ("status", "reason", "trades") if k in pr},
                          "trade_list": (d.get("trades_of") or {}).get(pr["id"], [])})
        fam = next((f for f in doc["families"] if f["family"] == row["family"]), None)
        return {**base, "strategy": row, "idea": d.get("idea"), "family": fam, "pairs": pairs,
                "rules": doc["summary"]["rules"], "promotion": doc["summary"]["promotion"]}
    if view == "family":
        f = q.get("family") or ""
        fam = next((x for x in doc["families"] if x["family"] == f), None)
        if fam is None:
            return {**base, "error": f"no family {f!r} in this group"}
        members = [r for r in doc["strategies"] if r["family"] == f]
        return {**base, "family": fam, "members": _paged(members, q, SORTS, "strategy")}
    if view == "families":
        text = (q.get("q") or "").strip().lower()
        rows = [r for r in doc["families"] if not text or text in r["family"].lower()]
        if q.get("label"):
            rows = [r for r in rows if r["label"] == q["label"]]
        return {**base, **_paged(rows, q, FAMILY_SORTS, "family")}
    rows = [r for r in doc["strategies"] if _match(r, q)]
    s = dict(doc["summary"])
    s.pop("promotion", None)
    facets = {k: sorted({str(r.get(k)) for r in doc["strategies"]}) for k in
              ("timeframe", "asset_class", "status", "label", "kind")}
    return {**base, "summary": s, "facets": facets, **_paged(rows, q, SORTS, "strategy")}
