"""Which costs a simulated trade is charged: the ones of the venue it would trade on.

Fees and slippage are set by the venue that takes the order. The price source only supplies
the history, so it never decides them. Backtests, the strategy card and paper all ask here,
and the first of these that is known wins, for the fee and the slippage each on its own:

1. what the user typed: ``--fee-bps`` / ``--slippage-bps``, else ``execution`` in the config;
2. the venue: ``--venue``, else the one this strategy trades on, else ``execution.venue``,
   else the only venue connected, else the only one picked during setup;
3. no venue, or one without a known cost: ``data.DEFAULT_COSTS``, and ``assumed`` is true so
   every reader can say that the number is a guess.

A backtest also reads the user's own fills on the venue (``slippage.py``): from enough of them on,
their mean takes the place of the venue's usual slippage. How funding is charged is planned here
and worked out in ``funding.py``.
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
           slippage_bps: Optional[float] = None, measured: bool = False,
           stop_slippage_bps: Optional[float] = None, funding_bps: Optional[float] = None,
           source: Optional[str] = None) -> Dict:
    """What to charge per side, and where each number came from.

    ``fee_bps`` and ``slippage_bps`` are what was typed for this one run; there 0 means free.
    In the config 0 is the shipped "not set", so it never makes a run free.

    ``measured`` (a backtest asks for it; paper and the live card do not, so a running record is
    never re-costed) replaces the venue's usual slippage with the user's own measured mean on
    that venue once there are enough fills (``slippage.use``), and gives stop exits their own
    number. ``stop_slippage_bps`` typed wins for stop exits. The result always carries
    ``stop_slippage_bps`` (the market-fill number when nothing else applies) and ``funding``,
    the funding plan (``funding.plan``) with ``funding_bps`` typed winning.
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
    out["stop_slippage_bps"] = out["slippage_bps"]
    where["stop_slippage_bps"] = where["slippage_bps"]
    if measured and name and typed["slippage_bps"] is None and not ex.get("slippage_bps"):
        from . import slippage
        used = slippage.use(slippage.measure(slippage.connections_on(name), venue=name), out["slippage_bps"], name)
        out["slippage_measured"] = used
        if used["from"] == "measured":
            out["slippage_bps"] = used["market_bps"]
            where["slippage_bps"] = f"your measured fills on {name}"
        if used["stop_from"] == "measured":
            where["stop_slippage_bps"] = f"your measured stop fills on {name}"
        out["stop_slippage_bps"] = used["stop_bps"]
        if used["stop_from"] != "measured":
            where["stop_slippage_bps"] = where["slippage_bps"]
    if stop_slippage_bps is not None:
        out["stop_slippage_bps"], where["stop_slippage_bps"] = float(stop_slippage_bps), "--stop-slippage-bps"
    out["from"] = where
    out["assumed"] = "assumed" in where.values()
    out["says"] = _says(out, name, how)
    if (out.get("slippage_measured") or {}).get("says"):
        out["says"] += " " + out["slippage_measured"]["says"]
    if out["stop_slippage_bps"] != out["slippage_bps"]:
        out["says"] += (f" Stop exits are charged {out['stop_slippage_bps']:g} bps "
                        f"({where['stop_slippage_bps']}).")
    from . import funding
    out["funding"] = funding.plan(name, source, funding_bps, symbol)
    used = out.get("slippage_measured") or {}
    out["says_shared"] = (_says({**out, "from": {**where, "slippage_bps": where["slippage_bps"].replace(
        f"your measured fills on {name}", f"the user's own fills on {name}")}}, name, how)
        + (" " + used["says_shared"] if used.get("says_shared") else ""))
    return out


#: The cost fields a saved, printed or shared result may carry, each nested block with its own
#: list. Anything else a cost dict picks up inside the code (connection names, accounts, fills)
#: is dropped here, so a field added later cannot leak by accident.
PUBLIC = ("fee_bps", "slippage_bps", "stop_slippage_bps", "funding_bps", "venue", "from", "assumed",
          "says", "says_shared", "model", "funding", "charged_usd", "slippage_measured", "open_stop")
PUBLIC_FUNDING = ("model", "venue", "rate_source", "note", "typical_bps_8h", "counts", "paid_usd",
                  "paid_pct", "settlements_held", "assumed", "says", "approximations", "errors")
PUBLIC_CHARGED = ("fee", "slippage", "funding", "open_stop", "total", "pct", "funding_settlements")
PUBLIC_MEASURED = ("venue", "market_bps", "stop_bps", "from", "stop_from", "says", "measured", "left_out",
                   "left_out_at_open", "enough_at")
#: The extra loss of a stop hit at the real market's open (``sessions.open_stop_record``).
PUBLIC_OPEN_STOP = ("extra_r", "market", "from", "stops", "usd", "says")


def public(c: Dict, shared: bool = False) -> Dict:
    """``c`` cut to the allowed fields. ``shared`` (a report that leaves this computer) also drops
    the user's fill counts and measured means, and says only that slippage came from their own
    fills."""
    c = c or {}
    out = {k: c[k] for k in PUBLIC if k in c}
    if isinstance(out.get("from"), dict):
        out["from"] = {k: str(v) for k, v in out["from"].items() if k in KEYS + ("stop_slippage_bps",)}
    if isinstance(out.get("funding"), dict):
        f = {k: out["funding"][k] for k in PUBLIC_FUNDING if k in out["funding"]}
        if "errors" in f:
            f["errors"] = [str(e)[:200] for e in (f["errors"] or [])][:5]
        out["funding"] = f
    if isinstance(out.get("charged_usd"), dict):
        out["charged_usd"] = {k: out["charged_usd"][k] for k in PUBLIC_CHARGED if k in out["charged_usd"]}
    if isinstance(out.get("open_stop"), dict):
        out["open_stop"] = {k: out["open_stop"][k] for k in PUBLIC_OPEN_STOP if k in out["open_stop"]}
    if isinstance(out.get("slippage_measured"), dict):
        m = out["slippage_measured"]
        out["slippage_measured"] = {k: m[k] for k in PUBLIC_MEASURED if k in m}
    if shared:
        out.pop("slippage_measured", None)
        if c.get("says_shared"):
            out["says"] = c["says_shared"]
        if isinstance(out.get("from"), dict):
            out["from"] = {k: v.replace("your measured", "the user's own") for k, v in out["from"].items()}
    return out


def without_funding(c: Dict, why: str) -> Dict:
    """``c`` for a number that charged the fee and the slippage only: it says so, instead of naming a
    plan for funding that was not followed."""
    return {**public(c), "model": 1, "funding": {"model": "not charged", "says": f"Funding: not charged. {why}"}}


def took_says(c: Dict) -> str:
    """How funding was charged on a run, and what each cost took over the whole of it."""
    u = c["charged_usd"]
    money = {k: f"${abs(u[k]):,.2f}" for k in ("fee", "slippage", "funding", "total")}
    at_open = f", stops at the {c['open_stop']['market']} open ${u['open_stop']:,.2f}" if u.get("open_stop") else ""
    return (f"{c['funding']['says']} Over the run: fee {money['fee']}, slippage {money['slippage']}, "
            f"funding {money['funding']} {'earned' if u['funding'] < 0 else 'paid'}{at_open}. Together {money['total']}"
            f"{' earned' if u['total'] < 0 else ''}.")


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
