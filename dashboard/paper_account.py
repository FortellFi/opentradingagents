"""Paper account: several strategies on one paper account that follows a set of account rules.

It answers "what if I ran these strategies together on an account with these rules", without
paying for anything or connecting anything. It never sends an order: this module imports no
adapter and no trader, and a test checks that.

A rule set is plain data (see ``RULES`` and ``validate_rules``): start balance, profit target,
max loss (static, or trailing a high-water mark), daily loss (its base and reset time), a
leverage cap per market class with per-market overrides, fee, slippage, price source, and
whether losses count open trades. Rule sets live in YAML files, one per file (``RULE_DIRS``).

How one account is played, bar by bar (the same engine for FORWARD and REPLAY):

* Each strategy runs as in the backtest (``backtest.py``): it decides at a bar's close and acts at
  the next open, with the same fills, stops, targets, time limits, trailing stops and costs. A
  test compares the two trade by trade. One difference, on purpose: a signal for the side already
  held changes nothing here, as in the live engine, while the backtest moves the stop and target.
* Entries of all strategies share the account, in time order. Entries at the same bar open go in
  the order the strategies were given, after that bar's signal exits. Each is sized from the risk
  per trade, then checked against the max open positions and the shared margin: the sum of
  notional / leverage cap may not exceed equity. An entry that does not fit is made smaller or
  skipped, and the event is recorded.
* Equity is marked with the worst price inside each bar for every open trade, because one touch
  of a limit ends the account. When one bar could hit both a stop and a target, the stop is
  taken. When one bar could touch a limit and a target, the limit is taken.
* The profit target counts at bar closes, on equity (the same measure as the losses), not at a bar's best
  price, because the best prices of several trades in one bar need not come at the same time.
* Daily loss: a share of the start-of-day balance (or equity), reset at a fixed UTC time,
  checked on equity.
* Funding is charged at each settlement when the price source has a funding history (``inputs.py``
  sources). Without one it is left out, and the notes of the account say so.

Resolution: bars, not ticks. Inside a bar the order of prices is unknown, so every choice above
is the worse one for the account. A real account can pass a bar that this one fails.

Before the start each strategy is warmed up on the bars before it: a trade it is already in at the
start is carried but never booked (it is not on the account), and the strategy takes no new entry
until it ends.
"""
from __future__ import annotations

import bisect
import json
import math
import os
import re
import statistics
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    from . import miniyaml as yaml  # type: ignore

from . import (backtest, data, exits as exits_mod, fingerprint, inputs as inputs_mod, markets, odds, ratelimit,
               spec, state, versions)
from .providers import hyperliquid

DAY_MS = 86_400_000
HOUR_MS = 3_600_000
DIR = "paper-account"
#: Where rule sets are looked for, in this order: the user's own folder, then the example shipped here.
RULE_DIRS = (lambda: state.home() / DIR / "rules",
             lambda: Path(__file__).resolve().parent / "paper_rules")
#: Bars of history each strategy is warmed up on before a start (and before every replay start).
WARMUP_BARS = 600
#: Pause between two price requests, in seconds: one request after another.
REQUEST_GAP_S = 1.0
#: Pause between two funding pages, in seconds (each page is a heavy request).
FUNDING_GAP_S = 3.0
FUNDING_PAGE_HOURS = 480
CANDLES_KEPT = 5000

#: The market classes a leverage cap can be set for, and how ``markets.asset_class`` maps to them.
CLASSES = ("crypto", "equity", "index", "commodity", "fx")
_CLASS_OF = {"crypto": "crypto", "us_equity": "equity", "etf": "equity", "index": "index",
             "commodity": "commodity", "fx": "fx"}
DAILY_BASES = ("day_start_balance", "day_start_equity")
LOSS_KINDS = ("static", "trailing")
#: Price sources where a market named without a prefix is a crypto market.
CRYPTO_SOURCES = ("hyperliquid", "binance")

#: Every key a rule set may have, with its default. None means "must be given".
RULES: Dict[str, Any] = {
    "name": None,
    "start_balance": None,
    "profit_target_pct": None,
    "max_loss": None,          # {pct, kind: static|trailing, trail_stops_at_start: true}
    "daily_loss": None,        # {pct, base: day_start_balance|day_start_equity, reset_utc: "00:00"} or null
    "leverage": None,          # {classes: {crypto: 3, ...}, markets: {BTC: 10, ...}}
    "fee_bps": None,
    "slippage_bps": "venue",   # a number, or "venue": the usual figure of the price source (data.py)
    "price_source": "hyperliquid",
    "on_equity": True,         # losses measured on equity with open trades (True) or on closed balance
    "funding": True,           # charge funding when the price source has a history of it
    "min_order_usd": 0.0,
    "unprefixed_class": None,  # the class of a market named without a prefix (BTC, not xyz:GOLD); null:
                               # crypto on CRYPTO_SOURCES, else guessed from the name
    "sources": {},             # where each number comes from: data, shown, never used
    "notes": [],
}
#: Keys a rule set may also have. They are left out when not set.
OPTIONAL = {
    "fees": None,              # {classes: {index: 2}, markets: {GOLD: 2}}: a fee per fill in bps in
                               # place of fee_bps for those markets
    "target_on": "equity",     # "balance": the target counts closed trades only, so it is met when
                               # closing everything now would leave the balance there
    "best_day_pct": None,      # no pass while the best day is more than this share of all profitable
                               # days together (closed trades, by the day's reset time)
}
TARGET_ON = ("equity", "balance")


class RulesError(ValueError):
    pass


# ---------------------------------------------------------------- rule sets

def validate_rules(raw: Dict) -> Dict:
    """A complete, checked rule set, or RulesError naming what is wrong."""
    if not isinstance(raw, dict):
        raise RulesError("a rule set must be a mapping")
    unknown = set(raw) - set(RULES) - set(OPTIONAL)
    if unknown:
        raise RulesError(f"unknown rule keys: {sorted(unknown)}")
    r = {**RULES, **raw}
    errs = []

    def pos(v, what, zero=False):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and (v >= 0 if zero else v > 0)
        if not ok:
            errs.append(f"{what} must be a number {'of 0 or more' if zero else 'above 0'}, got {v!r}")
        return ok

    pos(r["start_balance"], "start_balance")
    pos(r["profit_target_pct"], "profit_target_pct")
    ml = r["max_loss"]
    if not isinstance(ml, dict):
        errs.append("max_loss must be a mapping, e.g. {pct: 10, kind: static}")
    else:
        ml = {"kind": "static", "trail_stops_at_start": True, **ml}
        pos(ml.get("pct"), "max_loss.pct")
        if ml["kind"] not in LOSS_KINDS:
            errs.append(f"max_loss.kind must be one of {LOSS_KINDS}, got {ml['kind']!r}")
        r["max_loss"] = ml
    dl = r["daily_loss"]
    if dl is not None:
        if not isinstance(dl, dict):
            errs.append("daily_loss must be a mapping or null")
        else:
            dl = {"base": "day_start_balance", "reset_utc": "00:00", **dl}
            pos(dl.get("pct"), "daily_loss.pct")
            if dl["base"] not in DAILY_BASES:
                errs.append(f"daily_loss.base must be one of {DAILY_BASES}, got {dl['base']!r}")
            try:
                _reset_ms(dl["reset_utc"])
            except (TypeError, ValueError):
                errs.append(f"daily_loss.reset_utc must be HH:MM, got {dl['reset_utc']!r}")
            r["daily_loss"] = dl
    lev = r["leverage"]
    if not isinstance(lev, dict) or not isinstance(lev.get("classes"), dict):
        errs.append("leverage must be a mapping with classes: {crypto: 3, ...}")
    else:
        lev = {**lev, "markets": lev.get("markets") or {}}
        if not lev["classes"]:
            errs.append("leverage.classes needs at least one class, e.g. {crypto: 3}")
        if not isinstance(lev["markets"], dict):
            errs.append("leverage.markets must be a mapping, e.g. {BTC: 10}")
            lev["markets"] = {}
        for k, v in lev["classes"].items():
            if k not in CLASSES:
                errs.append(f"leverage.classes.{k}: unknown class (known: {', '.join(CLASSES)})")
            pos(v, f"leverage.classes.{k}")
        for k, v in lev["markets"].items():
            pos(v, f"leverage.markets.{k}")
        r["leverage"] = lev
    pos(r["fee_bps"], "fee_bps", zero=True)
    if r["slippage_bps"] == "venue":
        r["slippage_bps"] = data.venue_costs(r["price_source"])["slippage_bps"]
        r.setdefault("sources", {})
        r["sources"] = {**(r["sources"] or {}), "slippage_bps": f"usual {r['price_source']} slippage in data.py"}
    for k, default in OPTIONAL.items():
        if r.get(k) == default:
            r.pop(k, None)
    if "fees" in r:
        f = r["fees"]
        if not isinstance(f, dict) or set(f) - {"classes", "markets"} \
                or not all(isinstance(v or {}, dict) for v in f.values()):
            errs.append("fees must be a mapping with classes and/or markets, e.g. {classes: {index: 2}}")
        else:
            r["fees"] = {"classes": dict(f.get("classes") or {}), "markets": dict(f.get("markets") or {})}
            for k, v in r["fees"]["classes"].items():
                if k not in CLASSES:
                    errs.append(f"fees.classes.{k}: unknown class (known: {', '.join(CLASSES)})")
                pos(v, f"fees.classes.{k}", zero=True)
            for k, v in r["fees"]["markets"].items():
                pos(v, f"fees.markets.{k}", zero=True)
    if "target_on" in r and r["target_on"] not in TARGET_ON:
        errs.append(f"target_on must be one of {TARGET_ON}, got {r['target_on']!r}")
    if "best_day_pct" in r and pos(r["best_day_pct"], "best_day_pct") and r["best_day_pct"] > 100:
        errs.append(f"best_day_pct must be 100 or less, got {r['best_day_pct']!r}")
    pos(r["slippage_bps"], "slippage_bps", zero=True)
    pos(r["min_order_usd"], "min_order_usd", zero=True)
    if r["unprefixed_class"] is not None and r["unprefixed_class"] not in CLASSES:
        errs.append(f"unprefixed_class must be one of {CLASSES} or null, got {r['unprefixed_class']!r}")
    if not isinstance(r["price_source"], str) or not r["price_source"]:
        errs.append("price_source must be a source name, e.g. hyperliquid")
    elif r["unprefixed_class"] is None and r["price_source"] in CRYPTO_SOURCES:
        r["unprefixed_class"] = "crypto"
    for k in ("on_equity", "funding"):
        if not isinstance(r[k], bool):
            errs.append(f"{k} must be true or false")
    if errs:
        raise RulesError("; ".join(errs))
    return r


def _reset_ms(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError(hhmm)
    return (h * 60 + m) * 60_000


def rule_files() -> List[Path]:
    out = []
    for d in RULE_DIRS:
        folder = d()
        if folder.is_dir():
            out.extend(sorted(p for p in folder.iterdir() if p.suffix in (".yaml", ".yml")))
    return out


def _read_rules(p: Path) -> Dict:
    """One rule set file as written, named after the file unless it says a name. Unchecked."""
    try:
        body = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as e:
        raise RulesError(f"{p} cannot be read: {str(e)[:200]}") from None
    if not isinstance(body, dict):
        raise RulesError(f"{p} does not hold a rule set (a mapping with start_balance, max_loss, ...)")
    return {**body, "name": str(body.get("name") or p.stem)}


def rule_sets() -> List[Dict]:
    """Every rule set found, checked: ``{"name", "file", "rules"}``, or ``error`` in place of
    ``rules`` for a file that is not right, so one bad file never hides the others. The first file
    that uses a name wins, and the user's own folder comes first."""
    out, seen = [], set()
    for p in rule_files():
        try:
            r = validate_rules(_read_rules(p))
            row = {"name": r["name"], "file": str(p), "rules": r}
        except RulesError as e:
            row = {"name": p.stem, "file": str(p), "error": str(e)}
        if row["name"] not in seen:
            seen.add(row["name"])
            out.append(row)
    return out


def load_rules(name_or_path: str) -> Dict:
    """A checked rule set from its name, or from a YAML file."""
    p = Path(name_or_path).expanduser()
    if p.suffix in (".yaml", ".yml"):
        if not p.is_file():
            raise RulesError(f"no file {p}")
        return validate_rules(_read_rules(p))
    found = {x["name"]: x for x in rule_sets()}
    if name_or_path not in found:
        raise RulesError(f"no rule set {name_or_path!r}. Known: {', '.join(sorted(found)) or 'none'}. Give one of "
                         f"these, or a YAML file. Your own files go in {RULE_DIRS[0]()}.")
    if "error" in found[name_or_path]:
        raise RulesError(f"{found[name_or_path]['file']}: {found[name_or_path]['error']}")
    return found[name_or_path]["rules"]


def with_costs(rules: Dict, fee_bps: Optional[float] = None, slippage_bps: Optional[float] = None) -> Dict:
    """The same rule set with another fee or slippage, for a comparison run. A fee given here is
    charged on every market, in place of the rule set's fees per class."""
    out = dict(rules)
    if fee_bps is not None:
        out.pop("fees", None)
        out["fee_bps"] = float(fee_bps)
    if slippage_bps is not None:
        out["slippage_bps"] = float(slippage_bps)
    return validate_rules({k: v for k, v in out.items() if k in RULES or k in OPTIONAL})


# ---------------------------------------------------------------- markets

def market_key(symbol: str) -> str:
    """The market as the price source names it: JTOUSDT -> JTO, xyz:INTC stays."""
    s = symbol.strip()
    if ":" in s:
        dex, name = s.split(":", 1)
        return f"{dex.lower()}:{name.upper()}"
    s = s.upper()
    for quote in ("USDT", "USDC"):
        if s.endswith(quote) and len(s) > len(quote):
            return s[: -len(quote)]
    return s


def price_symbol(source: str, symbol: str) -> str:
    """The name to ask the price source for: Hyperliquid's own market names there, elsewhere the
    symbol as it was given (Binance needs JTOUSDT, not JTO)."""
    return market_key(symbol) if source in hyperliquid.DEXES else symbol.strip()


def market_class(symbol: str, unprefixed: Optional[str] = None) -> Optional[str]:
    """The class a leverage cap is set for, or None when the repo's tables cannot place it.
    ``unprefixed`` is the class the rule set gives every market named without a prefix."""
    key = market_key(symbol)
    if unprefixed and ":" not in key:
        return unprefixed
    bare = key.split(":", 1)[1] if ":" in key else key
    c = markets.asset_class(bare)
    if c == "unknown" and ":" not in key:
        c = markets.asset_class(bare + "USDT")   # a plain perp name: JTO -> JTOUSDT -> crypto
    return _CLASS_OF.get(c)


def leverage_cap(symbol: str, rules: Dict) -> Tuple[float, str]:
    """``(cap, why)``: a per-market override, else the class cap, else the lowest cap (unknown)."""
    lev = rules["leverage"]
    key = market_key(symbol)
    by_market = {market_key(k): float(v) for k, v in (lev.get("markets") or {}).items()}
    if key in by_market:
        return by_market[key], f"market {key}"
    c = market_class(symbol, rules.get("unprefixed_class"))
    classes = {k: float(v) for k, v in lev["classes"].items()}
    if c in classes:
        return classes[c], f"class {c}"
    low = min(classes.values())
    return low, f"class unknown, so the lowest cap ({low:g}x)"


def fee_for(symbol: str, rules: Dict) -> float:
    """The fee per fill in bps: the market's own, else its class's, else ``fee_bps``."""
    f = rules.get("fees")
    if not f:
        return float(rules["fee_bps"])
    key = market_key(symbol)
    by_market = {market_key(k): v for k, v in f["markets"].items()}
    if key in by_market:
        return float(by_market[key])
    return float(f["classes"].get(market_class(symbol, rules.get("unprefixed_class")), rules["fee_bps"]))


def best_day_share(days: Dict[int, float]) -> Optional[float]:
    """The best day as a percent of all profitable days together. None without a profitable day."""
    good = [v for v in days.values() if v > 0]
    return 100 * max(good) / sum(good) if good else None


# ---------------------------------------------------------------- prices, cached

def _cache_dir() -> Path:
    d = state.home() / "cache" / DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)


def candle_path(source: str, name: str, timeframe: str) -> Path:
    return _cache_dir() / f"{_safe(source)}-{_safe(name)}-{timeframe}.csv"


def write_candles(path: Path, bars: List[dict]) -> None:
    """Replaced in one step: the dashboard and a command may read the same cache at the same time."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    data.write_csv(tmp, bars)
    tmp.replace(path)


def candles(source: str, symbol: str, timeframe: str, refresh: bool = True,
            now_ms: Optional[int] = None, fetch: Optional[Callable] = None) -> List[dict]:
    """Closed candles of one market, from a cache on disk that each fetch extends, so the history
    held can grow past what the source keeps. ``refresh`` False never calls the source."""
    name = price_symbol(source, symbol)
    path = candle_path(source, name, timeframe)
    have = data.read_csv(path) if path.exists() else []
    tf = data.timeframe_ms(timeframe)
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    due = not have or have[-1]["ts"] + 2 * tf <= now_ms
    if refresh and due:
        until = ratelimit.blocked_until(source)
        if until:
            raise ValueError(f"{source} has rate-limited us until {ratelimit.until_text(until)}; stopped")
        got = (fetch or data.load)(source, name, timeframe, CANDLES_KEPT)
        merged = sorted({**{c["ts"]: c for c in have}, **{c["ts"]: c for c in got}}.values(), key=lambda c: c["ts"])
        write_candles(path, merged)
        have = merged
        time.sleep(REQUEST_GAP_S)
    return [c for c in have if c["ts"] + tf <= now_ms]


def funding(source: str, symbol: str, start_ms: int, end_ms: int, refresh: bool = True,
            fetch: Optional[Callable] = None) -> Optional[List[Tuple[int, float]]]:
    """Hourly funding ``[(known_at_ms, bps per 8 h)]`` from ``start_ms``, cached on disk and read
    one page at a time. None when the source has no funding history."""
    if fetch is None:
        entry = data.input_source(source) or {}
        fetch = entry.get("funding")
        if fetch is None:
            return None
    name = price_symbol(source, symbol)
    path = _cache_dir() / f"funding-{_safe(source)}-{_safe(name)}.json"
    try:
        mem = json.loads(path.read_text())
        rows = {int(t): float(v) for t, v in mem["rows"]}
        mem = {"from": mem["from"], "to": mem["to"]}
    except (OSError, ValueError, KeyError, TypeError):
        mem, rows = {"from": None, "to": None}, {}
    if refresh:
        jobs = []                                    # (from, to, is it older than what is held)
        if mem["from"] is None:
            jobs.append((start_ms, end_ms, False))
        else:
            if start_ms < mem["from"]:
                jobs.append((start_ms, mem["from"], True))
            if mem["to"] < end_ms - HOUR_MS:
                jobs.append((mem["to"] - HOUR_MS, end_ms, False))
        try:
            for a, b, older in jobs:
                cur = a
                while cur < b:
                    upto = min(b, cur + FUNDING_PAGE_HOURS * HOUR_MS)
                    for t, v in fetch(name, cur, upto, 20.0):
                        rows.setdefault(int(t), float(v))
                    cur = upto
                    if not older:     # older pages count only once they reach what is held: no hole stays
                        mem["from"] = a if mem["from"] is None else mem["from"]
                        mem["to"] = cur if mem["to"] is None else max(mem["to"], cur)
                    time.sleep(FUNDING_GAP_S)
                if older:
                    mem["from"] = a
        finally:
            _write(path, {**mem, "rows": sorted(rows.items())})
    return sorted(rows.items())


def settled_shares(rows: Sequence[Tuple[int, float]]) -> List[float]:
    """What each settlement of ``[(known_at_ms, bps per 8 h)]`` charged, as a fraction of notional.

    An hourly history (median gap one hour: Hyperliquid and its dexes) pays an eighth of the 8 h
    rate at every row, holes included. Any other history (Binance settles every 8 h, some markets
    every 4 h) pays each row's own period, read from the gap to the row before it and snapped to
    1, 2, 4 or 8 hours as the provider does; the first row takes the usual gap."""
    rows = sorted(rows)
    gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:]) if b[0] > a[0]]
    usual = statistics.median(gaps) if gaps else HOUR_MS
    snap = lambda ms: min((1, 2, 4, 8), key=lambda p: abs(p - min(ms / HOUR_MS, 8.0)))   # noqa: E731
    if snap(usual) == 1:
        return [v / 8 / 10_000 for _, v in rows]
    out, prev = [], None
    for t, v in rows:
        hours = snap(t - prev if prev is not None else usual)
        out.append(v / 10_000 * hours / 8)
        prev = t
    return out


# ---------------------------------------------------------------- fills, the same as in backtest.run

def entry_fill(side: str, price: float, slip: float) -> float:
    """The price an entry fills at: ``slip`` (a fraction) against the trade."""
    return price * (1 + _d(side) * slip)


def exit_fill(side: str, price: float, slip: float) -> float:
    """The price an exit fills at: ``slip`` (a fraction) against the trade."""
    return price * (1 - _d(side) * slip)


def bar_exit(side: str, stop: float, target: Optional[float], bar: dict,
             trailed: bool = False) -> Optional[Tuple[float, str, bool]]:
    """Does the stop or the target end a trade inside ``bar``, and at what price?

    ``(price, reason, inside_bar)`` or None. A gap through the stop, and a gap past the target,
    fill at the open (``inside_bar`` False). When both are touched the stop is taken first."""
    d = _d(side)
    if (bar["open"] - stop) * d <= 0:
        return bar["open"], ("trailing_stop" if trailed else "stop_gap"), False
    if target is not None and (bar["open"] - target) * d >= 0:
        return bar["open"], "target", False   # gapped past it: fills at the open, like a stop gap
    if (bar["low"] if d == 1 else bar["high"]) * d <= stop * d:
        return stop, ("trailing_stop" if trailed else "stop"), True
    if target is not None and (bar["high"] if d == 1 else bar["low"]) * d >= target * d:
        return target, "target", True
    return None


def resolve_target(side: str, entry: float, stop: float, target: Optional[float],
                   default_r: Optional[float]) -> Optional[float]:
    """The signal's own target, else ``default_r`` stop distances from the entry, else none."""
    if target is not None or not default_r or default_r <= 0:
        return target
    return entry + _d(side) * float(default_r) * abs(entry - stop)


def with_funding(strategy: spec.Strategy, bars: List[dict], rows: Optional[List[Tuple[int, float]]]) -> List[dict]:
    """``bars`` with the settled funding the account is charged, for a strategy that reads it, by the
    timing rule of ``inputs.py``. Without rows the value is None, so the strategy opens nothing."""
    if "funding" not in (strategy.inputs or []):
        return bars
    tf, rows = data.timeframe_ms(strategy.timeframe), sorted(rows or [])
    age = inputs_mod.MAX_AGE_MS["funding"]
    return [{**c, "funding": inputs_mod.value_at(rows, c["ts"] + tf, age)} for c in bars]


# ---------------------------------------------------------------- one strategy on one market

class Leg:
    """One strategy on one market, with its candles, funding and a cache of its decisions.

    A strategy's ``generate`` is a pure function of the bars it sees and the side it holds, so
    its answer at bar ``i`` for a side is kept and reused by every run over the same candles."""

    def __init__(self, strategy: spec.Strategy, symbol: str, bars: List[dict], rules_exits: Dict,
                 cap: float, cap_why: str, funding_rows: Optional[List[Tuple[int, float]]] = None,
                 label: Optional[str] = None):
        self.s, self.symbol = strategy, market_key(symbol)
        self.c = bars = with_funding(strategy, bars, funding_rows)
        self.label = label or f"{strategy.name}:{self.symbol}"
        self.tf = data.timeframe_ms(strategy.timeframe)
        self.at = {c["ts"]: i for i, c in enumerate(bars)}
        self.exits = exits_mod.merge(None, rules_exits)
        self.limit_bars = exits_mod.time_limit_bars(self.exits, strategy.timeframe)
        self.trail = exits_mod.trailing(self.exits)
        self.cap, self.cap_why = cap, cap_why
        self.allow_short = bool(strategy.risk.get("allow_short", True))
        self.max_leverage = strategy.risk.get("max_leverage")
        self.memo: Dict[Tuple[int, str], Optional[dict]] = {}
        self.calls = 0
        self.funding_known = funding_rows is not None
        rows = sorted(funding_rows or [])
        # settlement time (known_at minus the venue's listing margin) and the running sum of what
        # each settlement charged, in fractions. Rows are in bps per 8 h; a settlement pays its own
        # period's share of that (``settled_shares``): an eighth on an hourly source, all of it on
        # an 8-hourly one.
        self._f_ts = [t - 60_000 for t, _ in rows]
        acc, self._f_sum = 0.0, []
        for share in settled_shares(rows):
            acc += share
            self._f_sum.append(acc)

    def signal(self, i: int, position: str) -> Optional[dict]:
        key = (i, position)
        if key not in self.memo:
            if i + 1 < min(self.s.lookback, 50):
                self.memo[key] = None
            else:
                self.calls += 1
                sig = self.s.generate(self.c[max(0, i + 1 - self.s.lookback): i + 1], position)
                self.memo[key] = sig if sig["action"] != "hold" else None
        return self.memo[key]

    def funding_rate(self, a_ms: int, b_ms: int) -> float:
        """The funding rate settled in ``(a_ms, b_ms]``, as a fraction of notional (longs pay)."""
        if not self._f_ts:
            return 0.0
        lo = bisect.bisect_right(self._f_ts, a_ms)
        hi = bisect.bisect_right(self._f_ts, b_ms)
        if hi <= lo:
            return 0.0
        return self._f_sum[hi - 1] - (self._f_sum[lo - 1] if lo else 0.0)


# ---------------------------------------------------------------- the account

def _d(side: str) -> int:
    return 1 if side == "long" else -1


def _day_key(ts: int, reset_ms: int) -> int:
    return (ts - reset_ms) // DAY_MS


def simulate(legs: Sequence[Leg], rules: Dict, settings: Dict, start_ts: int,
             end_ts: Optional[int] = None, keep_curve: bool = False) -> Dict:
    """Play one account from ``start_ts`` (a bar open) until it passes, fails, or the bars end.

    ``settings``: ``risk_pct`` (of the start balance, or of the balance with ``risk_of:
    balance``), ``max_positions``, ``default_target_r`` (a take-profit for signals that give none),
    ``warmup_bars``. Only bars that have closed by ``end_ts`` are used. Pure: no files, no network,
    no clock."""
    start = float(rules["start_balance"])
    slip = rules["slippage_bps"] / 10_000
    fees = {k: fee_for(leg.symbol, rules) / 10_000 for k, leg in enumerate(legs)}
    best_day_max = rules.get("best_day_pct")
    on_balance = rules.get("target_on") == "balance"
    target_eq = start * (1 + rules["profit_target_pct"] / 100)
    ml, dl = rules["max_loss"], rules["daily_loss"]
    trailing_loss = ml["kind"] == "trailing"
    reset_ms = _reset_ms(dl["reset_utc"]) if dl else 0
    risk_pct = float(settings["risk_pct"])
    risk_of = settings.get("risk_of", "start")
    max_pos = settings.get("max_positions")
    warm = int(settings.get("warmup_bars", WARMUP_BARS))
    on_equity = rules["on_equity"]

    # the clock: every bar open of every leg from its warm-up on, up to bars closed by end_ts
    first_i, clock = {}, set()
    for k, leg in enumerate(legs):
        i0 = bisect.bisect_left([c["ts"] for c in leg.c], start_ts)
        first_i[k] = max(0, i0 - warm)
        for c in leg.c[first_i[k]:]:
            if end_ts is None or c["ts"] + leg.tf <= end_ts:
                clock.add(c["ts"])
    clock = sorted(clock)

    balance = start
    hwm = start             # highest close equity, for the worst drop
    hwm_floor = start       # highest equity the trailing max loss could have seen (bar bests count)
    pos: Dict[int, dict] = {}
    pending: Dict[int, int] = {}          # leg -> the bar whose close decides its next open
    mark: Dict[int, float] = {}
    trades: List[dict] = []
    events: List[dict] = []
    curve: List[List[float]] = []
    skipped: Dict[str, int] = {}
    limited: Dict[str, Dict[str, int]] = {}
    started = False
    status, reason, ended_ts = "running", None, None
    day, day_bal, day_eq = None, start, start
    low_eq, worst_dd, max_open = start, 0.0, 0
    fees_paid = funding_paid = 0.0
    close_eq = start
    day_pnl: Dict[int, float] = {}        # closed profit by day, for the best-day rule
    target_held = 0                       # bars at the target that the best-day rule held back

    def real() -> Dict[int, dict]:
        return {k: p for k, p in pos.items() if not p["virtual"]}

    def unreal(k: int, price: float) -> float:
        p = pos[k]
        return (price - p["entry"]) * p["qty"] * _d(p["side"])

    def equity_now() -> float:
        return balance + sum(unreal(k, mark[k]) for k in real())

    def exit_pnl(k: int, price: float) -> float:
        p = pos[k]
        fill = exit_fill(p["side"], price, slip)
        return (fill - p["entry"]) * p["qty"] * _d(p["side"]) - fill * p["qty"] * fees[k]

    def book(k: int, price: float, ts: int, why: str) -> None:
        nonlocal balance, fees_paid
        p = pos.pop(k)
        if p["virtual"]:
            return
        fill = exit_fill(p["side"], price, slip)
        exit_fee = fill * p["qty"] * fees[k]
        got = (fill - p["entry"]) * p["qty"] * _d(p["side"]) - exit_fee
        balance += got        # the entry fee and funding were already taken from the balance
        fees_paid += exit_fee
        pnl = got - p["entry_fee"] - p["funding"]
        trades.append({"leg": legs[k].label, "side": p["side"], "entry_ts": p["ts"], "exit_ts": ts,
                       "entry": round(p["entry"], 8), "exit": round(fill, 8), "qty": p["qty"],
                       "pnl": round(pnl, 4), "r": round(pnl / p["risk_usd"], 4) if p["risk_usd"] else 0.0,
                       "fees": round(p["entry_fee"] + exit_fee, 4), "funding": round(p["funding"], 4),
                       "exit_reason": why})
        if best_day_max is not None:
            dk = _day_key(ts, reset_ms)
            day_pnl[dk] = day_pnl.get(dk, 0.0) + pnl

    def note(k: int, ts: int, what: str, why: str, **extra) -> None:
        if what == "skipped":
            skipped[why] = skipped.get(why, 0) + 1
        row = limited.setdefault(legs[k].label, {})
        row[f"{what}: {why}"] = row.get(f"{what}: {why}", 0) + 1
        events.append({"ts": ts, "leg": legs[k].label, "what": what, "why": why, **extra})

    def try_open(k: int, sig: dict, bar: dict, i: int, ts: int, virtual: bool) -> None:
        nonlocal balance, fees_paid
        leg = legs[k]
        side = sig["action"]
        fill = entry_fill(side, bar["open"], slip)
        stop = sig.get("stop")
        if stop is None or (stop - fill) * _d(side) >= 0:
            if not virtual:
                note(k, ts, "skipped", "no stop, or the open gapped through it")
            return
        tgt = resolve_target(side, fill, stop, sig.get("target"), settings.get("default_target_r"))
        if tgt is not None and (tgt - fill) * _d(side) <= 0:
            if not virtual:
                note(k, ts, "skipped", "target at or behind the entry")
            return
        base = {"side": side, "entry": fill, "stop": stop, "target": tgt, "ts": ts, "bar": i,
                "r_dist": abs(fill - stop), "best": fill, "trailed": False, "funding": 0.0,
                "entry_fee": 0.0, "virtual": virtual}
        if virtual:          # warm-up: the strategy's own trade, never on the account
            pos[k] = {**base, "qty": 1.0, "risk_usd": 0.0}
            return
        if max_pos is not None and len(real()) >= max_pos:
            note(k, ts, "skipped", "max open positions")
            return
        eq = equity_now()
        if eq <= 0:
            note(k, ts, "skipped", "no equity left")
            return
        risk_usd = risk_pct / 100 * (start if risk_of == "start" else balance)
        qty = risk_usd / abs(fill - stop)
        if leg.max_leverage is not None and qty * fill > eq * float(leg.max_leverage):
            note(k, ts, "shrunk", "strategy max_leverage", wanted_usd=round(qty * fill, 2),
                 got_usd=round(eq * float(leg.max_leverage), 2))
            qty = eq * float(leg.max_leverage) / fill
        used = sum(x["qty"] * mark[kk] / legs[kk].cap for kk, x in real().items())
        room = eq - used
        if qty * fill / leg.cap > room + 1e-9:
            got = max(0.0, room) * leg.cap / fill
            if got * fill < max(rules["min_order_usd"], 1e-9):
                note(k, ts, "skipped", "shared margin", cap=leg.cap, wanted_usd=round(qty * fill, 2),
                     room_usd=round(room, 2))
                return
            note(k, ts, "shrunk", "shared margin", cap=leg.cap, wanted_usd=round(qty * fill, 2),
                 got_usd=round(got * fill, 2))
            qty = got
        if qty * fill < rules["min_order_usd"]:
            note(k, ts, "skipped", "under the minimum order", wanted_usd=round(qty * fill, 2))
            return
        entry_fee = fill * qty * fees[k]
        balance -= entry_fee
        fees_paid += entry_fee
        pos[k] = {**base, "qty": qty, "risk_usd": abs(fill - stop) * qty, "entry_fee": entry_fee}

    for t in clock:
        if not started and t >= start_ts:
            started = True
            day = _day_key(t, reset_ms)
        active = {k: leg.at[t] for k, leg in enumerate(legs) if t in leg.at and leg.at[t] >= first_i[k]}
        bar_tf = min(legs[k].tf for k in active) if active else 0
        if started:
            dk = _day_key(t, reset_ms)
            if dk != day:
                day, day_bal, day_eq = dk, balance, close_eq
        for k, i in active.items():
            mark[k] = legs[k].c[i]["open"]

        # 1. the previous close's decisions, at this open: exits first, then entries in leg order
        wants: Dict[int, dict] = {}
        for k, i in active.items():
            j = pending.pop(k, None)
            if j is None or j != i - 1:
                continue
            p = pos.get(k)
            sig = legs[k].signal(j, p["side"] if p else "flat")
            if sig is None:
                continue
            action = sig["action"]
            if action == "short" and not legs[k].allow_short:
                action = "flat"
            if p and (action == "flat" or action != p["side"]):
                book(k, legs[k].c[i]["open"], t, "signal")
            if action in ("long", "short") and k not in pos:
                wants[k] = {**sig, "action": action}
        for k in sorted(wants):
            i = active[k]
            try_open(k, wants[k], legs[k].c[i], i, t, virtual=not started)
        if started:
            max_open = max(max_open, len(real()))

        # 2. inside the bar: stops and targets, funding, and the worst (and best) equity the bar allows
        hits: Dict[int, Tuple[float, str, bool]] = {}
        worst_px: Dict[int, float] = {}
        worst = best = 0.0
        owed: Dict[int, float] = {}
        for k in list(pos):
            p = pos[k]
            if k in active:
                hit = bar_exit(p["side"], p["stop"], p["target"], legs[k].c[active[k]], p["trailed"])
                if hit is not None:
                    hits[k] = hit
        for k, p in pos.items():
            if p["virtual"]:
                continue
            if k not in active:          # no bar of its own here: as last marked
                u = unreal(k, mark[k])
                worst, best, worst_px[k] = worst + u, best + u, mark[k]
                continue
            bar = legs[k].c[active[k]]
            hit = hits.get(k)
            if rules["funding"] and (hit is None or hit[2]):     # held through, or closed inside
                owed[k] = _d(p["side"]) * p["qty"] * p["entry"] * legs[k].funding_rate(t, t + legs[k].tf)
            lo, hi = (bar["low"], bar["high"]) if p["side"] == "long" else (bar["high"], bar["low"])
            if hit is not None and hit[1] != "target":
                # a stop: it ends the trade there
                w = exit_pnl(k, hit[0])
                worst, worst_px[k] = worst + w, hit[0]
                best += unreal(k, hi) if hit[2] else w
            else:
                # no barrier, or the target inside the bar: the low may still come before it
                worst, worst_px[k] = worst + unreal(k, lo), lo
                best += unreal(k, hi)
        for k, v in owed.items():
            pos[k]["funding"] += v
            balance -= v
            funding_paid += v
        if started:
            if on_equity:
                worst_eq, best_eq = balance + worst, balance + best
            else:   # closed balance only: what this bar's exits book
                booked = sum(exit_pnl(k, h[0]) for k, h in hits.items() if not pos[k]["virtual"])
                worst_eq = best_eq = balance + booked
            if trailing_loss:
                hwm_floor = max(hwm_floor, best_eq)
            floor = _floors(rules, start, hwm_floor, day_bal, day_eq)
            low_eq = min(low_eq, worst_eq)
            worst_dd = max(worst_dd, (hwm - worst_eq) / start)
            hit_max = worst_eq <= floor["max_loss"]
            hit_day = floor["daily_loss"] is not None and worst_eq <= floor["daily_loss"]
            if hit_max or hit_day:
                status, reason = "failed", "max_loss" if hit_max else "daily_loss"
                ended_ts = t + bar_tf
                events.append({"ts": t, "what": "breach", "why": reason, "equity": round(worst_eq, 2),
                               "floor": round(floor["max_loss"] if hit_max else floor["daily_loss"], 2)})
                for k in list(pos):
                    book(k, worst_px.get(k, mark.get(k, 0.0)), t, "breach")
                close_eq = balance
                if keep_curve:
                    curve.append([ended_ts, round(balance, 2)])
                break

        for k, h in hits.items():
            book(k, h[0], t, h[1])

        # 3. at the close: time limits, then trailing stops for the bars after this one
        for k, i in active.items():
            p = pos.get(k)
            if p is None:
                continue
            bar = legs[k].c[i]
            if legs[k].limit_bars and i - p["bar"] + 1 >= legs[k].limit_bars:
                book(k, bar["close"], t, "time_limit")
                continue
            if legs[k].trail:
                p["best"] = (max if p["side"] == "long" else min)(p["best"], bar["close"])
                new = exits_mod.trail_stop(legs[k].exits, p["side"], p["entry"], p["r_dist"], p["best"], p["stop"])
                if new is not None:
                    p["stop"], p["trailed"] = new, True
        for k, i in active.items():
            mark[k] = legs[k].c[i]["close"]
            pending[k] = i

        if started:
            close_eq = equity_now() if on_equity else balance
            hwm = max(hwm, close_eq)
            if keep_curve:
                curve.append([t + bar_tf, round(close_eq, 2)])
            at_target = balance + sum(exit_pnl(k, mark[k]) for k in real()) if on_balance else close_eq
            if at_target >= target_eq and best_day_max is not None:
                # the pass closes everything now, so what is open counts toward today
                dk = _day_key(t, reset_ms)
                as_if = {**day_pnl, dk: day_pnl.get(dk, 0.0) + sum(
                    exit_pnl(k, mark[k]) - p["entry_fee"] - p["funding"]
                    for k, p in real().items())}
                if (best_day_share(as_if) or 100.0) > best_day_max + 1e-9:
                    target_held += 1
                    continue
            if at_target >= target_eq:
                status, reason = "passed", "profit_target"
                ended_ts = t + bar_tf
                for k in list(pos):
                    book(k, mark[k], t, "passed")
                break

    if ended_ts is None:
        ended_ts = max(start_ts, (clock[-1] + min(leg.tf for leg in legs)) if clock else start_ts)
    final_eq = close_eq if status != "running" else equity_now()
    # the two equity limits in force at the end, and the start and target, so a page can draw the
    # loss-limit and target lines and the room left without re-deriving the rule set.
    cur_floors = _floors(rules, start, hwm_floor, day_bal, day_eq)
    out = {
        "status": status, "reason": reason, "start_ts": start_ts, "end_ts": ended_ts,
        "days": round(max(0, ended_ts - start_ts) / DAY_MS, 2),
        "start_balance": round(start, 2), "target_equity": round(target_eq, 2),
        "floors": {"max_loss": round(cur_floors["max_loss"], 2),
                   "daily_loss": None if cur_floors["daily_loss"] is None else round(cur_floors["daily_loss"], 2)},
        "final_equity": round(final_eq, 2), "return_pct": round((final_eq - start) / start * 100, 2),
        "lowest_equity": round(low_eq, 2), "worst_drop_pct": round(worst_dd * 100, 2),
        "trades": len(trades), "wins": sum(1 for x in trades if x["pnl"] > 0),
        "fees_usd": round(fees_paid, 2), "funding_usd": round(funding_paid, 2),
        "max_open": max_open, "skipped": skipped, "limited": limited,
        "shrunk": sum(1 for e in events if e["what"] == "shrunk"),
        "open_positions": [{"leg": legs[k].label, "side": p["side"], "entry": round(p["entry"], 8),
                            "qty": p["qty"], "stop": p["stop"], "target": p["target"], "since": p["ts"],
                            "unrealized": round(unreal(k, mark[k]), 2)} for k, p in real().items()],
        "trade_list": trades, "events": events,
    }
    if best_day_max is not None:
        share = best_day_share(day_pnl)
        out["best_day"] = {"share_pct": None if share is None else round(share, 1), "max_pct": best_day_max,
                           "held_bars": target_held}
    if keep_curve:
        out["curve"] = backtest._downsample(curve, 400)
    return out


def _floors(rules: Dict, start: float, hwm: float, day_bal: float, day_eq: float) -> Dict:
    """The two equity floors in force: max loss and daily loss (None when there is none)."""
    ml, dl = rules["max_loss"], rules["daily_loss"]
    loss = start * ml["pct"] / 100
    if ml["kind"] == "static":
        max_floor = start - loss
    else:
        max_floor = hwm - loss
        if ml.get("trail_stops_at_start", True):
            max_floor = min(max_floor, start)
    daily = None
    if dl:
        base = day_bal if dl["base"] == "day_start_balance" else day_eq
        daily = base - base * dl["pct"] / 100
    return {"max_loss": max_floor, "daily_loss": daily}


# ---------------------------------------------------------------- legs from names

def parse_leg(text: str) -> Tuple[str, str, Optional[str]]:
    """``name:SYMBOL`` or ``name:SYMBOL@fingerprint``. A symbol may hold its own prefix (xyz:INTC)."""
    t = text.strip()
    fp = None
    if "@" in t:
        t, fp = t.rsplit("@", 1)
    if ":" not in t:
        raise ValueError(f"{text!r}: give a strategy and a market as name:SYMBOL")
    name, symbol = t.split(":", 1)
    if not name or not symbol:
        raise ValueError(f"{text!r}: give a strategy and a market as name:SYMBOL")
    return name, symbol, fp or None


def _one_per_market(symbols: Sequence[str]) -> None:
    seen = set()
    for sym in symbols:
        key = market_key(sym)
        if key in seen:
            raise ValueError(f"two strategies on {key}: on one account they would be one position, so give "
                             f"each market once")
        seen.add(key)


def _one_market(s: spec.Strategy) -> spec.Strategy:
    if s.is_universe:
        raise ValueError(f"{s.name} ranks several markets; a paper account takes one market per strategy")
    return s


def pin_for(name: str, symbol: str, asked: Optional[str] = None) -> str:
    """The version a leg runs: the one asked for, else the one this market runs now (the
    deployments file), else the files as they are now, copied so they stay fixed."""
    if asked:
        return asked
    rows = state.read_json("deployments.json", [])
    key = market_key(symbol)
    for mode in ("live", "paper"):
        for r in rows if isinstance(rows, list) else []:
            if r.get("strategy") == name and r.get("mode") == mode and r.get("fingerprint") \
                    and market_key(str(r.get("symbol") or "")) == key:
                return r["fingerprint"]
    return versions.save(spec.get(name))


def load_pinned(name: str, fp: str) -> spec.Strategy:
    """The locked copy of one version, checked against its id."""
    folder = versions.copy_dir(fp, name)
    if (folder / "strategy.md").exists():
        s = spec.load_strategy(folder)
        if fingerprint.of(s) == fp:
            s.fingerprint = fp
            return s
        raise ValueError(f"the saved copy of {name} {fp} no longer matches its id")
    s = spec.get(name)
    if fingerprint.of(s) == fp:
        s.fingerprint = fp
        return s
    raise ValueError(f"version {fp} of {name} is not saved here and the files are another version, so "
                     f"this account cannot be played as it started")


def build_legs(leg_specs: Sequence[Dict], rules: Dict, refresh: bool = True, exits_default: Optional[Dict] = None,
               now_ms: Optional[int] = None, with_funding: bool = True) -> Tuple[List[Leg], List[Dict]]:
    """Legs ready to play, from ``[{strategy, symbol, fingerprint}]``. Prices are read one market
    after another. ``exits_default`` is the config's ``execution.exits``. Returns the legs and notes
    on what was left out (funding without history)."""
    legs, notes, tfs = [], [], set()
    src = rules["price_source"]
    _one_per_market([ls["symbol"] for ls in leg_specs])
    for ls in leg_specs:
        key = market_key(ls["symbol"])
        s = _one_market(load_pinned(ls["strategy"], ls["fingerprint"]))
        tfs.add(s.timeframe)
        bars = candles(src, ls["symbol"], s.timeframe, refresh=refresh, now_ms=now_ms)
        if len(bars) < 50:
            raise ValueError(f"{key} has only {len(bars)} closed {s.timeframe} bars from {src}, and it needs 50"
                             + ("" if refresh else ". Run it once without --offline to read the prices"))
        rows, reads = None, "funding" in (s.inputs or [])
        if with_funding and (rules["funding"] or reads):
            try:
                rows = funding(src, ls["symbol"], bars[0]["ts"], bars[-1]["ts"] + data.timeframe_ms(s.timeframe),
                               refresh=refresh)
            except Exception as e:  # noqa: BLE001 - a market without funding is played without it, and said so
                if "429" in str(e) or "rate-limited" in str(e):
                    raise
                notes.append(f"{key}: funding left out ({str(e)[:120]})")
            else:
                if rows is None:
                    notes.append(f"{key}: {src} has no funding history, so funding is left out")
                elif not rows:
                    notes.append(f"{key}: no funding rate is held yet, so funding is left out")
                elif rows[0][0] > bars[0]["ts"] + DAY_MS:
                    notes.append(f"{key}: funding known only from {_date(rows[0][0])}")
        elif rules["funding"]:
            notes.append(f"{key}: funding left out for this run")
        if reads and not rows:
            notes.append(f"{s.name} reads funding and there is none here, so it opens nothing")
        if "open_interest" in (s.inputs or []):
            notes.append(f"{s.name} reads open interest, which a paper account does not have, so it opens nothing")
        cap, why = leverage_cap(key, rules)
        legs.append(Leg(s, key, bars, exits_mod.merge(exits_default, s.exits), cap, why, rows, label=f"{s.name}:{key}"))
    if len(tfs) > 1:
        notes.append(f"strategies on different timeframes ({', '.join(sorted(tfs))}): each is marked on its own "
                     f"bars, so a longer bar's worst price counts once, at its open")
    return legs, notes


def day_ms(text: str) -> int:
    """``YYYY-MM-DD`` as the epoch milliseconds of that day's 00:00 UTC."""
    return int(datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


def _date(ms: Optional[int]) -> Optional[str]:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- replay

def replay(legs: Sequence[Leg], rules: Dict, settings: Dict, every_days: float = 7.0,
           first_ts: Optional[int] = None, last_ts: Optional[int] = None) -> Dict:
    """The same account started on many past dates: how often it passes, fails or is still running
    at the end of the data, and how long it took. Runs overlap, so they are not independent."""
    tf = min(l.tf for l in legs)
    warm = int(settings.get("warmup_bars", WARMUP_BARS))
    # every leg needs its lookback of history before the first start
    lo = max(l.c[min(len(l.c) - 1, max(l.s.lookback, 50))]["ts"] for l in legs)
    hi = min(l.c[-1]["ts"] for l in legs)
    lo = max(lo, first_ts or lo)
    hi = min(hi, last_ts or hi)
    step = max(tf, int(every_days * DAY_MS) // tf * tf)
    starts = list(range(lo - lo % tf + tf, hi, step))
    runs = []
    for s0 in starts:
        r = simulate(legs, rules, {**settings, "warmup_bars": warm}, s0, end_ts=None)
        r.pop("events", None)
        r.pop("open_positions", None)
        runs.append(r)
    return summarize(runs, legs, rules, settings, every_days)


def _median(xs: List[float]) -> Optional[float]:
    return round(statistics.median(xs), 2) if xs else None


def summarize(runs: List[Dict], legs: Sequence[Leg], rules: Dict, settings: Dict, every_days: float) -> Dict:
    n = len(runs)
    by = {k: [r for r in runs if r["status"] == k] for k in ("passed", "failed", "running")}
    share = {k: round(len(v) / n, 3) if n else None for k, v in by.items()}
    fails = {w: sum(1 for r in by["failed"] if r["reason"] == w) for w in ("max_loss", "daily_loss")}
    # overlap: how much of each run's span the next start's run shares
    ov = []
    for a, b in zip(runs, runs[1:]):
        span = a["end_ts"] - a["start_ts"]
        if span > 0:
            ov.append(max(0, min(a["end_ts"], b["end_ts"]) - b["start_ts"]) / span)
    limited: Dict[str, Dict[str, int]] = {}
    for r in runs:
        for leg, row in (r.get("limited") or {}).items():
            agg = limited.setdefault(leg, {})
            for why, c in row.items():
                agg[why] = agg.get(why, 0) + c
    # the same trade shows in every run that was open over it: count each once
    distinct = {(t["leg"], t["entry_ts"], t["side"]): t for r in runs for t in r["trade_list"]
                if t["exit_reason"] not in ("breach", "passed")}
    out = {
        "rules": rules.get("name"), "fee_bps": rules["fee_bps"], "fees": rules.get("fees"), "slippage_bps": rules["slippage_bps"],
        "risk_pct": settings["risk_pct"], "max_positions": settings.get("max_positions"),
        "default_target_r": settings.get("default_target_r"),
        "starts": n, "every_days": every_days,
        "first_start": _date(runs[0]["start_ts"]) if runs else None,
        "last_start": _date(runs[-1]["start_ts"]) if runs else None,
        "share": share, "counts": {k: len(v) for k, v in by.items()}, "fail_reasons": fails,
        "median_days": {"passed": _median([r["days"] for r in by["passed"]]),
                        "failed": _median([r["days"] for r in by["failed"]]),
                        "finished": _median([r["days"] for r in by["passed"] + by["failed"]])},
        "overlap": round(sum(ov) / len(ov), 3) if ov else None,
        "worst_drop_pct": max((r["worst_drop_pct"] for r in runs), default=None),
        "median_return_pct": _median([r["return_pct"] for r in runs]),
        "median_trades": _median([r["trades"] for r in runs]),
        "distinct_trades": len(distinct),
        **({"held_by_best_day": sum(1 for r in runs if (r.get("best_day") or {}).get("held_bars"))}
           if rules.get("best_day_pct") is not None else {}),
        "limited": limited,
        "caps": {l.label: {"cap": l.cap, "why": l.cap_why} for l in legs},
        "runs": [{k: r[k] for k in ("start_ts", "end_ts", "status", "reason", "days", "return_pct",
                                    "worst_drop_pct", "trades", "fees_usd", "funding_usd", "skipped", "shrunk")}
                 for r in runs],
    }
    out["says"] = replay_says(out)
    out["_distinct"] = sorted(distinct.values(), key=lambda t: (t["exit_ts"], t["leg"]))
    return out


def replay_says(s: Dict) -> str:
    if not s["starts"]:
        return "No start date fits in the data."
    sh = s["share"]
    pct = {k: round(100 * (sh[k] or 0)) for k in sh}
    md = s["median_days"]
    parts = [f"{s['starts']} start dates, one every {s['every_days']:g} days: passed {pct['passed']}%, "
             f"failed {pct['failed']}%, still running at the end of the data {pct['running']}%."]
    if md["passed"] is not None:
        parts.append(f"A pass took {md['passed']:g} days (median).")
    if md["failed"] is not None:
        parts.append(f"A fail took {md['failed']:g} days (median).")
    if s["overlap"]:
        parts.append(f"Runs overlap {round(100 * s['overlap'])}%, so they are not independent tries.")
    return " ".join(parts)


def _shares(runs: List[Dict]) -> Dict:
    n = len(runs)
    out = {k: round(sum(1 for r in runs if r["status"] == k) / n, 3) if n else None
           for k in ("passed", "failed", "running")}
    out["starts"] = n
    out["median_days_passed"] = _median([r["days"] for r in runs if r["status"] == "passed"])
    return out


def run_replays(legs: Sequence[Leg], rule_sets: Sequence[Dict], risk_pcts: Sequence[float],
                fee_bps: Sequence[Optional[float]], settings: Dict, every_days: float = 7.0,
                split_ts: Optional[int] = None, odds_days: int = 90, paths: int = 2000) -> Dict:
    """Every rule set x risk x fee, replayed over the same start dates, each beside the no-edge
    figure ``odds.py`` gives for the same trades. ``split_ts`` also reports the starts before
    and after it apart. Pure over the legs given."""
    results = []
    for rules in rule_sets:
        for l in legs:      # the legs were built with one rule set's caps: each rule set has its own
            l.cap, l.cap_why = leverage_cap(l.symbol, rules)
        for fee in fee_bps:
            r2 = with_costs(rules, fee_bps=fee) if fee is not None else rules
            for risk in risk_pcts:
                st = {**settings, "risk_pct": float(risk)}
                rep = replay(legs, r2, st, every_days=every_days)
                distinct = rep.pop("_distinct")
                runs = rep["runs"]
                rep["passed_within_days"] = {"days": odds_days, "share": round(
                    sum(1 for r in runs if r["status"] == "passed" and r["days"] <= odds_days) / len(runs), 3)
                    if runs else None}
                ne = no_edge(distinct, r2, r2["start_balance"] * float(risk) / 100, paths=paths)
                row = (ne.get("rows") or [{}])[0]
                rep["no_edge"] = {"ok": ne.get("ok"), "says": ne.get("says"), "trades_used": ne.get("trades_used"),
                                  "days_ahead": ne.get("days_ahead"),
                                  "pass_yours": (row.get("yours") or {}).get("pass"),
                                  "pass_no_edge": (row.get("no_edge") or {}).get("pass"),
                                  "range": ne.get("range"), "could_be_luck": ne.get("could_be_luck")}
                rep["mean_r"] = round(sum(t["r"] for t in distinct) / len(distinct), 4) if distinct else None
                if split_ts is not None:
                    rep["split"] = {"at": _date(split_ts),
                                    "before": _shares([r for r in runs if r["start_ts"] < split_ts]),
                                    "after": _shares([r for r in runs if r["start_ts"] >= split_ts])}
                results.append(rep)
    windows = {l.label: {"from": _date(l.c[0]["ts"]), "to": _date(l.c[-1]["ts"]), "bars": len(l.c),
                         "funding": l.funding_known,
                         "version": l.s.fingerprint} for l in legs}
    return {"paper_only": True, "every_days": every_days, "markets": windows, "results": results,
            "made_at": _date(int(time.time() * 1000))}


def table(report: Dict) -> List[str]:
    """One plain line per result, for the CLI."""
    lines = ["rules | risk % | fee bps | pass / fail / running | median days pass | starts | overlap | "
             "worst drop % | median return % | median trades | 90 days, trades drawn at random: no edge (yours)"]
    def f(v):
        return "-" if v is None else f"{round(100 * v)}%"

    for r in report["results"]:
        sh, ne = r["share"], r["no_edge"]
        lines.append(f"{r['rules']} | {r['risk_pct']:g} | {r['fee_bps']:g}{' (some markets differ)' if r.get('fees') else ''} | {f(sh['passed'])} / {f(sh['failed'])} / "
                     f"{f(sh['running'])} | {r['median_days']['passed']} | {r['starts']} | {f(r['overlap'])} | "
                     f"{r['worst_drop_pct']} | {r['median_return_pct']} | {r['median_trades']} | "
                     f"{f(ne['pass_no_edge'])} ({f(ne['pass_yours'])})")
    return lines


def dated_r(runs_or_trades: List[Dict]) -> List[Tuple[float, Optional[int]]]:
    """``(R, day)`` of each closed trade, for ``odds.report``."""
    return [(float(t["r"]), int(t["exit_ts"] // DAY_MS)) for t in runs_or_trades
            if t.get("exit_reason") not in ("breach", "passed")]


def no_edge(trades: List[Dict], rules: Dict, risk_usd: float, paths: int = 2000) -> Dict:
    """The pass chance with these trades and with the same trades moved to no edge, the way
    ``odds.py`` does it. Trades from a single continuous run are best (no overlap). A best-day
    rule is not in it, and it says so."""
    dl = rules["daily_loss"]
    start = rules["start_balance"]
    out = odds.report(dated_r(trades), "paper account", risk_sizes=[risk_usd],
                       target=start * rules["profit_target_pct"] / 100, max_loss=start * rules["max_loss"]["pct"] / 100,
                       daily_loss=(start * dl["pct"] / 100) if dl else None, paths=paths)
    if rules.get("best_day_pct") is not None and out.get("says"):
        out["says"] += " The best-day rule is not counted here, so the real chance is lower."
    return out


# ---------------------------------------------------------------- forward accounts (saved)

def _accounts_dir() -> Path:
    d = state.home() / DIR / "accounts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _replays_dir() -> Path:
    d = state.home() / DIR / "replays"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write(path: Path, obj: Any) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True))
    tmp.replace(path)


def start_account(leg_texts: Sequence[str], rules: Dict, settings: Dict, now_ms: Optional[int] = None,
                  name: Optional[str] = None) -> Dict:
    """Save a new forward account that starts at the next bar open. Nothing is traded: it is
    played again from its saved start every time its status is read."""
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    acc_id = _account_id(name or uuid.uuid4().hex[:8])
    path = _accounts_dir() / f"{acc_id}.json"
    if path.exists():
        raise ValueError(f"a paper account called {acc_id} already exists; give another --name")
    if not leg_texts:
        raise ValueError("give at least one strategy as name:SYMBOL")
    legs = []
    tf = None
    asked = [parse_leg(text) for text in leg_texts]
    _one_per_market([sym for _, sym, _ in asked])
    for n, sym, fp in asked:
        fp = pin_for(n, sym, fp)
        s = _one_market(load_pinned(n, fp))
        tf = min(tf or data.timeframe_ms(s.timeframe), data.timeframe_ms(s.timeframe))
        legs.append({"strategy": n, "symbol": price_symbol(rules["price_source"], sym), "fingerprint": fp})
    start_ts = (now_ms // tf + 1) * tf
    acc = {"id": acc_id, "created_at": now_ms, "start_ts": start_ts, "stopped_at": None,
           "rules": rules, "settings": settings, "legs": legs, "paper_only": True}
    _write(path, acc)
    return acc


def _account_id(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", name):
        raise ValueError(f"{name!r} cannot be a name here: use letters, digits, - and _ only")
    return name


def read_account(acc_id: str) -> Dict:
    path = _accounts_dir() / f"{_safe(acc_id)}.json"
    if not path.exists():
        known = ", ".join(a["id"] for a in list_accounts()) or "none yet"
        raise ValueError(f"no paper account {acc_id!r}. Known: {known}")
    try:
        return json.loads(path.read_text())
    except ValueError:
        raise ValueError(f"the file of paper account {acc_id} is damaged: {path}") from None


def list_accounts() -> List[Dict]:
    """Every saved account that can be read; ``damaged_accounts`` names the others."""
    out = []
    for p in sorted(_accounts_dir().glob("*.json")):
        acc = _load(p) if not p.name.endswith(".status.json") else None
        if isinstance(acc, dict) and acc.get("id"):
            out.append(acc)
    return out


def _load(p: Path) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def damaged_accounts() -> List[str]:
    folder = state.home() / DIR / "accounts"
    return [p.stem for p in sorted(folder.glob("*.json")) if not p.name.endswith(".status.json")
            and not isinstance(_load(p), dict)]


def account_status(acc_id: str, refresh: bool = True, now_ms: Optional[int] = None) -> Dict:
    """Play the saved account from its start to now (or to when it was stopped) and save what it
    shows, for the page. The same saved account always plays the same way on the same bars."""
    acc = read_account(acc_id)
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    end = min(now_ms, acc["stopped_at"]) if acc.get("stopped_at") else now_ms
    rules = validate_rules({k: v for k, v in acc["rules"].items() if k in RULES or k in OPTIONAL})
    legs, notes = build_legs(acc["legs"], rules, refresh=refresh, exits_default=acc["settings"].get("exits"),
                             now_ms=end)
    res = simulate(legs, rules, acc["settings"], acc["start_ts"], end_ts=end, keep_curve=True)
    snap = {"id": acc["id"], "rules": rules["name"], "start": _date(acc["start_ts"]), "start_ts": acc["start_ts"],
            "stopped_at": acc.get("stopped_at"), "as_of": end, "settings": acc["settings"],
            "legs": acc["legs"], "notes": notes, "paper_only": True, **res}
    snap["says"] = status_says(snap, rules)
    _write(_accounts_dir() / f"{acc['id']}.status.json", snap)
    return snap


def status_says(s: Dict, rules: Dict) -> str:
    start = rules["start_balance"]
    if s["as_of"] < s["start_ts"]:
        return f"Starts at the next bar open ({s['start']} UTC). Paper only: no order is ever sent."
    word = {"passed": "Passed", "failed": "Failed",
            "running": "Stopped" if s.get("stopped_at") else "Running"}[s["status"]]
    why = {"max_loss": " at the max loss limit", "daily_loss": " at the daily loss limit",
           "profit_target": " at the profit target"}.get(s["reason"] or "", "")
    held = ""
    if s["status"] == "running" and (s.get("best_day") or {}).get("held_bars"):
        held = (f" The target was reached, but the best day is over {s['best_day']['max_pct']:g}% of all "
                f"profitable days, so it is not a pass yet.")
    return (f"{word}{why} after {s['days']:g} days: equity ${s['final_equity']:,.2f} of ${start:,.0f} "
            f"({s['return_pct']:+.2f}%), {s['trades']} trades, worst drop {s['worst_drop_pct']:g}%.{held} Paper only.")


def stop_account(acc_id: str, now_ms: Optional[int] = None) -> Dict:
    acc = read_account(acc_id)
    if not acc.get("stopped_at"):
        acc["stopped_at"] = int(time.time() * 1000) if now_ms is None else now_ms
        _write(_accounts_dir() / f"{acc['id']}.json", acc)
    return acc


def replay_path(name: str) -> Path:
    return _replays_dir() / f"{_account_id(name)}.json"


def save_replay(name: str, report: Dict) -> Path:
    path = replay_path(name)
    _write(path, report)
    return path


class Refresher:
    """Keeps the saved forward accounts fresh, for the dashboard's background thread.

    An account is played again soon after one of its bars closes, one account at a time and never
    two passes at once. A stopped, passed or failed account is left alone: its result is final. A
    rate limit holds every account back for ``BACKOFF_S``; another fault holds back that account
    for ``RETRY_S``. It holds no lock of the dashboard or the trader and never runs in a page
    request."""

    SETTLE_S = 90            # the dashboard's own start comes first
    EVERY_S = 120
    BACKOFF_S = 1800
    RETRY_S = 900
    INTO_BAR_MS = 60_000     # how far into a new bar, so the price source has the closed one

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.backoff_until = 0
        self.seen: Dict[str, Dict] = {}

    def loop(self) -> None:
        time.sleep(self.SETTLE_S)
        while True:
            try:
                self.once()
            except Exception:  # noqa: BLE001 - the page keeps the last saved figures
                traceback.print_exc()
            time.sleep(self.EVERY_S)

    def once(self, now_ms: Optional[int] = None) -> Dict:
        """One pass. Says which accounts it played, for the tests."""
        if not self.lock.acquire(blocking=False):
            return {"busy": True, "refreshed": []}
        try:
            now_ms = int(time.time() * 1000) if now_ms is None else now_ms
            if now_ms < self.backoff_until or not (state.home() / DIR / "accounts").is_dir():
                return {"refreshed": []}
            done: List[str] = []
            for acc in list_accounts():
                if not self._due(acc, now_ms):
                    continue
                seen = self.seen[acc["id"]]
                try:
                    account_status(acc["id"], now_ms=now_ms)
                    seen["bar"] = now_ms // seen["tf"]
                    done.append(acc["id"])
                except Exception as e:  # noqa: BLE001 - one account never stops the others
                    if "429" in str(e) or "rate-limited" in str(e):
                        self.backoff_until = now_ms + self.BACKOFF_S * 1000
                        break
                    seen["not_before"] = now_ms + self.RETRY_S * 1000
            return {"refreshed": done}
        finally:
            self.lock.release()

    def _due(self, acc: Dict, now_ms: int) -> bool:
        saved = _load(_accounts_dir() / f"{acc['id']}.status.json")
        if acc.get("stopped_at") or (isinstance(saved, dict) and saved.get("status") in ("passed", "failed")):
            return False
        seen = self.seen.setdefault(acc["id"], {"bar": None, "tf": None, "not_before": 0})
        if seen["tf"] is None:
            try:
                seen["tf"] = min(data.timeframe_ms(load_pinned(x["strategy"], x["fingerprint"]).timeframe)
                                 for x in acc["legs"])
            except Exception:  # noqa: BLE001 - its version cannot be read: `status` says what is wrong
                seen["tf"] = HOUR_MS
        if now_ms < seen["not_before"]:
            return False
        return seen["bar"] is None or (now_ms // seen["tf"] > seen["bar"] and now_ms % seen["tf"] >= self.INTO_BAR_MS)


def view() -> Dict:
    """What the page shows, read from saved files only: no prices are read, nothing is played."""
    root = state.home() / DIR
    accounts, waiting = [], []
    refreshed_at = None
    for acc in list_accounts() if (root / "accounts").is_dir() else []:
        s = _load(root / "accounts" / f"{acc['id']}.status.json")
        if not isinstance(s, dict):      # saved, and not played yet: the dashboard does it within minutes
            waiting.append(acc["id"])
            continue
        # the per-event log can be long; the page reads the ``skipped``/``limited`` summaries
        # instead. The trade list stays: the page lists each account's trades.
        s.pop("events", None)
        if isinstance(s.get("as_of"), int):
            refreshed_at = s["as_of"] if refreshed_at is None else max(refreshed_at, s["as_of"])
        accounts.append(s)
    replays = []
    for p in sorted((root / "replays").glob("*.json")):
        r = _load(p)
        if not isinstance(r, dict):
            continue
        for row in r.get("results") or []:
            row.pop("runs", None)
        r["name"] = p.stem
        replays.append(r)
    return {"paper_only": True, "accounts": accounts, "waiting": waiting, "damaged": damaged_accounts(),
            "replays": replays, "refreshed_at": refreshed_at}
