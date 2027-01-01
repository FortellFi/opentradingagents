"""A practice run: the exact order the real account would place for a strategy's next
signal, every check that order goes through, and what is lost if its stop is hit -- WITHOUT
sending anything to the venue.

Paper (see ``paper.py``) answers "does this make money", measured over weeks. A practice run
answers a different, smaller question in seconds: *would the real account let its next order
through right now?* It never opens, closes, cancels, moves a stop, creates an approval, writes
a journal row that counts as a trade, or changes any limit, position, deployment, pause or
day-start baseline.

Two rules hold it to that:

* **It sends nothing.** The adapter is wrapped in :class:`ReadOnlyAdapter`, which forwards a
  named list of reads and raises on everything else, so a later change to the adapter cannot
  leak a write into a practice run.
* **It cannot drift from a real entry.** Size, the position conflict rules and the checks come
  from the very same engine code a live entry uses -- ``Trader._size``, ``Trader.entry_conflict``,
  ``Trader._setup_invalid``, ``risk.check``, the news gate and ``paper.check_ready`` -- never a
  copy. The only difference is the write-free ctx (``Trader.practice_ctx``) and the read-only
  adapter.

Every row shown is driven by a fact (ctx, the account, the order), never by "no matching
refusal text": with no order to run ``risk.check`` against, a tick that depended on an empty
refusal list would be a lie (for example "kill switch is off" while it is on).
"""
import math
import time
from typing import Dict, List, Optional, Tuple

from . import adapters, book_check, certs, costs as costs_mod, deployments, events, newsgate, paper, risk, secrets, signals, size_steps, spec, state


def _secret_values(tr, connection: Optional[str]) -> List[str]:
    """The stored key values for this connection, read off the adapter the run already built
    (no extra keychain prompt). Empty when the adapter is not built -- the caller then shows
    only the error's class, never raw venue text."""
    ad = getattr(tr, "_adapters", {}).get(connection)
    try:
        return [str(v) for v in (getattr(ad, "secret", None) or {}).values() if v]
    except Exception:  # noqa: BLE001
        return []


def clean_error(text, values: Optional[List[str]]) -> str:
    """Make venue or exception text safe to show: redact any stored key value, drop control
    characters, collapse whitespace and cap the length. A venue can echo a key in its error,
    so this runs on every string in a practice answer that comes from an exception or a venue."""
    red = secrets.redact(str(text), values or [])
    red = "".join(c for c in red if c == " " or (c >= " " and c != "\x7f"))
    return " ".join(red.split())[:300]


class PracticeUsage(ValueError):
    """The command was used in a way that cannot be answered (an unknown or ambiguous
    connection). The CLI maps it to exit 2 and the route to 400; it is never a verdict."""


#: Every adapter method a practice run is allowed to call -- exactly the reads the path actually
#: makes: ``_size`` reads price/balance/free_margin/max_notional/round_qty/market, the account
#: read uses balance/loss_room, and the setup check reads price. Nothing else (open, close,
#: cleanup, move_stop, a leverage or margin-mode call, an account link, a cancel) can be reached,
#: so no write can leak into a practice run even if the adapter grows new methods later.
ALLOWED_READS = frozenset({
    "price", "balance", "free_margin", "max_notional", "round_qty", "market", "loss_room",
    # the entry's liquidation check asks the venue too; without this read a practice run would
    # say "not checked" where the real entry is refused
    "liquidation_terms",
})


class PracticeWriteBlocked(RuntimeError):
    """Raised when a practice run reaches for anything that is not one of ``ALLOWED_READS``.
    A bug, not a user error: it means code on the practice path tried to change the venue. It is
    never turned into a verdict -- it is left to surface."""


class ReadOnlyAdapter:
    """A thin shield around a real adapter: it forwards the reads in ``ALLOWED_READS`` and
    raises :class:`PracticeWriteBlocked` for anything else, including every write and every
    attribute set. The engine sizes and checks through this, so a practice run can call the
    same code a live entry does and still be certain nothing is sent."""

    __slots__ = ("_inner",)

    def __init__(self, inner):
        object.__setattr__(self, "_inner", inner)

    def __getattr__(self, name):
        if name in ALLOWED_READS:
            return getattr(object.__getattribute__(self, "_inner"), name)
        raise PracticeWriteBlocked(
            f"a practice run tried to use the adapter's {name!r}, which is not an allowed read; "
            f"nothing is sent to the venue")

    def __setattr__(self, name, value):
        raise PracticeWriteBlocked(f"a practice run tried to set the adapter's {name!r}; nothing is changed")


# --------------------------------------------------------------------------- signal

def _recorded_entry(strategy: str, symbol: str) -> Optional[Dict]:
    """The strategy's last recorded entry signal for this market, from signals.jsonl (newest
    first). Read-only."""
    from .dashboard import signal_log
    want = symbol.upper()
    for row in signal_log(1000):
        if (row.get("strategy") == strategy and str(row.get("symbol", "")).upper() == want
                and row.get("action") in ("long", "short")):
            return row
    return None


def _current_signal(s: spec.Strategy, symbol: str, cfg: Dict,
                    candles: Optional[List[dict]]) -> Optional[Dict]:
    """The strategy's signal right now, if it is a trade direction (long or short). Computed
    with the same engine the live card uses, but with ``log=False`` so nothing is written to
    signals.jsonl. None when the current signal is flat/hold, or the prices cannot be read.

    ``created_ts`` is the signal's own bar close, NOT now -- so the age is honest and a signal
    that turned days ago reads "N days ago", not "just now"."""
    from .dashboard import _entry_for, _load_candles, evaluate, strategy_source
    try:
        if candles is None:
            source = strategy_source(s, cfg, _entry_for(s.name, symbol))
            candles = _load_candles(source, symbol, s.timeframe)
        item, _ = evaluate(s, symbol, candles, cfg, log=False)
    except Exception:  # noqa: BLE001 - an unreachable data source is not a venue write; fall back
        return None
    sig = item.get("signal") or {}
    if sig.get("action") not in ("long", "short"):
        return None
    bar_ts = sig.get("bar_ts") or item.get("price_ts")
    return {"action": sig["action"], "price": item["price"], "stop": sig.get("stop"),
            "target": sig.get("target"), "bar_ts": bar_ts,
            "reason": sig.get("reason") or "",
            # the bar close, in seconds, is when this signal turned; the age is measured from it
            "created_ts": int(bar_ts / 1000) if _finite(bar_ts) else None}


def _pick_signal(s: spec.Strategy, symbol: str, cfg: Dict,
                 candles: Optional[List[dict]]) -> Tuple[Optional[Dict], str]:
    """Which signal a practice run sizes: the current signal when it is a trade direction,
    else the last recorded entry for this market. Returns (normalized_signal, based_on) where
    based_on is "current", "recorded" or "" (none at all)."""
    cur = _current_signal(s, symbol, cfg, candles)
    if cur is not None:
        return cur, "current"
    rec = _recorded_entry(strategy=s.name, symbol=symbol)
    if rec is not None:
        return {"action": rec["action"], "price": rec.get("price"), "stop": rec.get("stop"),
                "target": rec.get("target"), "bar_ts": rec.get("bar_ts"),
                "reason": rec.get("reason") or "",
                "created_ts": int(rec.get("logged_at") or 0) or None}, "recorded"
    return None, ""


def _is_fresh(picked: Dict, based_on: str, tf_ms: int, now: float) -> bool:
    """True when the current signal turned on (about) the latest bar, so the engine would treat
    it as a NEW signal to act on now. A current signal whose bar closed several bars ago is a
    direction the strategy has held for a while: the engine would NOT open a new order for it."""
    if based_on != "current":
        return False
    created = picked.get("created_ts")
    if not _finite(created):
        return True
    window = max(2 * (tf_ms / 1000.0), 180.0)
    return (now - created) <= window


def _age_says(created_ts: Optional[int], now: float) -> str:
    if not created_ts:
        return "age unknown"
    secs = max(0.0, now - created_ts)
    if secs < 90:
        return "just now"
    mins = secs / 60
    if mins < 90:
        return f"{int(round(mins))} minutes ago"
    hours = mins / 60
    if hours < 36:
        return f"{int(round(hours))} hours ago"
    return f"{int(round(hours / 24))} days ago"


# --------------------------------------------------------------------------- checks

def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _matched(problems: List[str], *needles: str) -> Optional[str]:
    """The first entry-check refusal that contains any of ``needles`` (verbatim, in the
    engine's own words), or None. The ok of a row never depends on this match -- it depends on
    the fact behind the row -- so a missed match only moves a failed line to the catch-all, it
    can never turn a refusal into a pass."""
    for p in problems:
        if any(n in p for n in needles):
            return p
    return None


def _ck(cid: str, ok, says: str, fix: str = "", soft: bool = False) -> Dict:
    return {"id": cid, "ok": ok, "says": says, "fix": fix or None, "soft": soft}


def _plural(n, word: str) -> str:
    """"1 trade", "2 trades" -- never "1 trades"."""
    return f"{n} {word}" + ("" if n == 1 else "s")


def _paper_gap(pr: Dict) -> Dict:
    """What a paper run still lacks, from the same three facts as the page's "Ready to trade?"
    card: more days, more trades, or a result that is not yet profitable. Returns the shortfalls
    and a list of plain fragments ("needs 9 more days", "is down 0.4%, needs 0% or better")."""
    d, dn = pr.get("days"), pr.get("days_need")
    t, tn = pr.get("trades"), pr.get("trades_need")
    ret, pmin = pr.get("return_pct"), pr.get("profit_need")
    days_short = (dn - d) if isinstance(d, int) and isinstance(dn, int) and d < dn else 0
    trades_short = (tn - t) if isinstance(t, int) and isinstance(tn, int) and t < tn else 0
    losing = isinstance(ret, (int, float)) and isinstance(pmin, (int, float)) and ret < pmin
    bits: List[str] = []
    if days_short:
        bits.append(f"needs {_plural(days_short, 'more day')}")
    if trades_short:
        bits.append(f"needs {_plural(trades_short, 'more trade')}")
    if losing:
        pm = f"{pmin:g}"
        bits.append(f"is down {abs(ret):.1f}%, needs {pm}% or better" if ret < 0
                    else f"is only {ret:.1f}%, needs {pm}% or better")
    return {"days_short": days_short, "trades_short": trades_short, "losing": bool(losing), "bits": bits}


def _paper_why(pr: Dict) -> str:
    """The short reason a paper run is not ready, for the banner: "paper is losing" when the time
    and the count are met but the result is a loss, else "paper is not finished". A strategy that was
    never on paper, or whose track could not be read, says that instead."""
    if not pr.get("on_paper", True):
        return "it has not been on paper"
    if not pr.get("readable", True):
        return "paper could not be read"
    g = _paper_gap(pr)
    if g["losing"] and not g["days_short"] and not g["trades_short"]:
        return "paper is losing"
    return "paper is not finished"


def _suggested_risk(order: Dict, lim: Dict) -> Dict:
    """The risk at this stop that lifts a too-small order to the venue's smallest order, counting
    both the minimum notional and the lot step, so the number really clears it when applied."""
    mkt = order.get("market") or {}
    price, stop, lot = order.get("price"), order.get("stop"), mkt.get("lot")
    min_notional = mkt.get("min_notional")
    if not (_finite(price) and _finite(stop) and _finite(min_notional) and min_notional > 0 and price > 0):
        return {"risk_needed_usd": None, "min_notional": min_notional}
    dist = abs(price - stop)
    qty_needed = min_notional / price
    if _finite(lot) and lot > 0:                 # round the needed qty UP to a whole lot step
        qty_needed = max(qty_needed, lot)
        qty_needed = math.ceil(qty_needed / lot - 1e-9) * lot
    risk_needed = math.ceil(qty_needed * dist * 100) / 100   # round UP to cents, never short
    return {"risk_needed_usd": risk_needed, "min_notional": min_notional}


def _size_binding(order: Dict, strategy_risk: Dict, lim: Dict) -> Dict:
    """What actually held a too-small order's size down, named in plain words (never a raw
    setting name). The size is the smallest of four ceilings on this trade's risk: the strategy's
    own risk per trade, your per-trade risk limit, the free margin (position-size cap) and the
    strategy's leverage. The one that is smallest is the one to raise -- raising any other would
    change nothing. Returns ``risk_needed_usd`` and a ``fix`` sentence."""
    price, stop, bal = order.get("price"), order.get("stop"), order.get("balance")
    sg = _suggested_risk(order, lim)
    needed = sg["risk_needed_usd"]
    if not (_finite(price) and _finite(stop) and price > 0 and abs(price - stop) > 0):
        return {"risk_needed_usd": needed, "binding": None, "fix": "Pick a market with a smaller minimum."}
    dist = abs(price - stop)
    caps: Dict[str, float] = {}      # each ceiling expressed as dollars of risk at this stop
    pct = strategy_risk.get("risk_per_trade_pct")
    if _finite(bal) and _finite(pct):
        caps["strategy_risk"] = max(bal, 0.0) * float(pct) / 100.0
    if _finite(lim.get("max_risk_per_trade_usd")):
        caps["per_trade_limit"] = float(lim["max_risk_per_trade_usd"])
    cap_notional = order.get("size_cap_usd")
    if _finite(cap_notional):
        caps["margin"] = cap_notional / price * dist
    maxlev = strategy_risk.get("max_leverage")
    if _finite(maxlev) and _finite(bal):
        caps["leverage"] = max(bal, 0.0) * float(maxlev) / price * dist
    phrases = {
        "strategy_risk": "the strategy risks too little here for this market's smallest order. "
                         "Raise the strategy's risk per trade, or pick a market with a smaller minimum.",
        "per_trade_limit": "your per-trade risk limit is below this market's smallest order. "
                           "Raise your per-trade risk limit, or pick a market with a smaller minimum.",
        "margin": "there is not enough free margin for this market's smallest order. "
                  "Add margin, or pick a market with a smaller minimum.",
        "leverage": "the strategy's leverage caps the size below this market's smallest order. "
                    "Raise the strategy's leverage, or pick a market with a smaller minimum.",
    }
    if not caps:
        return {"risk_needed_usd": needed, "binding": None, "fix": "Pick a market with a smaller minimum."}
    binding = min(caps, key=lambda k: caps[k])
    pre = f"At this stop it needs about ${needed:,.2f} of risk; " if _finite(needed) else ""
    msg = pre + phrases[binding]
    if not pre:
        msg = msg[0].upper() + msg[1:]
    return {"risk_needed_usd": needed, "binding": binding, "fix": msg}


def _build_checks(order: Optional[Dict], ctx: Dict, cfg: Dict, problems: List[str],
                  bal, news_st: Optional[Dict], paper_ready: Optional[Dict],
                  setup_invalid: Optional[str], strategy_risk: Dict,
                  conflict: Optional[Tuple[str, str]] = None) -> List[Dict]:
    """One short line per check. Every row's ``ok`` comes from a fact (the account, ctx, the
    order), never from an empty refusal list; a matched ``risk.check`` line only supplies the
    wording of a row already known to have failed, and any line not mapped to a row still lands
    in the catch-all. Failed and warning rows are built first; the caller / the page lead with
    them and fold the passes."""
    lim = cfg["limits"]
    rows: List[Dict] = []
    claimed: List[str] = []

    def claim(*needles):
        p = _matched(problems, *needles)
        if p:
            claimed.append(p)
        return p

    # the account the keys can reach -- one row (a read proves the keys work; real trading
    # permission is only proven by a real order, which the not_tested line says plainly)
    if _finite(bal):
        rows.append(_ck("account", True, f"Account answers, ${bal:,.2f} (keys work for reading)"))
    else:
        rows.append(_ck("account", None, "The account did not answer, so its keys could not be checked",
                        "Reconnect this exchange in the dashboard, then try again."))

    # a position already on this market changes or blocks a NEW entry (Trader.entry_conflict)
    if conflict and conflict[0] in ("other", "same"):
        rows.append(_ck("held", False, conflict[1], "Nothing to fix here: the market is already held."))
    elif conflict and conflict[0] == "flip":
        rows.append(_ck("held", True, conflict[1]))

    # the kill switch -- from the fact in ctx, never from an empty refusal list
    if ctx.get("kill"):
        rows.append(_ck("kill_switch", False, claim("kill switch") or "The kill switch is on",
                        "Press Resume trading in the dashboard."))
    else:
        rows.append(_ck("kill_switch", True, "Kill switch is off"))

    # the total loss floor -- set? measurable? reached?
    floor = lim.get("max_total_loss_usd")
    if floor is None:
        rows.append(_ck("total_loss", False, claim("no total loss limit") or "No total loss limit is set",
                        "Choose a total loss limit before trading."))
    else:
        reached = claim("reached your limit of")
        loss = ctx.get("account_loss")
        if reached:
            rows.append(_ck("total_loss", False, reached))
        elif loss is None:
            # a real entry still places when the baseline is unknown, so this is a soft warning,
            # not a refusal and not a false tick
            rows.append(_ck("total_loss", None, "Total loss limit set, but this account's loss could not be measured",
                            "Re-measure the account in the dashboard.", soft=True))
        else:
            room = round(abs(floor) - loss, 2)
            rows.append(_ck("total_loss", True, f"Total loss limit set, ${room:,.2f} of ${abs(floor):,.2f} left"))

    # the venue's own loss room, only when the venue has one
    venue_bad = claim("the exchange closes this account")
    if venue_bad:
        rows.append(_ck("venue_loss", False, venue_bad))
    elif ctx.get("venue_loss_room") is not None:
        rows.append(_ck("venue_loss", True,
                        f"Venue loss room ${ctx['venue_loss_room']:,.2f}, more than this trade risks"))

    # order-dependent checks: only with a real order to size and run risk.check against
    if order is not None:
        notional = (order.get("qty") or 0) * (order.get("price") or 0)
        too_small = (order.get("qty") or 0) <= 0
        small = claim("minimum", "below the exchange")
        if small:
            b = _size_binding(order, strategy_risk, lim)
            rows.append(_ck("size", False, small, b.get("fix")))
        else:
            mn = (order.get("market") or {}).get("min_notional")
            rows.append(_ck("size", True, f"Size is above the minimum (${notional:,.2f}"
                            + (f", needs ${mn:,.2f})" if _finite(mn) else ")")))

        if setup_invalid:
            rows.append(_ck("setup", False, f"This signal is no longer valid at the price now: {setup_invalid}",
                            "The size above is an example at the same stop distance. Wait for a fresh signal."))

        # per-trade risk: leave the row out when the size rounded to nothing, so it is never a
        # misleading "within your limits ($0.00 ...)"
        if not too_small:
            rpt = claim("per trade")
            if rpt:
                rows.append(_ck("risk_per_trade", False, rpt))
            else:
                cap = lim.get("max_risk_per_trade_usd")
                cap_s = f"${float(cap):,.2f}" if _finite(cap) else "no limit"
                rows.append(_ck("risk_per_trade", True,
                                f"Within your limits (${order.get('risk_usd', 0):,.2f} of "
                                f"{cap_s} a trade)"))

        big = claim("position size")
        if big:
            rows.append(_ck("notional", False, big))

        openp = claim("positions are already open (your max is")
        if openp:
            rows.append(_ck("open_positions", False, openp))
        else:
            rows.append(_ck("open_positions", True, f"Room for one more position "
                            f"({ctx.get('open_positions', 0)} of {lim.get('max_open_positions')} open)"))

        for cid, needles in (("daily_loss", ("daily max",)),
                             ("orders_per_hour", ("orders per hour",)),
                             ("open_risk", ("max open risk", "open risk would be")),
                             ("same_side", ("on one side",)),
                             ("room", ("is left", "room left", "nothing is left"))):
            p = claim(*needles)
            if p:
                rows.append(_ck(cid, False, p))

        for p in list(problems):
            if p in claimed:
                continue
            if "pause" in p.lower():
                rows.append(_ck("pauses", False, p))
                claimed.append(p)

    # the news check, only when this strategy has one on the live step (a real entry is gated on it)
    if news_st is not None:
        if news_st.get("ok"):
            rows.append(_ck("news", True, "News check clear"))
        else:
            rows.append(_ck("news", False, news_st.get("says") or "News check needed",
                            "Record a news check before going live."))

    # paper readiness, always SOFT: a warning that never changes the verdict
    if paper_ready is not None:
        pr = paper_ready
        if not pr.get("on_paper", True):
            rows.append(_ck("paper", None, "Not on paper yet",
                            "Send it to paper first to learn whether it makes money.", soft=True))
        elif not pr.get("readable", True):
            rows.append(_ck("paper", None, "The paper track could not be read", soft=True))
        elif pr.get("ready"):
            rows.append(_ck("paper", True,
                            f"Paper run is ready ({_plural(pr.get('trades', 0) or 0, 'trade')}, "
                            f"{_plural(int(pr.get('days', 0) or 0), 'day')})"))
        else:
            # name what is really missing, from the same facts as the page's readiness card, so a
            # run that has met its days and trades but is losing does not read "not finished"
            g = _paper_gap(pr)
            says = ("Paper " + " and ".join(g["bits"])) if g["bits"] else "Paper run is not finished"
            fix = ("Wait until it makes money on paper before going live." if _paper_why(pr) == "paper is losing"
                   else "Let paper run longer before going live.")
            rows.append(_ck("paper", None, says, fix, soft=True))

    # anything from risk.check not mapped above still gets a failed row, never a silent pass
    for p in problems:
        if p not in claimed:
            rows.append(_ck("other", False, p))

    order_key = {False: 0, None: 1, True: 2}
    return sorted(rows, key=lambda r: order_key.get(r.get("ok"), 0))


def _verdict_from_rows(rows: List[Dict]) -> str:
    """The verdict follows the rows: any failed check means the order would be refused; an
    unknown on a check a real entry depends on (not a soft warning) means it could not be
    checked; otherwise the order would go through."""
    if any(r.get("ok") is False for r in rows):
        return "would be refused"
    if any(r.get("ok") is None and not r.get("soft") for r in rows):
        return "could not check"
    return "ready"


# --------------------------------------------------------------------------- run

NOT_TESTED = ("Not tested: whether the exchange accepts the order and its stop. "
              "Only a real order shows that.")


def run(strategy: str, symbol: str, connection: Optional[str], cfg: Dict, tr,
        candles: Optional[List[dict]] = None) -> Dict:
    """One practice run. Returns the object the CLI prints and the dashboard renders:
    ``verdict`` (ready | would be refused | could not check), ``says``, ``order``,
    ``if_stopped``, ``fees``, ``checks``, ``signal``, ``not_tested`` and ``next``.

    Any error that is not a write-block (an AdapterError, a TradeError, a KeyError, a bad
    number) is a finished run with verdict "could not check", never a crash: the CLI exits 0
    and the route answers 200. Nothing here writes state or reaches the venue as anything but a
    read."""
    symbol = symbol.upper()
    out = {"strategy": strategy, "symbol": symbol, "connection": connection,
           "not_tested": NOT_TESTED, "order": None, "if_stopped": None, "fees": None,
           "signal": None, "checks": []}

    tr._refresh_config()   # size and check against the limits on disk now, as a live entry does
    cfg = tr.cfg

    s = spec.get(strategy)   # raises SpecError for an unknown name -> usage error upstream
    if s.is_universe:
        return _finish({**out, "verdict": "could not check",
                "says": "Practice runs are not available for ranking strategies yet.",
                "next": "Backtest it with --symbols to see how it ranks markets."})

    conns = tr.connections()
    if connection is None:
        if len(conns) == 1:
            connection = next(iter(conns))
        elif not conns:
            return _finish({**out, "verdict": "could not check",
                    "says": "No exchange is connected, so there is no account to check against.",
                    "next": "Connect an exchange in the dashboard, then run this again."})
        else:
            raise PracticeUsage(f"several connections are set up ({', '.join(conns)}); choose one "
                                f"with --connection NAME")
    elif connection not in conns:
        raise PracticeUsage(f"{connection!r} is not connected"
                            + (f" (connected: {', '.join(conns)})" if conns else ""))
    out["connection"] = connection

    try:
        ro = ReadOnlyAdapter(tr.adapter(connection))
    except Exception as e:  # noqa: BLE001 - never echo the raw error: it can carry a key
        return _finish({**out, "verdict": "could not check",
                "says": f"Could not open the {connection} connection ({type(e).__name__}).",
                "next": "Reconnect it in the dashboard."})

    bal = tr.account_state(connection, ad=ro).get("equity")
    news_st = newsgate.status(s.news_check, strategy, symbol, "live") if s.news_check else None
    paper_ready = _paper_readiness(strategy, symbol, cfg)
    out["paper"] = _paper_summary(paper_ready)

    # the ctx risk.check reads, built WITHOUT the live path's side effects (practice_ctx)
    try:
        ctx = tr.practice_ctx(connection, ro)
    except PracticeWriteBlocked:
        raise
    except Exception as e:  # noqa: BLE001 - a finished run, not a crash
        return _could_not_check(out, tr, connection, e, "the account could not be read")

    tf_ms = _timeframe_ms(s.timeframe)
    now = time.time()
    picked, based_on = _pick_signal(s, symbol, cfg, candles)
    if picked is None:
        checks = _build_checks(None, ctx, cfg, [], bal, news_st, paper_ready, None, s.risk)
        return _finish({**out, "verdict": "could not check",
                "says": f"No entry signal is recorded for {strategy} on {symbol} yet, so there is no "
                        f"order to check. The account checks still ran.",
                "checks": checks,
                "next": "Let the strategy watch this market until it signals, then run this again."})
    fresh = _is_fresh(picked, based_on, tf_ms, now)

    # long-only, exactly as the engine treats it (handle_signal / _place): a short this strategy
    # may not take places nothing, so the next order would not go through.
    if picked["action"] == "short" and not s.risk.get("allow_short", True):
        checks = _build_checks(None, ctx, cfg, [], bal, news_st, paper_ready, None, s.risk)
        checks.insert(0, _ck("allow_short", False,
                             "This strategy only buys, and the signal now is to sell short, "
                             "so it would place nothing", "Nothing to fix: the strategy is long-only."))
        return _finish({**out, "verdict": "would be refused",
                "says": "The current signal is short, and this strategy does not trade short, so the "
                        "next order would not go through.",
                "signal": _signal_out(picked, based_on, now, fresh), "checks": checks,
                "next": "Nothing was sent. The strategy only takes long entries."})

    # a position already on this market, using the engine's own words (Trader.entry_conflict)
    kind, cmsg = tr.entry_conflict(connection, symbol, strategy, picked["action"])
    if kind in ("other", "same"):
        checks = _build_checks(None, ctx, cfg, [], bal, news_st, paper_ready, None, s.risk, conflict=(kind, cmsg))
        says = (f"{cmsg}, so the next order would not go through." if kind == "other"
                else "You already hold this side, so this signal would place nothing new.")
        return _finish({**out, "verdict": "would be refused", "says": says,
                "signal": _signal_out(picked, based_on, now, fresh), "checks": checks,
                "next": "Nothing was sent."})

    v1 = signals.make(s.name, s.version, symbol, tf_ms, s.timeframe,
                      int(picked["bar_ts"]), picked["action"], float(picked["price"]),
                      picked.get("stop"), picked.get("target"), picked.get("reason") or "practice")
    events.carry(v1, s)   # this version's own event pause, when it opts in

    # the SAME sizing the engine hands to open(), through the read-only adapter
    try:
        order = tr._size(v1, {"connection": connection}, s.risk, ad=ro)
        tr._cap_qty(order, order["qty"])   # the signal-time qty is its own ceiling: a no-op here
        setup_invalid = tr._setup_invalid(v1, ro.price(symbol))
    except adapters.AdapterError as e:
        return _could_not_check(out, tr, connection, e, f"The venue could not be read for {symbol}",
                                signal=_signal_out(picked, based_on, now, fresh))
    except PracticeWriteBlocked:
        raise
    except Exception as e:  # noqa: BLE001 - a finished run (a bad number, a config error), not a crash
        return _could_not_check(out, tr, connection, e, f"The order for {symbol} could not be sized",
                                signal=_signal_out(picked, based_on, now, fresh))

    problems = risk.check(order, ctx, cfg)
    checks = _build_checks(order, ctx, cfg, problems, bal, news_st, paper_ready, setup_invalid, s.risk,
                           conflict=(kind, cmsg) if kind == "flip" else None)
    book_row = _book_row(ro, symbol, order)   # None while the book check is off: nothing is read
    if book_row is not None:
        # the rows keep _build_checks' order: failed, then unknown, then passed
        rank = {False: 0, None: 1, True: 2}
        checks = sorted(checks + [book_row], key=lambda r: rank.get(r.get("ok"), 0))
    verdict = _verdict_from_rows(checks)

    out["order"] = _order_out(order, v1)
    out["if_stopped"] = _if_stopped(order, bal)
    out["fees"] = _fees(cfg, strategy, symbol, order)
    out["signal"] = _signal_out(picked, based_on, now, fresh)
    out["checks"] = checks
    out["verdict"] = verdict
    out["says"] = _says(verdict, paper_ready, based_on, now, picked, setup_invalid, fresh)
    out["next"] = _next(verdict, paper_ready)
    return _finish(out)


def _book_row(ro, symbol: str, order: Dict) -> Optional[Dict]:
    """The book check as a real entry would meet it now (book_check.py): one read of the public
    book, nothing sent. None while the check is off."""
    rule = book_check.load()["rule"]
    if rule["mode"] == "off":
        return None
    # which book the orders fill against comes from the adapter's class (no network, no keys, no
    # adapter call): the read goes to the public book, never through the adapter
    cls = type(object.__getattribute__(ro, "_inner")) if isinstance(ro, ReadOnlyAdapter) else type(ro)
    j = book_check.judge(book_check.look(cls, symbol, rule), order)
    says = j["says"] or "the order book check had nothing to say"
    says = says[0].upper() + says[1:]
    if j["action"] == "refuse":
        return _ck("book", False, says, "Wait for a fuller book or a smaller size, or set the book check to watch "
                                        "on the dashboard page.")
    if j["action"] in ("note", "none"):
        return _ck("book", None, says, soft=True)
    return _ck("book", True, says)


def _could_not_check(out: Dict, tr, connection: Optional[str], err, lead: str,
                     signal: Optional[Dict] = None) -> Dict:
    """A finished run that could not reach a verdict, with the error text redacted (a venue can
    echo a key). Shows only the error's class when the stored values cannot be read."""
    values = _secret_values(tr, connection)
    bad = certs.problem(err) if isinstance(err, BaseException) else None
    # the words for a certificate are this app's own and hold nothing from the venue
    detail = certs.say(err, key=True) if bad else clean_error(err, values) if values else type(err).__name__
    res = {**out, "verdict": "could not check", "says": f"{lead}: {detail}",
           "next": "Try again in a moment."}
    if signal is not None:
        res["signal"] = signal
    return _finish(res)


def _paper_summary(paper_ready: Optional[Dict]) -> Dict:
    """The three-step strip's paper line: whether this strategy is on paper at all, whether its
    track could be read, and how far its forward test has run."""
    pr = paper_ready or {}
    return {"on_paper": pr.get("on_paper", True), "readable": pr.get("readable", True),
            "ready": bool(pr.get("ready")),
            "days": pr.get("days"), "days_need": pr.get("days_need"),
            "trades": pr.get("trades"), "trades_need": pr.get("trades_need"),
            "return_pct": pr.get("return_pct"), "profit_need": pr.get("profit_need"),
            "says": pr.get("says")}


def _paper_readiness(strategy: str, symbol: str, cfg: Dict) -> Dict:
    """Paper readiness, through the same ``paper.check_ready`` that going live uses. Whether the
    strategy is on paper is read from the deployments (the record of what is watched), so a data
    source being down is told apart from never having been sent to paper:

    * not on paper            -> ``on_paper: False`` (the strip shows paper as not started)
    * on paper, track unread  -> ``readable: False`` (a data source is down)
    * on paper, readable      -> the full ``check_ready`` result
    """
    on_paper = any(d.get("mode") == "paper" for d in deployments.for_strategy(strategy, symbol))
    if not on_paper:
        return {"on_paper": False, "readable": True, "ready": False, "says": "Not on paper yet."}
    try:
        return {"on_paper": True, "readable": True, **paper.check_ready(strategy, symbol, cfg, anyway=True)}
    except Exception:  # noqa: BLE001 - on paper, but the track cannot be read right now
        return {"on_paper": True, "readable": False, "ready": False,
                "says": "The paper track could not be read."}


def _timeframe_ms(tf: str) -> int:
    from . import data
    return data.timeframe_ms(tf)


def _shown_qty(order: Dict) -> float:
    """What the order line shows: the real qty when it would place, else the qty it WANTED
    before the venue's minimum rounded it to nothing (so a refused order is not shown as 0)."""
    qty = order.get("qty") or 0
    return qty if qty > 0 else (order.get("wanted_qty") or 0)


def _order_out(order: Dict, v1: Dict) -> Dict:
    qty = order.get("qty") or 0
    shown = _shown_qty(order)
    price = order.get("price") or 0
    return {"side": order["side"], "symbol": order["symbol"], "qty": qty,
            "wanted_qty": order.get("wanted_qty"), "would_place": qty > 0, "shown_qty": shown,
            "price": order["price"], "stop": order.get("stop"), "target": order.get("target"),
            "leverage": order.get("leverage"), "margin_mode": order.get("margin_mode"),
            "risk_usd": order.get("risk_usd"), "notional_usd": round(shown * price, 2),
            **({"min_order_usd": (order.get("market") or {}).get("min_notional")}
               if _finite((order.get("market") or {}).get("min_notional")) else {}),
            **size_steps.kept(order)}


def _if_stopped(order: Dict, bal) -> Dict:
    """What is lost if the stop is hit -- for the size it WOULD place, or, when the order is too
    small to place, for the size it wanted, so the number is never a meaningless $0.00."""
    price, stop = order.get("price"), order.get("stop")
    shown = _shown_qty(order)
    dist = abs(price - stop) if (_finite(price) and _finite(stop)) else 0.0
    loss = round(dist * shown, 2) if (dist and shown) else None
    pct = round(loss / bal * 100, 2) if (_finite(loss) and _finite(bal) and bal) else None
    return {"loss_usd": loss, "pct_of_account": pct}


def _fees(cfg: Dict, strategy: str, symbol: str, order: Dict) -> Dict:
    """The round-trip cost (in and out), since a trade pays both legs -- fee plus slippage on
    each side."""
    c = costs_mod.charge(cfg, strategy, symbol)
    notional = _shown_qty(order) * (order.get("price") or 0)
    bps = (c.get("fee_bps") or 0) + (c.get("slippage_bps") or 0)
    round_trip = round(notional * bps / 10_000 * 2, 2) if notional else None
    return {"fee_bps": c.get("fee_bps"), "slippage_bps": c.get("slippage_bps"),
            "venue": c.get("venue"), "assumed": bool(c.get("assumed")), "round_trip_usd": round_trip}


def _signal_out(picked: Dict, based_on: str, now: float, fresh: bool) -> Dict:
    return {"side": picked["action"], "at": picked.get("price"),
            "age": _age_says(picked.get("created_ts"), now), "based_on": based_on, "fresh": bool(fresh)}


def _says(verdict: str, paper_ready: Optional[Dict], based_on: str, now: float,
          picked: Dict, setup_invalid: Optional[str], fresh: bool) -> str:
    age = _age_says(picked.get("created_ts"), now)
    side = picked.get("action")
    if based_on == "current" and fresh:
        where = f"Based on the current {side} signal, {age}."
    elif based_on == "current":
        where = (f"The {side} signal turned on {age}. Your agent only enters when a signal is new, "
                 f"so nothing would be placed until the next one.")
    else:
        where = f"The last recorded {side} entry signal was {age}; the strategy has been {side} since then."
    if verdict == "would be refused":
        if setup_invalid:
            return (f"This signal is no longer valid at the price now ({setup_invalid}), so the next "
                    f"order would not go through. {where}")
        return f"The next order would be refused. {where}"
    if paper_ready is not None and not paper_ready.get("ready"):
        g = _paper_gap(paper_ready)
        why = _paper_why(paper_ready)
        detail = (" (" + ", ".join(g["bits"]) + ")") if g["bits"] else ""
        return (f"The next order would go through, but {why}{detail}, so it is not yet "
                f"known whether it makes money. {where}")
    return f"The next order would go through. {where}"


def _next(verdict: str, paper_ready: Optional[Dict]) -> str:
    if verdict != "ready":
        return "Fix what is refused above, then run this again. Nothing was sent."
    if paper_ready is not None and not paper_ready.get("ready"):
        return "Let paper finish first. Going live is your decision; a practice run is not permission to go live."
    return "Going live is your decision; a practice run is not permission to go live."


def _signal_line(sig: Optional[Dict]) -> Optional[str]:
    """The one small line under the banner: which signal this run read, and how old it is. None
    when there is no signal (no order to check)."""
    if not sig:
        return None
    side, age = sig.get("side"), sig.get("age")
    if sig.get("based_on") == "current" and sig.get("fresh"):
        return f"Based on the current {side} signal, {age}."
    if sig.get("based_on") == "current":
        return f"The {side} signal turned on {age}. Your agent only enters when a signal is new."
    return f"The last recorded {side} entry signal was {age}; it has been {side} since then."


def _banner(out: Dict) -> Dict:
    """The one-line answer that leads every result, in the same shape in each state: green when the
    order would go through and paper is ready; amber when it would go through but paper is not ready,
    or when it would be refused; grey when there is no order, or the run could not reach a verdict."""
    v = out.get("verdict")
    paper = out.get("paper") or {}
    if v == "would be refused":
        return {"tone": "warn", "text": "This trade would be refused"}
    if v == "ready":
        # an old signal opens nothing now, so the answer is about an order like it, not this one
        sig = out.get("signal") or {}
        lead = "This trade" if sig.get("fresh") else "A trade like this"
        if paper.get("ready"):
            return {"tone": "ok", "text": f"{lead} would go through"}
        return {"tone": "warn", "text": f"{lead} would go through, but {_paper_why(paper)}"}
    # could not check: tell a missing signal apart from a run that failed to reach a verdict
    if out.get("order") is None and out.get("signal") is None and out.get("checks"):
        return {"tone": "muted", "text": "No signal yet, so there is no order to check"}
    return {"tone": "muted", "text": "Could not check", "reason": out.get("says")}


def _finish(out: Dict) -> Dict:
    """Add the banner and the signal line to any finished result, so every return path leads with
    the same one-line answer."""
    out["signal_line"] = _signal_line(out.get("signal"))
    out["banner"] = _banner(out)
    return out
