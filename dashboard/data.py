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
* ``csv:<path>`` - a CSV with columns ts,open,high,low,close,volume.
* ``-`` - JSON candles on stdin, e.g. fetched by the agent from its broker's MCP tools.
  Accepts a list of dicts (ts/open/high/low/close/volume, or t/o/h/l/c/v) or a list of
  ``[ts, open, high, low, close, volume]`` rows.

Your own: drop ``~/.opentradingagents/data/<name>.py`` defining ``candles(symbol, timeframe,
bars)``, and optionally ``forming(symbol, timeframe)`` for the candle still being built.
It then works everywhere ``binance`` does, including live.
"""
import csv
import importlib.util
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

from . import state
from .providers import fortell, hyperliquid, jupiter_perps, pacifica, phoenix, yahoo

BINANCE_URL = "https://data-api.binance.vision/api/v3/klines"
_UNIT_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}


def timeframe_ms(tf: str) -> int:
    return int(tf[:-1]) * _UNIT_MS[tf[-1]]


BUILTIN = ("binance", "fortell", "phoenix", "pacifica", "jupiter-perps", "yahoo") + tuple(hyperliquid.DEXES)

#: Realistic trading cost, per side, in basis points, for each candle source. Used when the
#: user has NOT pinned ``execution.fee_bps`` / ``slippage_bps`` in their config, so a forward
#: (paper) test is charged the cost of the venue its prices come from instead of running for
#: free. A costless forward test flatters every result: the same BTC strategy that showed
#: +14.9% with no costs was -66.6% once realistic fees and slippage were applied.
#:
#: Each entry is a conservative taker fee plus a modest slippage allowance a side. The two
#: anchored numbers come from the skill's venue table (Fortell ~3.5 bps a side, Binance ~10
#: bps a side); the Phoenix figure matches the adapter's own 0.1% taker default. Anything not
#: listed -- a CSV, stdin, or a user-written source -- falls back to ``DEFAULT_COSTS``.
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


def venue_costs(source: Optional[str]) -> Dict[str, float]:
    """The default per-side fee and slippage (bps) for a candle source. ``csv:<path>`` and
    any unknown source fall back to ``DEFAULT_COSTS`` -- never free."""
    key = (source or "").split(":", 1)[0]  # csv:<path> -> csv -> fallback
    return dict(VENUE_COSTS.get(key, DEFAULT_COSTS))


def resolve_costs(execution: Dict, source: Optional[str]) -> Dict[str, float]:
    """The fee and slippage a forward test should charge.

    A positive ``execution`` value is the user's own choice and wins. A value that is unset,
    null or 0 -- which is the shipped default, and so what almost everyone has -- means "use a
    realistic default for the venue these prices come from" rather than "run for free". There
    is deliberately no way to make a paper track costless, because a costless forward test is
    the exact thing this guards against; the one-off backtest on the strategy card and the
    ``--fee-bps`` CLI flag keep their own (costless) defaults for an idealised view.
    """
    base = venue_costs(source)
    out: Dict[str, float] = {}
    for k in ("fee_bps", "slippage_bps"):
        v = execution.get(k)
        out[k] = float(v) if v else base[k]  # unset / null / 0 -> venue default
    return out


def sources() -> List[str]:
    """Everything that can be used as ``data:``: built in, then the user's own."""
    d = state.home() / "data"
    local = sorted(p.stem for p in d.glob("*.py")) if d.exists() else []
    return list(BUILTIN) + [n for n in local if n not in BUILTIN]


def _local(source: str):
    """A user-written source in ~/.opentradingagents/data/<name>.py, or None."""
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


def load(source: str, symbol: str, timeframe: str, bars: int, closed_only: bool = True) -> List[dict]:
    if source == "-":
        candles = parse_json(sys.stdin.read())
    elif source.startswith("csv:"):
        candles = read_csv(Path(source[4:]))
    elif source == "binance":
        candles = fetch_binance(symbol, timeframe, bars)
    elif source == "fortell":
        candles = fortell.candles(symbol, timeframe, bars)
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ts", "open", "high", "low", "close", "volume"])
        w.writeheader()
        w.writerows(candles)


def fetch_binance(symbol: str, timeframe: str, bars: int) -> List[dict]:
    """Fetch the most recent ``bars`` candles, using and extending a local cache."""
    cache = state.home() / "cache" / f"binance-{symbol}-{timeframe}.csv"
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
