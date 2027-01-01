"""Funding a simulated perpetual position pays or earns, from the settled history of the venue
it trades on, charged at every settlement the position was held through.

Where the rates come from, the first that works wins (``plan`` then ``events_for``):

1. ``--funding-bps`` typed for this run: a flat rate in bps per 8 h, pro-rated by the time held,
   as before. 0 means no funding.
2. the execution venue's own settled history (``VENUES``): Phoenix, Binance USD-M,
   Hyperliquid and its HIP-3 dexes. A venue that trades another venue's markets reads that
   venue's history and says so (Fortell's markets are Phoenix perps).
3. a named stand-in: the Binance USD-M perpetual of the same coin, for a crypto market on a venue
   with no history here, or when the venue's own read fails.
4. a stated typical rate, marked assumed (``TYPICAL_BPS_8H``).

No venue picked and spot prices (Yahoo, a csv file): no funding, and the result says so. The same for
a market that is not a coin on a venue nothing is known about, such as a stock broker. With
no venue and perp prices (Binance, Hyperliquid, Phoenix candles) that perp's own history is
read, named as a stand-in because no venue was picked.

How one settlement is charged (``backtest.run`` and the other engines):

* a position pays the settlement at time ``s`` when it was open at ``s``: filled before ``s``
  and closed at or after it. A trade filled at a bar's open does not pay the settlement at that
  open; one closed at a bar's open does. A stop or target inside a bar is taken to fill half way
  through it, since the bar does not say when, so it pays the settlements of the first half.
* the amount is ``rate x position size x price``, the price being the candle's open or close
  nearest the settlement (venues use their mark or index price: see ``APPROXIMATIONS``). A
  positive rate is paid by longs and earned by shorts.
* only settlements that happened are charged: a rate is used at its own settlement, never
  before, and in a forward run never before ``now`` minus the venue's listing margin.
* holes: a missing settlement inside the history is charged at the last rate known before it
  and counted as ``filled``; settlements before the history starts are charged the typical rate
  and counted as ``assumed``. Both counts are in the result.

A failed read of a market is not tried again for ``RETRY_S``, so a page that asks for the same
market every minute does not wait on a venue that is down.

Every result says the source, the counts and the dollars paid, so a number is never silently
zero and never silently guessed.
"""
from __future__ import annotations

import functools
import json
import statistics
import threading
import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import markets, state
from .providers import binance_futures, hyperliquid, phoenix

HOUR_MS = 3_600_000
#: How long a failed read of one market is remembered before it is tried again.
RETRY_S = 600.0
_down: Dict[str, Tuple[float, str]] = {}   # cache file -> (when it failed, why)
#: A settled rate is listed this long after its settlement (the providers' own margin).
PUBLISH_MARGIN_MS = 60_000

#: The 8 h rate a perpetual pays when nothing better is known, in bps per 8 h (positive: longs
#: pay). 1.0 (0.01% per 8 h) is the interest-rate floor Binance, Hyperliquid and Phoenix all
#: charge when the perp trades at its index. Phoenix multiplies it by 0.5 for equities, ETFs and
#: commodities, and FX inside the band pays none (docs.phoenix.trade, "Funding").
TYPICAL_BPS_8H: Dict[str, float] = {"crypto": 1.0, "us_equity": 0.5, "etf": 0.5, "index": 0.5,
                                    "commodity": 0.5, "fx": 0.0, "unknown": 1.0}

#: Readers of settled history: ``fn(symbol, start_ms, end_ms) -> [(settled_ms, fraction)]`` and
#: the venue's usual settlement interval in hours (used only to find holes and to lay out a
#: typical rate; the real interval is read from the rows).
READERS: Dict[str, Tuple[Callable, int, str]] = {
    "phoenix": (phoenix.funding_settled, 1, "Phoenix perp"),
    "binance": (binance_futures.funding_settled, 8, "Binance USD-M perp"),
}
for _name, _dex in hyperliquid.DEXES.items():
    READERS[_name] = (functools.partial(hyperliquid.funding_settled, dex=_dex), 1,
                      "Hyperliquid perp" if not _dex else f"{_name} perp on Hyperliquid")

#: Execution venue -> where its funding comes from. ``history``: its own (or its markets') settled
#: history. ``note``: why. A venue without a history gets the Binance perp of the same coin.
VENUES: Dict[str, Dict[str, str]] = {
    "phoenix": {"history": "phoenix"},
    "fortell": {"history": "phoenix", "note": "its markets are Phoenix perps and its closed trades "
                                              "pay Phoenix's hourly funding"},
    "binance": {"history": "binance"},
    "hyperliquid": {"history": "hyperliquid"},
    "tradexyz": {"history": "tradexyz"},
    "jupiter-perps": {"note": "Jupiter Perps charges an hourly borrow fee to both sides, not "
                              "funding; that fee is not modelled here"},
}


def _key(name: Optional[str]) -> str:
    return str(name or "").split(":", 1)[0].strip().lower()


def typical_bps(symbol: str) -> float:
    return TYPICAL_BPS_8H.get(markets.asset_class(symbol or ""), TYPICAL_BPS_8H["unknown"])


def plan(venue: Optional[str], source: Optional[str] = None,
         typed_bps: Optional[float] = None, symbol: Optional[str] = None) -> Dict:
    """How funding will be charged, before anything is read. No network."""
    out: Dict = {"venue": venue, "source": source, "typed_bps": typed_bps, "history": None,
                 "proxy": None, "note": None, "typical_bps_8h": typical_bps(symbol or "")}
    if typed_bps is not None:
        out["model"] = "typed" if typed_bps else "none"
        return out
    v = _key(venue)
    src = _key(source)
    if v:
        row = VENUES.get(v, {})
        out["note"] = row.get("note")
        if row.get("history"):
            out.update(model="history", history=row["history"])
        elif v not in VENUES and markets.asset_class(symbol or "") in _NOT_COINS:
            out["model"] = "none"
        else:
            out.update(model="proxy", proxy="binance")
        return out
    if src in READERS:
        out.update(model="proxy", proxy=src, note="no venue is picked, so the perp the prices come "
                                                  "from stands in")
        return out
    out["model"] = "none"
    return out


#: Markets that are not coins. On a venue nothing is known about (a stock or futures broker) they are
#: more likely a share or a dated future than a perpetual, so no funding is guessed for them.
_NOT_COINS = ("us_equity", "etf", "index", "commodity", "fx")


def for_market(p: Dict, symbol: str) -> Dict:
    """The plan ``p`` for one market of a run over several: where its rates come from and its typical
    rate can differ by market."""
    return plan(p["venue"], p["source"], p["typed_bps"], symbol)


# ---------------------------------------------------------------- cached reads

def _cache_path(reader: str, symbol: str):
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in symbol.upper())
    return state.home() / "cache" / "funding" / f"{reader}-{safe}.json"


def _cached(path) -> Dict:
    """What is on disk for one market; an empty start when there is nothing, or nothing readable."""
    try:
        mem = json.loads(path.read_text())
        return {"from": int(mem["from"]), "to": int(mem["to"]),
                "rows": {int(t): float(v) for t, v in mem["rows"]}}
    except (OSError, ValueError, KeyError, TypeError):
        return {"from": None, "to": None, "rows": {}}


def _keep(path, mem: Dict) -> None:
    """Save the cache whole or not at all. A full disk costs a second read, never the run."""
    if state.READ_ONLY:
        return
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps({**mem, "rows": sorted(mem["rows"].items())}))
        tmp.replace(path)
    except OSError:
        pass


def read(reader: str, symbol: str, start_ms: int, end_ms: int,
         fetch: Optional[Callable] = None) -> List[Tuple[int, float]]:
    """Settled rates of one market from ``reader`` covering ``[start_ms, end_ms]``, from a cache on
    disk that each read extends. Only the missing ends are fetched, one request at a time
    through the provider's own pacing and rate-limit back-off. A refresh that fails (a rate limit, a
    timeout) keeps what is cached, so a run that read this market before keeps its source; the tail
    past the cache then takes the last rate and is counted (``schedule``). Raises ValueError when the
    source has nothing for this market and nothing is cached."""
    fn, every_h, _ = READERS[reader]
    fetch = fetch or fn
    path = _cache_path(reader, symbol)
    mem = _cached(path)
    jobs = []
    if mem["from"] is None:
        jobs.append((start_ms, end_ms))
    else:
        if start_ms < mem["from"]:
            jobs.append((start_ms, mem["from"]))
        if end_ms > mem["to"] + HOUR_MS:
            jobs.append((mem["to"] - every_h * HOUR_MS, end_ms))
    failed_at, why = _down.get(str(path), (0.0, ""))
    if jobs and time.time() - failed_at >= RETRY_S:
        try:
            for a, b in jobs:
                mem["rows"].update((int(t), float(v)) for t, v in fetch(symbol, a, b))
                mem["from"] = a if mem["from"] is None else min(mem["from"], a)
                mem["to"] = b if mem["to"] is None else max(mem["to"], b)
            _down.pop(str(path), None)
        except (ValueError, KeyError, TypeError, OSError) as e:
            why = str(e)[:200]
            _down[str(path)] = (time.time(), why)
        if mem["from"] is not None:
            _keep(path, mem)
    if not mem["rows"] and why:
        raise ValueError(why)
    return sorted((t, v) for t, v in mem["rows"].items() if start_ms - every_h * HOUR_MS <= t <= end_ms)


# ---------------------------------------------------------------- the schedule

def interval_ms(rows: Sequence[Tuple[int, float]], default_h: int) -> int:
    """The settlement interval of a history: the median gap, snapped to 1, 2, 4 or 8 hours."""
    gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:]) if b[0] > a[0]]
    if not gaps:
        return default_h * HOUR_MS
    h = statistics.median(gaps) / HOUR_MS
    return min((1, 2, 4, 8), key=lambda p: abs(p - h)) * HOUR_MS


def _grid(a_ms: int, b_ms: int, every: int) -> List[int]:
    """Settlement times on the venue's clock (multiples of ``every`` since the epoch) in (a, b]."""
    t = (a_ms // every + 1) * every
    out = []
    while t <= b_ms:
        out.append(t)
        t += every
    return out


def schedule(rows: Sequence[Tuple[int, float]], start_ms: int, end_ms: int, default_h: int,
             typical_frac: float) -> Tuple[List[Tuple[int, float]], Dict[str, int]]:
    """Every settlement in ``(start_ms, end_ms]`` with its rate, holes filled.

    ``rows`` are the settled rates read. Inside the history a missing settlement takes the last
    rate known before it (``filled``); before the history starts, the typical rate
    (``assumed``); after it ends, the last rate (``filled``). Returns the events and the counts."""
    rows = sorted((int(t), float(v)) for t, v in rows)
    counts = {"from_history": 0, "filled": 0, "assumed": 0}
    if not rows:
        every = default_h * HOUR_MS
        ev = [(t, typical_frac * every / (8 * HOUR_MS)) for t in _grid(start_ms, end_ms, every)]
        counts["assumed"] = len(ev)
        return ev, counts
    every = interval_ms(rows, default_h)
    per = typical_frac * every / (8 * HOUR_MS)
    ev: List[Tuple[int, float]] = []
    first = rows[0][0]
    for t in _grid(start_ms, min(end_ms, first - every // 2), every):
        ev.append((t, per))
        counts["assumed"] += 1
    prev = None
    for t, v in rows:
        if prev is not None and t - prev[0] > every * 3 // 2:
            for g in _grid(prev[0], t - every // 2, every):
                if start_ms < g <= end_ms:
                    ev.append((g, prev[1]))
                    counts["filled"] += 1
        if start_ms < t <= end_ms:
            ev.append((t, v))
            counts["from_history"] += 1
        prev = (t, v)
    for g in _grid(prev[0] + every // 2, end_ms, every):
        if g > start_ms:
            ev.append((g, prev[1]))
            counts["filled"] += 1
    ev.sort()
    return ev, counts


def events_for(p: Dict, symbol: str, start_ms: int, end_ms: int,
               now_ms: Optional[int] = None, fetch: Optional[Dict[str, Callable]] = None) -> Dict:
    """The settlements a run over ``(start_ms, end_ms]`` pays, from the plan ``p``.

    Returns ``{"events": [(ms, fraction)] or None, "model", "rate_source", "counts", "says",
    "errors"}``. ``events`` is None when funding is typed (the flat model) or off. A forward run
    passes ``now_ms`` so no settlement later than what is listed by now is charged."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    end_ms = min(end_ms, now_ms - PUBLISH_MARGIN_MS)
    typical = p["typical_bps_8h"] / 10_000
    info: Dict = {"model": p["model"], "venue": p.get("venue"), "note": p.get("note"),
                  "typical_bps_8h": p["typical_bps_8h"], "errors": [], "rate_source": None,
                  "counts": {"from_history": 0, "filled": 0, "assumed": 0}, "events": None}
    if p["model"] in ("typed", "none"):
        info["says"] = _says(info, p, symbol)
        return info
    tries = [(p["history"], "history")] if p.get("history") else []
    if p.get("proxy"):
        tries.append((p["proxy"], "proxy"))
    crypto = markets.asset_class(symbol) == "crypto"
    if crypto and not any(r == "binance" for r, _ in tries):
        tries.append(("binance", "proxy"))
    for reader, model in tries:
        sym = symbol if reader != "binance" else _binance_symbol(symbol)
        try:
            rows = read(reader, sym, start_ms, end_ms, fetch=(fetch or {}).get(reader))
        except ValueError as e:
            info["errors"].append(f"{READERS[reader][2]} {sym}: {str(e)[:160]}")
            continue
        if not rows:
            info["errors"].append(f"{READERS[reader][2]} {sym}: no settlements in the window")
            continue
        ev, counts = schedule(rows, start_ms, end_ms, READERS[reader][1], typical)
        info.update(events=ev, model=model, counts=counts,
                    rate_source=f"{READERS[reader][2]} {phoenix.market(sym) if reader == 'phoenix' else sym}")
        info["says"] = _says(info, p, symbol)
        return info
    ev, counts = schedule([], start_ms, end_ms, 1, typical)
    info.update(events=ev, model="assumed", counts=counts,
                rate_source=f"typical {p['typical_bps_8h']:g} bps per 8 h")
    info["says"] = _says(info, p, symbol)
    return info


def _binance_symbol(symbol: str) -> str:
    s = symbol.upper()
    if s.endswith(("USDT", "USDC")):
        return s
    return (s[:-3] if s.endswith("USD") and len(s) > 3 else s) + "USDT"


def _says(info: Dict, p: Dict, symbol: str) -> str:
    """One or two plain sentences: what funding was charged, from where, and what is a guess."""
    m = info["model"]
    if m == "typed":
        return (f"Funding: a flat {p['typed_bps']:g} bps per 8 h you typed (--funding-bps), "
                f"pro-rated by the time held.")
    if m == "none":
        if p.get("typed_bps") == 0:
            return "Funding: none, because --funding-bps 0 was typed."
        if p.get("venue"):
            return (f"Funding: none charged, because it is not known whether {symbol} is a perpetual on "
                    f"{p['venue']}. If it is, give its rate with --funding-bps.")
        return ("Funding: none charged, because no venue is picked and the prices are spot. "
                "Pick the venue you will trade on (--venue) to charge its funding.")
    c = info["counts"]
    n = c["from_history"] + c["filled"] + c["assumed"]
    where = {"history": f"the settled history of the {info['rate_source']}",
             "proxy": f"the {info['rate_source']} as a stand-in",
             "assumed": f"an assumed {p['typical_bps_8h']:g} bps per 8 h"}[m]
    head = f"Funding: {where}"
    if p.get("venue") and m != "assumed":
        head += f", for {p['venue']}" + (f" ({info['note']})" if info.get("note") else "")
    elif info.get("note") and m != "assumed":
        head += f" ({info['note']})"
    head += f", {n} settlements in the window."
    extra = []
    if m == "assumed":
        extra.append("No history could be read" + (f" ({info['errors'][0]})" if info["errors"] else "")
                     + ", so every settlement is a guess.")
    else:
        if c["filled"]:
            extra.append(f"{c['filled']} missing settlements took the last rate known before them.")
        if c["assumed"]:
            extra.append(f"{c['assumed']} settlements before the history starts were charged the "
                         f"assumed {p['typical_bps_8h']:g} bps per 8 h.")
        if m == "proxy" and info["errors"]:
            extra.append(f"The venue's own history was not available ({info['errors'][0]}).")
    return " ".join([head] + extra)


#: What the funding model leaves out, carried in the result and printed by the CLI.
APPROXIMATIONS = [
    "Notional at each settlement is size times the candle's open or close, not the venue's own "
    "mark or index price at that second.",
    "A stop or target hit inside a bar is taken to fill half way through it, so it pays the "
    "settlements of the first half of that bar.",
]


def together(infos: List[Dict]) -> Dict:
    """One block for a run over several markets: the counts added up, every source named."""
    if len(infos) == 1:
        return infos[0]
    models = {i["model"] for i in infos}
    return {**infos[0], "model": models.pop() if len(models) == 1 else "mixed",
            "counts": {k: sum(i["counts"][k] for i in infos) for k in infos[0]["counts"]},
            "rate_source": ", ".join(sorted({i["rate_source"] for i in infos if i["rate_source"]})) or None,
            "errors": [e for i in infos for e in i["errors"]],
            "says": " ".join(dict.fromkeys(i["says"] for i in infos))}


def summary(info: Dict, took: Dict) -> Dict:
    """The block a result carries under ``costs.funding``: no events, only what a reader needs.
    ``took`` is the run's ``cost_usd``."""
    out = {k: info[k] for k in ("model", "venue", "rate_source", "note", "typical_bps_8h",
                                "counts", "errors", "says")}
    out.update(paid_usd=took["funding"], paid_pct=took["pct"]["funding"],
               settlements_held=took["funding_settlements"], assumed=bool(info["counts"]["assumed"]),
               approximations=[] if info["model"] in ("none", "typed") else APPROXIMATIONS)
    return out
