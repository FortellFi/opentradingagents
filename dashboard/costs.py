"""Which costs a simulated trade is charged: the ones of the venue it would trade on.

Fees and slippage are set by the venue that takes the order. The price source only supplies
the history, so it never decides them. Backtests, the strategy card and paper all ask here,
and the first of these that is known wins, for the fee and the slippage each on its own:

1. what the user typed: ``--fee-bps`` / ``--slippage-bps``, else ``execution`` in the config;
2. the venue: ``--venue``, else the one this strategy trades on, else ``execution.venue``,
   else the only venue connected, else the only one picked during setup;
3. no venue, or one without a known cost: ``data.DEFAULT_COSTS``, and ``assumed`` is true so
   every reader can say that the number is a guess.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from . import data, deployments, state
from .providers import hyperliquid

KEYS = ("fee_bps", "slippage_bps")
NAMES = {"fee_bps": "fee", "slippage_bps": "slippage"}
#: Price sources that are in the cost table but take no orders.
NOT_VENUES = {"yahoo"}
_ALIASES = {"binanceusdm": "binance", "binancecoinm": "binance"}


def venues() -> List[str]:
    """Every venue with a known usual cost."""
    return sorted(set(data.VENUE_COSTS) - NOT_VENUES)


def _key(name: Optional[str]) -> str:
    k = str(name or "").strip().lower().replace("_", "-")
    return _ALIASES.get(k, k)


def venue_of(conn: Dict) -> str:
    """The venue behind a connection, under its name in the cost table when it has one."""
    if conn.get("dex"):   # a Hyperliquid connection that trades one HIP-3 dex
        for name, dex in hyperliquid.DEXES.items():
            if dex == conn["dex"]:
                return name
    kind = conn.get("kind")
    return _key(conn.get("exchange") or conn.get("adapter") if kind in (None, "ccxt", "local") else kind)


def _connections() -> Dict[str, Dict]:
    from . import trader  # lazy: trader is heavy and a plain backtest may never need it
    return state.read_json(trader.CONNECTIONS, {})


def _dearest(names: Iterable[str]) -> Optional[str]:
    """One venue out of several this strategy trades on: the one that costs most, so a result
    is never flattered by the cheaper of the two."""
    return max(sorted(names), key=lambda v: sum(data.venue_costs(v).values()), default=None)


def pick_venue(cfg: Dict, strategy: Optional[str] = None, symbol: Optional[str] = None,
               asked: Optional[str] = None) -> Tuple[Optional[str], str]:
    """``(venue, how it was picked)``. The venue is None when nothing settles it, and the
    second value then says why in plain words."""
    conns = _connections()
    if asked:
        venue = venue_of(conns[asked]) if asked in conns else _key(asked)
        if asked not in conns and venue not in venues():
            raise ValueError(f"no known costs for {asked!r}. Known venues: {', '.join(venues())}. For "
                             f"any other, leave --venue out and give --fee-bps and --slippage-bps.")
        return venue, "--venue"
    if strategy:
        rows = [w for w in deployments.watched() if w["strategy"] == strategy]
        here = [w for w in rows if symbol and w["symbol"] == symbol.upper()]
        used = {venue_of(conns[t["connection"]]) for w in (here or rows)
                for t in w["trades"] if t["connection"] in conns}
        if used:
            return _dearest(used), "the venue it trades on"
    chosen = (cfg.get("execution") or {}).get("venue")
    if chosen:
        return (venue_of(conns[chosen]) if chosen in conns else _key(chosen)), "execution.venue in your config"
    connected = {venue_of(c) for c in conns.values()}
    if len(connected) == 1:
        return connected.pop(), "your connected venue"
    if connected:
        return None, f"several venues are connected ({', '.join(sorted(connected))}) and none is picked"
    picked = state.profile().get("venues") or []
    picked = {_key(v) for v in ([picked] if isinstance(picked, str) else picked)} - {"later", ""}
    if len(picked) == 1:
        return picked.pop(), "the venue you picked during setup"
    return None, "no venue is picked"


def charge(cfg: Dict, strategy: Optional[str] = None, symbol: Optional[str] = None,
           venue: Optional[str] = None, fee_bps: Optional[float] = None,
           slippage_bps: Optional[float] = None) -> Dict:
    """What to charge per side, and where each number came from.

    ``fee_bps`` and ``slippage_bps`` are what was typed for this one run; there 0 means free.
    In the config 0 is the shipped "not set", so it never makes a run free.
    """
    typed = {"fee_bps": fee_bps, "slippage_bps": slippage_bps}
    ex = cfg.get("execution") or {}
    name, how = pick_venue(cfg, strategy, symbol, venue)
    known = name in venues()
    base = data.venue_costs(name if known else None)
    out: Dict = {"venue": name}
    where: Dict[str, str] = {}
    for k in KEYS:
        if typed[k] is not None:
            out[k], where[k] = float(typed[k]), "--" + k.replace("_", "-")
        elif ex.get(k):
            out[k], where[k] = float(ex[k]), f"execution.{k} in your config"
        else:
            out[k], where[k] = base[k], f"{name}, {how}" if known else "assumed"
    out["from"] = where
    out["assumed"] = "assumed" in where.values()
    out["says"] = _says(out, name, how)
    return out


def _says(c: Dict, name: Optional[str], how: str) -> str:
    """One or two plain sentences: what was charged, where it came from, and what is a guess."""
    where = c["from"]
    amount = {k: f"{c[k]:g} bps {NAMES[k]}" for k in KEYS}
    known = [k for k in KEYS if where[k] != "assumed"]
    guessed = [k for k in KEYS if where[k] == "assumed"]
    parts = []
    if len(known) == 2 and where["fee_bps"] == where["slippage_bps"]:
        parts.append(f"Costs per side: {amount['fee_bps']} and {amount['slippage_bps']} ({where['fee_bps']}).")
    elif known:
        parts.append("Costs per side: " + " and ".join(f"{amount[k]} ({where[k]})" for k in known) + ".")
    if guessed:
        why = f"no usual cost is known for {name}" if name else how
        fix = ("Give its costs with --fee-bps and --slippage-bps, or execution.fee_bps and "
               "execution.slippage_bps in your config." if name else
               "Pick the venue you will trade on, with --venue or execution.venue in your config, "
               "to use its costs.")
        parts.append(f"Assumed {' and '.join(amount[k] for k in guessed)} per side, because {why}. {fix}")
    free = [NAMES[k] for k in KEYS if not c[k]]
    if free:
        parts.append(f"This run charged no {' and no '.join(free)}, so real trading will do worse.")
    return " ".join(parts)
