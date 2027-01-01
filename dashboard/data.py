"""Candle sources. Each strategy says which one it wants (``data:`` in strategy.md);
``config.yaml`` holds the default, and ``--data`` overrides both.

Built in:

* ``binance`` - public Binance spot klines (data-api.binance.vision), no API key, streamed
  over a WebSocket when live. Cached under ``~/.opentradingagents/cache``.
* ``fortell`` - Phoenix perps on fortell.finance: crypto, US stocks and commodities. Uses
  the key from the Fortell connection added in the dashboard. No stream, so it is polled.
* ``phoenix`` - Phoenix perps on Solana, read directly: crypto, US stocks, ETFs,
  commodities and FX. Public, no key; history from each market's listing. Polled.
* ``pacifica`` - Pacifica perps on Solana. Public, no key; klines and live mark price.
  Polled; the live price of every pair comes from one shared read.
* ``jupiter-perps`` - Jupiter Perps markets (SOL, ETH, BTC) from Jupiter's own public
  chart data on Solana. Public, no key. Polled.
* ``hyperliquid`` - Hyperliquid perps. Public, no key; the most recent 5000 candles of a
  timeframe. Polled.
* ``yahoo`` - Yahoo's public chart JSON: long daily (``1d`` only) history for US stocks,
  ETFs, commodities and FX, going back years. Public, no key. For research and backtests;
  downloaded on demand and cached on disk, never streamed and not a trading venue.
* ``tradexyz`` - trade.xyz, the HIP-3 markets on Hyperliquid under ``xyz:``: US stocks,
  indices, commodities and FX. Same as ``hyperliquid``; ``AAPL`` means ``xyz:AAPL``.
* ``csv:<path>`` - a CSV with columns ts,open,high,low,close,volume. The path may hold a
  ``{symbol}`` placeholder (``csv:data/{symbol}.csv``), so a run over several markets reads
  one file per market.
* ``-`` - JSON candles on stdin, e.g. fetched by the agent from its broker's MCP tools.
  Accepts a list of dicts (ts/open/high/low/close/volume, or t/o/h/l/c/v) or a list of
  ``[ts, open, high, low, close, volume]`` rows.

Your own: drop ``~/.opentradingagents/data/<name>.py`` defining ``candles(symbol, timeframe,
bars)``, and optionally ``forming(symbol, timeframe)`` for the candle still being built.
It then works everywhere ``binance`` does, including live.

Optional inputs beside price (``inputs:`` in strategy.md, see ``inputs.py``) come from the
table ``INPUT_SOURCES`` below. A source of your own may supply them too, by defining
``funding(symbol, start_ms, end_ms)`` and/or ``open_interest(symbol, start_ms, end_ms)``,
each returning a list of ``{"known_at": ms, "value": float}`` (or ``[known_at, value]``)
oldest first. ``known_at`` is the earliest moment the value could have been read, never
earlier; funding is the settled rate in basis points per 8 hours, open interest is in coins.

A source whose markets trade around the clock while the real market behind them keeps hours may
also define ``calendar(symbol)``, returning those hours as the dict ``sessions.py`` describes, or
None for a market with no hours.
"""
import csv
import functools
import importlib.util
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import certs, ratelimit, reqbudget, state
from .providers import binance_futures, fortell, hyperliquid, jupiter_perps, pacifica, phoenix, yahoo

BINANCE_URL = "https://data-api.binance.vision/api/v3/klines"
_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}

#: Polite pacing for Binance's public klines: a run over many markets pages through one
#: symbol after another, and this keeps that well under the public limit. The bucket never
#: drops a call, it only delays one (see ``reqbudget``).
BINANCE_RATE_PER_SEC = 5.0
BINANCE_BURST = 5.0
_binance_bucket = reqbudget.TokenBucket(BINANCE_RATE_PER_SEC, BINANCE_BURST)

#: Fewest candles a market needs to be part of a pooled run (the backtester's own minimum).
MIN_BARS = 50
#: Set in the side processes of Auto ideas: a source that needs the person's key is read from its stored candles only.
WITHOUT_KEYS = False


def timeframe_ms(tf: str) -> int:
    return int(tf[:-1]) * _UNIT_MS[tf[-1]]


BUILTIN = ("binance", "fortell", "phoenix", "pacifica", "jupiter-perps", "yahoo") + tuple(hyperliquid.DEXES)

#: Realistic trading cost, per side, in basis points, for each venue. ``costs.py`` decides
#: which venue applies (the one a strategy trades on, never the one its prices come from) and
#: uses these when the user has not typed costs of their own. A costless forward test flatters every result: the same BTC strategy that showed
#: +14.9% with no costs was -66.6% once realistic fees and slippage were applied.
#:
#: Each entry is a conservative taker fee plus a modest slippage allowance a side. The two
#: anchored numbers come from the skill's venue table (Fortell ~3.5 bps a side, Binance ~10
#: bps a side); the Phoenix figure matches the adapter's own 0.1% taker default. Anything not
#: listed falls back to ``DEFAULT_COSTS``.
DEFAULT_COSTS: Dict[str, float] = {"fee_bps": 10.0, "slippage_bps": 5.0}
VENUE_COSTS: Dict[str, Dict[str, float]] = {
    "fortell": {"fee_bps": 3.5, "slippage_bps": 2.0},
    "phoenix": {"fee_bps": 10.0, "slippage_bps": 5.0},
    "binance": {"fee_bps": 10.0, "slippage_bps": 5.0},
    "hyperliquid": {"fee_bps": 4.5, "slippage_bps": 3.0},
    "tradexyz": {"fee_bps": 4.5, "slippage_bps": 3.0},
    "jupiter-perps": {"fee_bps": 6.0, "slippage_bps": 3.0},   # 0.06% open/close fee
    # Yahoo is a historical DATA source, not a venue: you cannot trade on it, so there is no
    # real fee to anchor to. A paper test on Yahoo prices still must not run for free, so this
    # is a deliberately conservative placeholder (a typical retail equity/ETF round-trip is
    # cheaper, but the venue a strategy would actually trade on sets the true cost). Keep it at
    # the DEFAULT_COSTS level so a Yahoo-backed forward test is never flattered by zero costs.
    "yahoo": {"fee_bps": 10.0, "slippage_bps": 5.0},
}


#: Optional inputs beside price, per candle source (see ``inputs.py``). Each fetcher is
#: ``fn(symbol, start_ms, end_ms, timeout) -> [(known_at_ms, value)]``. A source not listed
#: here has none; ``list --inputs`` prints this table.
INPUT_SOURCES: Dict[str, Dict] = {
    "binance": {"label": binance_futures.LABEL, "note": binance_futures.NOTE,
                "history": binance_futures.HISTORY, "funding": binance_futures.funding,
                "open_interest": binance_futures.open_interest, "hourly": ("funding",)},
}
for _src, _dex in hyperliquid.DEXES.items():
    INPUT_SOURCES[_src] = {
        "label": hyperliquid.LABEL if not _dex else f"{_src} perpetual on Hyperliquid ({_dex}:)",
        "note": None, "history": dict(hyperliquid.HISTORY), "why_not": dict(hyperliquid.WHY_NOT),
        "hourly": ("funding",),   # settles on the hour: no need to read more often
        "funding": functools.partial(hyperliquid.funding, dex=_dex)}


def _local_input(mod, name: str) -> Callable:
    """A user source's ``funding`` / ``open_interest`` function, wrapped to the table's shape."""
    fn = getattr(mod, name)

    def call(symbol: str, start_ms: int, end_ms: int, timeout: float = 20.0):
        out = []
        for r in fn(symbol, start_ms, end_ms) or []:
            t, v = (r.get("known_at", r.get("ts")), r.get("value")) if isinstance(r, dict) else r[:2]
            if t is None or v is None:
                continue
            t = int(float(t))
            out.append((t * 1000 if t < 10_000_000_000 else t, float(v)))
        return sorted(out)
    return call


def input_source(source: Optional[str]) -> Optional[Dict]:
    """What ``source`` offers beside price: its ``INPUT_SOURCES`` entry, or for a source of the
    user's own, the ``funding`` / ``open_interest`` functions it defines. None when it has none."""
    source = source or ""
    if source in INPUT_SOURCES:
        return INPUT_SOURCES[source]
    if source == "-" or source.startswith("csv:") or source in BUILTIN:
        return None
    mod = _local(source)
    got = {n: _local_input(mod, n) for n in ("funding", "open_interest") if mod and hasattr(mod, n)}
    if not got:
        return None
    return {"label": f"your own source {source}", "note": None,
            "history": {n: "what your function returns" for n in got}, **got}


def venue_costs(source: Optional[str]) -> Dict[str, float]:
    """The usual per-side fee and slippage (bps) of a venue. An unknown name (``csv:<path>``,
    a user-written source) falls back to ``DEFAULT_COSTS`` -- never free."""
    key = (source or "").split(":", 1)[0]  # csv:<path> -> csv -> fallback
    return dict(VENUE_COSTS.get(key, DEFAULT_COSTS))


def sources() -> List[str]:
    """Everything that can be used as ``data:``: built in, then the user's own."""
    d = state.home() / "data"
    local = sorted(p.stem for p in d.glob("*.py")) if d.exists() else []
    return list(BUILTIN) + [n for n in local if n not in BUILTIN]


def _local(source: str):
    """A user-written source in ~/.opentradingagents/data/<name>.py, or None. A name only: one that
    points anywhere else (``../x``, ``/x``) is no source, so nothing outside that folder runs."""
    if not source or source.startswith(".") or any(c in source for c in "/\\:\0"):
        return None
    path = state.home() / "data" / f"{source}.py"
    if not path.exists():
        return None
    spec_ = importlib.util.spec_from_file_location(f"opentradingagents_data_{source}", path)
    mod = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(mod)
    if not hasattr(mod, "candles"):
        raise ValueError(f"{path} must define candles(symbol, timeframe, bars)")
    return mod


def forming(source: str, symbol: str, timeframe: str) -> Optional[dict]:
    """The candle still being built, for sources polled instead of streamed. None if unknown."""
    if source == "fortell":
        return fortell.forming(symbol, timeframe)
    if source == "phoenix":
        return phoenix.forming(symbol, timeframe)
    if source == "pacifica":
        return pacifica.forming(symbol, timeframe)
    if source == "jupiter-perps":
        return jupiter_perps.forming(symbol, timeframe)
    if source in hyperliquid.DEXES:
        return hyperliquid.forming(symbol, timeframe, hyperliquid.DEXES[source])
    mod = _local(source)
    if mod is not None and hasattr(mod, "forming"):
        got = mod.forming(symbol, timeframe)
        return _norm(got) if got else None
    return None


def calendar(source: str, symbol: str) -> Optional[dict]:
    """The hours of the real market behind ``symbol`` on this source (see ``sessions.py``), or None
    when it has none or the source prints candles only while that market is open. No network."""
    if source in ("phoenix", "fortell"):   # Fortell's markets are Phoenix's
        return phoenix.calendar(symbol)
    if source in hyperliquid.DEXES:
        return hyperliquid.calendar(symbol, hyperliquid.DEXES[source])
    if source in BUILTIN:
        return None
    mod = _local(source)
    return mod.calendar(symbol) if mod is not None and hasattr(mod, "calendar") else None


def load(source: str, symbol: str, timeframe: str, bars: int, closed_only: bool = True) -> List[dict]:
    if source == "-":
        candles = parse_json(sys.stdin.read())
    elif source.startswith("csv:"):
        candles = read_csv(Path(source[4:].replace("{symbol}", symbol)))
    elif source == "binance":
        candles = fetch_binance(symbol, timeframe, bars)
    elif source == "fortell":
        candles = (fortell.stored if WITHOUT_KEYS else fortell.candles)(symbol, timeframe, bars)
    elif source == "phoenix":
        candles = phoenix.candles(symbol, timeframe, bars)
    elif source == "pacifica":
        candles = pacifica.candles(symbol, timeframe, bars)
    elif source == "jupiter-perps":
        candles = jupiter_perps.candles(symbol, timeframe, bars)
    elif source == "yahoo":
        candles = yahoo.candles(symbol, timeframe, bars)
    elif source in hyperliquid.DEXES:
        candles = hyperliquid.candles(symbol, timeframe, bars, hyperliquid.DEXES[source])
    else:
        mod = _local(source)
        if mod is None:
            raise ValueError(f"unknown data source {source!r} (have: {', '.join(sources())}, csv:<path>, -)")
        candles = [_norm(c) for c in mod.candles(symbol, timeframe, bars)]
    candles.sort(key=lambda c: c["ts"])
    if closed_only:
        now_ms = int(time.time() * 1000)
        tf = timeframe_ms(timeframe)
        candles = [c for c in candles if c["ts"] + tf <= now_ms]
    return candles[-bars:]


def load_many(source: str, symbols: List[str], timeframe: str,
              bars: int) -> Tuple[Dict[str, List[dict]], List[dict]]:
    """Candles for several markets, fetched one at a time in the order given.

    Returns ``(candles_by_symbol, skipped)``. A market that fails to load, or has fewer than
    ``MIN_BARS`` candles, is skipped and listed as ``{"symbol", "error"}`` rather than
    stopping the run, so one delisted ticker does not lose the other nineteen. Two things do
    stop it:

    * the source is rate-limited (``ratelimit.blocked_until``). Carrying on would only fail
      every later market too, and a result over the markets that happened to come first is
      not the list that was asked for, so this raises instead.
    * fewer than two markets are usable: there is nothing to pool.

    Sequential on purpose: each provider paces its own calls, and parallel fetches are how a
    public key gets rate-limited."""
    out: Dict[str, List[dict]] = {}
    skipped: List[dict] = []

    def stop_if_blocked(tried: int) -> None:
        until = ratelimit.blocked_until(source)
        if until:
            raise ValueError(
                f"{source} has rate-limited us until {ratelimit.until_text(until)}, so the run "
                f"stopped after {tried} of {len(symbols)} markets. Try again after then.")

    for i, sym in enumerate(symbols):
        stop_if_blocked(i)
        try:
            got = load(source, sym, timeframe, bars)
        except Exception as e:  # noqa: BLE001 - one bad market is listed, not fatal
            stop_if_blocked(i + 1)
            skipped.append({"symbol": sym, "error": certs.brief(e, 200)})
            continue
        if len(got) < MIN_BARS:
            skipped.append({"symbol": sym,
                            "error": f"only {len(got)} candles, need at least {MIN_BARS}"})
            continue
        out[sym] = got
    if len(out) < 2:
        raise ValueError(
            f"only {len(out)} of {len(symbols)} markets could be loaded from {source}, and a "
            f"pooled run needs at least two"
            + (": " + "; ".join(f"{x['symbol']}: {x['error']}" for x in skipped) if skipped else ""))
    return out, skipped


def parse_json(text: str) -> List[dict]:
    raw = json.loads(text)
    if isinstance(raw, dict):
        for key in ("candles", "data", "bars", "result"):
            if isinstance(raw.get(key), list):
                raw = raw[key]
                break
    if not isinstance(raw, list):
        raise ValueError("expected a JSON list of candles")
    return [_norm(row) for row in raw]


def _norm(row) -> dict:
    if isinstance(row, (list, tuple)):
        ts, o, h, l, c = row[:5]
        v = row[5] if len(row) > 5 else 0
    else:
        def get(*keys):
            return next((row[k] for k in keys if k in row), None)

        ts = get("ts", "t", "time", "timestamp", "openTime")
        o, h, l, c = get("open", "o"), get("high", "h"), get("low", "l"), get("close", "c")
        v = get("volume", "v") or 0
    ts = int(float(ts))
    if ts < 10_000_000_000:  # seconds -> ms
        ts *= 1000
    return {"ts": ts, "open": float(o), "high": float(h), "low": float(l), "close": float(c), "volume": float(v)}


def read_csv(path: Path) -> List[dict]:
    with open(path, newline="") as f:
        return [_norm(r) for r in csv.DictReader(f)]


def write_csv(path: Path, candles: List[dict]) -> None:
    if state.READ_ONLY:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ts", "open", "high", "low", "close", "volume"])
        w.writeheader()
        w.writerows(candles)


def fetch_binance(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """Fetch the most recent ``bars`` candles, using and extending a local cache."""
    cache = state.home() / "cache" / f"binance-{state.safe_name(symbol)}-{timeframe}.csv"
    tf = timeframe_ms(timeframe)
    have = read_csv(cache) if cache.exists() else []
    now_ms = int(time.time() * 1000)
    start = now_ms - (bars + 2) * tf
    if have and have[0]["ts"] <= start:
        start = have[-1]["ts"]
    else:
        have = []
    fresh: List[dict] = []
    cursor = start
    while cursor < now_ms:
        q = urllib.parse.urlencode({"symbol": symbol, "interval": timeframe, "startTime": cursor, "limit": 1000})
        req = urllib.request.Request(f"{BINANCE_URL}?{q}", headers={"User-Agent": "opentradingagents/0.1"})
        _binance_bucket.acquire()
        with urllib.request.urlopen(req, timeout=20) as r:
            rows = json.loads(r.read())
        if not rows:
            break
        fresh.extend(_norm(row) for row in rows)
        nxt = rows[-1][0] + tf
        if nxt <= cursor:
            break
        cursor = nxt
    merged = {c["ts"]: c for c in have}
    merged.update({c["ts"]: c for c in fresh})
    out = [merged[k] for k in sorted(merged)]
    write_csv(cache, out)
    return out
