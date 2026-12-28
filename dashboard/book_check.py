"""The book check: one fresh look at the order book just before a new entry is sent.

It protects fills; it is not a trading signal. On a thin market (some perps trade a few thousand
dollars a day) a market order can pay far more than the spread a backtest assumes. Just before an
entry goes out, one read of the book the order fills against (``orderbook.py``) gives:

* the spread now, against a fixed limit, and against that market's usual spread once there are
  ``USUAL_MIN_SNAPSHOTS`` recorded snapshots of it (``book_record``): history only tightens;
* the average price THIS order's size would pay walking the book, against the middle price: the
  expected cost of filling, in dollars, compared both with the order (bps) and with the trade's
  own risk (a fill that costs a tenth of the stop distance matters more than any bps figure);
* how many dollars rest within ``depth_band_bps`` of the middle on the side the order takes.

One setting of the user's, three modes:

* ``off`` (the default for everyone): nothing is read and nothing is added; orders and requests
  are exactly what they were before this existed.
* ``watch``: never holds an entry back; it records what it would have done, on the entry's
  journal row, beside the cost the fill really had.
* ``block``: refuses the entry when the cost of filling is over the limit, the spread is far over
  the usual one, or the book is too thin for the order. The refusal is one plain sentence with
  numbers in dollars and is journalled as an ordinary refusal, so the wait command, alerts and
  What if see it the way they see any other.

Who may change it: moving toward stricter is free (an agent on the command line may do it);
loosening (block to watch or off, a higher cost limit, allowing entries on an unreadable book) is
the user's own step, made on the dashboard page, like loosening a hard limit.

What it never does: it never reads or delays an exit, a stop, a target or a close. The look is
taken before the engine's lock (``Trader.handle_signal`` and ``Trader.decide``), so a slow read
never holds an exit waiting. A venue without a book says "no order book for this venue" and
nothing changes. Backtests cannot replay it: past books are not known for most markets, so a
backtest never pretends to apply it (``BACKTEST_NOTE``).

When the book cannot be read (time limit, rate limit, a stale or crossed book): watch notes it and
the entry goes ahead; block refuses by default (``unreadable: refuse``), the same fail-closed rule
as every other entry check. That has a cost, said plainly: while the venue's public data is down or
rate-limited, block stops new entries on that venue (exits are untouched). ``unreadable: allow``
lets them through unchecked instead, and is a loosening.

A refused entry is not retried and not looked at again: one look, refused, and said so. (A second
look after a wait would have to be a whole fresh decision, the mode, the switches, the limits and
any newer signal read again, for little gain; so there is none.)

Stored in ``book_check.json`` in the app home. No file = the default (off). A file that cannot be
read = block with the default limits, and it says so: a rule that cannot be read never lets an
entry through unchecked.
"""
import json
import math
import statistics
import time
from typing import Dict, List, Optional

from . import orderbook, state

FILE = "book_check.json"
MODES = ("off", "watch", "block")
UNREADABLE = ("refuse", "allow")
USER_SOURCE = "dashboard"
PAGE_ONLY = "that is the user's own step: they do it on the dashboard page (Your profile)"
JOURNAL_SET = "book_check_set"
#: In every refusal, so What if and the wait command can tell these refusals from others.
PHRASE = "order book check"
#: The look is taken before the order is ready; one older than this when it is ready is not used.
MAX_AGE_S = 10.0
#: Recorded snapshots of a market needed before its usual spread counts beside the fixed limit, and
#: how far back they are taken from. 24 is one day of hourly snapshots.
USUAL_MIN_SNAPSHOTS = 24
USUAL_DAYS = 14
#: A spread this narrow is never called wide, whatever its usual width: a book quoting 0.2 bps
#: that widens to 0.8 bps is not a reason to refuse a trade.
SPREAD_FLOOR_BPS = 5.0
#: How long the read before an entry may wait for room in the venue's shared request budget, on
#: top of the read's own time limit. At a candle close every watched market reads its candles in
#: the same second; the entry read goes first for the next token (and a little of the budget is
#: kept for it while the check is on), so six entries at one close each get a read within this.
#: Budget room is our own doing, never a venue outage: only when it is not found in this time is
#: the book "cannot be read", and the unreadable choice applies.
BUDGET_WAIT_S = 10.0
#: A book whose middle is further than this from the price the order was sized on is not taken as
#: this order's market (or one of the two reads is wrong): it is treated as a book that cannot be
#: read. 3% is wider than any spread or out-of-hours band seen on a working book, and far narrower
#: than the gap between two different markets.
PRICE_GAP_MAX = 0.03
BACKTEST_NOTE = ("The book check is not applied in backtests: past order books are not known for these "
                 "markets, so a backtest cannot say what it would have refused.")

DEFAULT = {"mode": "off", "max_cost_bps": 20.0, "max_cost_share_of_risk": 0.10, "max_cost_usd": None,
           "spread_multiple": 3.0, "max_spread_bps": 50.0, "depth_band_bps": 50,
           "min_depth_multiple": 3.0, "unreadable": "refuse", "timeout_s": 2.0}

#: Each limit: (lowest, highest, which way is stricter, why the default is what it is).
LIMITS = {
    "max_cost_bps": (1.0, 500.0, "lower",
                     "20 bps is four times the 5 bps of slippage a backtest charges on most venues; a "
                     "fill that costs more takes away the edge the tests measured"),
    "max_cost_share_of_risk": (0.01, 1.0, "lower",
                               "a fill that costs a tenth of the stop distance makes the trade 10% "
                               "worse than planned at any size, so 0.10"),
    "max_cost_usd": (0.01, 100_000.0, "lower",
                     "off by default: the two limits above already grow and shrink with the order"),
    "spread_multiple": (1.5, 20.0, "lower",
                        "three times its usual width is a book that has stepped back (news, a closed "
                        "market), not normal noise"),
    "max_spread_bps": (1.0, 1000.0, "lower",
                       "never over this, whatever is usual for the market; 50 bps (0.5%) is many times "
                       "what a working book shows, so only a broken or empty one passes it"),
    "depth_band_bps": (10, 200, "lower",
                       "dollars within 0.5% of the middle are what a market order really reaches"),
    "min_depth_multiple": (1.0, 50.0, "higher",
                           "at least three times the order should rest within the band, so the order "
                           "takes at most a third of what is close"),
    "timeout_s": (0.5, 5.0, None,
                  "a read took about half a second in tests; 2 s leaves room and keeps the entry inside "
                  "its window"),
}
REASONS = {**{k: v[3] for k, v in LIMITS.items()},
           "mode": "off for everyone until you choose: watch first shows what it would do",
           "unreadable": ("refuse, as every other entry check fails closed; while the venue's data is "
                          "down or rate-limited this stops new entries there (exits are never touched)")}
BANDS = orderbook.BANDS_BPS


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate(rule) -> Dict:
    """A full rule from ``rule`` (missing keys take the defaults). Raises ValueError with the next
    step on anything wrong; nothing is written then."""
    if not isinstance(rule, dict):
        raise ValueError("the book check is a set of named values, e.g. mode and max_cost_bps")
    unknown = set(rule) - set(DEFAULT) - {"set_by", "set_at"}
    if unknown:
        raise ValueError(f"the book check has no {', '.join(sorted(unknown))}; it has {', '.join(DEFAULT)}")
    out = dict(DEFAULT)
    out.update({k: v for k, v in rule.items() if k in DEFAULT})
    if out["mode"] not in MODES:
        raise ValueError(f"mode is one of {', '.join(MODES)}")
    if out["unreadable"] not in UNREADABLE:
        raise ValueError(f"unreadable is one of {', '.join(UNREADABLE)}")
    for k, (lo, hi, _way, _why) in LIMITS.items():
        v = out[k]
        if k == "max_cost_usd" and v is None:
            continue
        if not _num(v) or not lo <= float(v) <= hi:
            raise ValueError(f"{k} must be a number from {lo:g} to {hi:g}")
        out[k] = float(v)
    if int(out["depth_band_bps"]) not in BANDS or out["depth_band_bps"] != int(out["depth_band_bps"]):
        raise ValueError(f"depth_band_bps is one of {', '.join(str(b) for b in BANDS)}")
    out["depth_band_bps"] = int(out["depth_band_bps"])
    return out


def loosening_reason(old: Dict, new: Dict) -> Optional[str]:
    """None when ``new`` is as strict as ``old`` or stricter everywhere; else one plain sentence."""
    if MODES.index(new["mode"]) < MODES.index(old["mode"]):
        return f"moving the book check from {old['mode']} to {new['mode']} loosens it"
    if old["unreadable"] == "refuse" and new["unreadable"] == "allow":
        return "letting entries through when the book cannot be read loosens the book check"
    for k, (_lo, _hi, way, _why) in LIMITS.items():
        a, b = old[k], new[k]
        if way is None or a == b:
            continue
        if k == "max_cost_usd":
            if b is None and a is not None:
                return "removing your fixed cost limit loosens the book check"
            if a is None or b is None:
                continue
        if (way == "lower" and b > a) or (way == "higher" and b < a):
            return f"{k} from {a:g} to {b:g} loosens the book check"
    return None


def describe(rule: Dict) -> str:
    if rule["mode"] == "off":
        return "Off: no order book is read before an entry."
    word = {"watch": "Watch: never holds an entry back, it records what it would do.",
            "block": "Block: refuses an entry the book cannot fill well."}[rule["mode"]]
    cap = (f"{rule['max_cost_bps']:g} bps of the order or {rule['max_cost_share_of_risk'] * 100:g}% of what the "
           f"trade risks, whichever is smaller" + (f", and never over ${rule['max_cost_usd']:,.2f}"
                                                   if rule["max_cost_usd"] is not None else ""))
    return (f"{word} Cost of filling at most {cap}; spread at most {rule['spread_multiple']:g} times its usual width "
            f"once enough snapshots are recorded, and never over {rule['max_spread_bps']:g} bps; at least "
            f"{rule['min_depth_multiple']:g} times the order within {rule['depth_band_bps'] / 100:g}% of the middle."
            + (f" If the book cannot be read: {'refuse' if rule['unreadable'] == 'refuse' else 'let it through'}."
               if rule["mode"] == "block" else ""))


# ---------------------------------------------------------------- storage

def load() -> Dict:
    """The rule in force: {"rule", "is_default", "set_by", "set_at", "problem"}. Never raises."""
    ld = _load()
    _keep_room(ld)
    return ld


def _load() -> Dict:
    p = state.home() / FILE
    base = {"rule": validate(DEFAULT), "is_default": True, "set_by": None, "set_at": None, "problem": None}
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text())
        rule = validate(raw)
    except Exception as e:  # noqa: BLE001 - a bad file never lets an entry through unchecked
        return {**base, "rule": validate({"mode": "block"}), "is_default": False,
                "problem": (f"{FILE} could not be read ({str(e)[:200]}), so block with the default limits is used; "
                            f"set the book check again on the dashboard page")}
    return {"rule": rule, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def _keep_room(ld: Dict) -> None:
    """While the check is on, keep a little of each venue's request budget for the read before an
    entry (orderbook.set_entry_reserve); off keeps none, so candle reads are what they were."""
    orderbook.set_entry_reserve(ld["rule"]["mode"] != "off")


def status(loaded: Optional[Dict] = None) -> Dict:
    ld = loaded or load()
    rule = ld["rule"]
    says = describe(rule)
    if ld["is_default"]:
        says += " This is the default, not yet chosen by you."
    return {**rule, "is_default": ld["is_default"],
            "chosen_by_you": (not ld["is_default"]) and ld.get("set_by") == USER_SOURCE,
            "set_by": ld.get("set_by"), "set_at": ld.get("set_at"), "problem": ld.get("problem"),
            "says": says, "why": REASONS, "backtest": BACKTEST_NOTE,
            "applies_to": ("New entries only, just before they are sent: automatic entries, approvals when you "
                           "approve them, and the practice run. Never an exit, a stop, a target or a close."),
            "costs": ("One order book read per new entry while watch or block is on, plus the venue's "
                      "trading hours once per market per open or close. Off makes no request."),
            "choices": {"modes": list(MODES), "unreadable": list(UNREADABLE),
                        "limits": {k: [v[0], v[1]] for k, v in LIMITS.items()}, "bands_bps": list(BANDS),
                        "defaults": DEFAULT}}


def page_only_reason(change: Dict, old: Optional[Dict] = None) -> Optional[str]:
    """Why ``change`` is the user's own step on the page, or None when anyone may make it. Raises
    ValueError on a value that is not allowed at all. ``old``: the setting it is compared with
    (``load``), read now when not given."""
    old = old or load()
    if old["problem"]:
        return (f"the book check in force cannot be read, so a stricter one cannot be told from a looser one; "
                f"{PAGE_ONLY}")
    why = loosening_reason(old["rule"], validate({**old["rule"], **change}))
    return f"{why}; {PAGE_ONLY}" if why else None


def set_rule(change: Dict, source: str, page: bool = False) -> Dict:
    """Change some values. ``page`` is the user on the dashboard page: only then may it loosen.
    Raises ValueError with the next step; writes nothing on a refusal. Read, judged and written as
    one step, so of two changes at once neither is lost and none is judged by an older setting. An
    entry never waits for it: ``load`` takes no lock. Journalled as ``book_check_set``."""
    if not isinstance(change, dict) or not change:
        raise ValueError("say what to change, e.g. mode watch or max_cost_bps 15")
    from . import trader   # late: trader imports this module
    with state.exclusive(FILE):
        old = load()
        rule = validate({**old["rule"], **change})
        why = None if page else page_only_reason(change, old)
        if why:
            raise ValueError(why)
        state.write_json(FILE, {**rule, "set_by": source, "set_at": int(time.time())})
        trader._journal("book_check_set", old=old["rule"], new=rule, says=describe(rule), source=source)
    return status()


def history(limit: int = 50) -> List[Dict]:
    """The changes made to the book check, newest last, from the trade journal."""
    from .trader import _journal_rows
    rows, _ = _journal_rows()
    return [{k: r.get(k) for k in ("at", "source", "old", "new", "says")}
            for r in rows if r.get("event") == JOURNAL_SET][-limit:]


# ---------------------------------------------------------------- the look and the decision

def _usd(x: Optional[float]) -> str:
    if x is None:
        return "an unknown amount"
    if 0 < abs(x) < 0.01:
        return "under $0.01"
    return f"${x:,.2f}"


def _order_usd(x: float) -> str:
    return f"${x:,.0f}" if abs(x) >= 100 else f"${x:,.2f}".replace(".00", "")


def look(ad, symbol: str, rule: Optional[Dict] = None) -> Optional[Dict]:
    """One read of the book ``ad``'s orders for ``symbol`` fill against. Takes no lock and must be
    called without the engine's lock held. None when the check is off (nothing read)."""
    rule = rule or load()["rule"]
    if rule["mode"] == "off":
        return None
    out = {"rule": rule, "symbol": symbol, "at": time.monotonic(), "src": None,
           "book": None, "error": None}
    src = orderbook.for_adapter(ad, symbol)
    if src is None:
        return out
    out["src"] = src
    try:
        bk = orderbook.read(src[0], src[1], timeout_s=rule["timeout_s"], priority=True,
                            budget_wait_s=BUDGET_WAIT_S)
        if bk.get("stale"):
            out["error"] = f"the book looks stale: {bk.get('stale_why')}"
        else:
            out["book"] = bk
    except orderbook.BookUnreadable as e:
        out["error"] = str(e)
    out["at"] = time.monotonic()
    return out


def usual_spread(source: str, market: str, session: Optional[str]) -> Optional[Dict]:
    """The median recorded spread of this market over ``USUAL_DAYS``, in the same kind of session
    (in hours or out of them), with how many snapshots it comes from; None with too few."""
    try:
        from . import book_record
        since = int(time.time() * 1000) - USUAL_DAYS * 86_400_000
        rows = book_record.history(source, market, start_ms=since)["rows"]
    except Exception:  # noqa: BLE001 - no history means the fixed limit
        return None
    closed = session == "closed"
    vals = [r["spread_bps"] for r in rows if _num(r.get("spread_bps"))
            and ((r.get("session") == "closed") == closed)]
    if len(vals) < USUAL_MIN_SNAPSHOTS:
        return None
    return {"bps": round(statistics.median(vals), 3), "from": len(vals), "days": USUAL_DAYS}


def judge(lk: Optional[Dict], order: Dict) -> Dict:
    """What the check does with this look for this order: {"action", "says", "detail"}.

    ``action``: "none" (off, or no book for this venue: change nothing), "pass", "note" (watch, or
    an unreadable book let through) or "refuse" (block)."""
    if lk is None:
        return {"action": "none", "says": None, "detail": None}
    rule = lk["rule"]
    if lk["src"] is None:
        return {"action": "none", "says": "no order book for this venue; the book check changes nothing here",
                "detail": None}
    source, market = lk["src"]
    side = order.get("side")
    qty = float(order.get("qty") or 0.0)
    detail = {"mode": rule["mode"], "source": source, "market": market}
    age = time.monotonic() - lk["at"]
    err = lk["error"]
    if err is None and age > MAX_AGE_S:
        err = f"the book read was {age:.0f} s old by the time the order was ready"
    if err is not None:
        detail.update({"unreadable": err})
        if rule["mode"] == "block" and rule["unreadable"] == "refuse":
            says = (f"the {PHRASE} refused this entry: the order book for {market} could not be read ({err}), "
                    f"and your book check refuses an entry when it cannot read the book")
            return {"action": "refuse", "says": says, "detail": {**detail, "says": says, "would": "refuse"}}
        says = f"the order book for {market} could not be read ({err}), so this entry was not checked"
        return {"action": "note", "says": says, "detail": {**detail, "says": says, "would": "pass"}}
    bk = lk["book"]
    market = bk.get("market") or market
    detail["market"] = market
    ref = orderbook.mid(bk) or ((bk.get("asks") or bk.get("bids") or [(None, None)])[0][0])
    sized = order.get("price")
    if _num(sized) and sized > 0 and ref and abs(ref - sized) / sized > PRICE_GAP_MAX:
        err = (f"the book's price {ref:,.4g} is {abs(ref - sized) / sized * 100:.1f}% from the {sized:,.4g} this "
               f"order was sized on, so it may not be this order's market")
        detail.update({"unreadable": err, "mid": orderbook.mid(bk)})
        if rule["mode"] == "block" and rule["unreadable"] == "refuse":
            says = (f"the {PHRASE} refused this entry: {err}, and your book check refuses an entry when it "
                    f"cannot read the book")
            return {"action": "refuse", "says": says, "detail": {**detail, "says": says, "would": "refuse"}}
        says = f"the order book for {market} was not used ({err}), so this entry was not checked"
        return {"action": "note", "says": says, "detail": {**detail, "says": says, "would": "pass"}}
    m = orderbook.measure(bk, side, qty, rule["depth_band_bps"])
    notional = m["notional_usd"]
    risk_usd = order.get("risk_usd")
    usual = usual_spread(source, market, bk.get("session"))
    problems: List[str] = []
    take = "ask" if side == "long" else "bid"
    if m["short_qty"]:
        problems.append(f"the {take} side of {market} holds only {_usd(m['side_usd'])} in all, less than this "
                        f"{_order_usd(notional)} order")
    limits = [(rule["max_cost_bps"] / 1e4 * notional, f"{rule['max_cost_bps']:g} bps of the order")]
    if _num(risk_usd) and risk_usd > 0:
        limits.append((rule["max_cost_share_of_risk"] * risk_usd,
                       f"{rule['max_cost_share_of_risk'] * 100:g}% of the {_usd(risk_usd)} this trade risks"))
    if rule["max_cost_usd"] is not None:
        limits.append((rule["max_cost_usd"], "your fixed limit"))
    limit_usd, limit_from = min(limits, key=lambda x: x[0])
    cost = m["cost_usd"]
    if cost is not None and not m["short_qty"] and cost > limit_usd + 1e-12:
        problems.append(f"filling {_order_usd(notional)} now would cost about {_usd(cost)}, more than your "
                        f"limit of {_usd(limit_usd)} ({limit_from})")
    sp = m["spread_bps"]
    if sp is not None:
        # the user's own limit always holds; recorded history can only make it tighter
        if sp > rule["max_spread_bps"]:
            problems.append(f"the spread of {market} is {sp:.1f} bps now, more than your limit of "
                            f"{rule['max_spread_bps']:g} bps")
        elif usual and sp > max(usual["bps"] * rule["spread_multiple"], SPREAD_FLOOR_BPS):
            problems.append(f"the spread of {market} is {sp:.1f} bps now, more than {rule['spread_multiple']:g} "
                            f"times its usual {usual['bps']:.1f} bps")
    need = rule["min_depth_multiple"] * notional
    if not m["short_qty"] and m["depth_usd"] < need:
        problems.append(f"only {_usd(m['depth_usd'])} rests within {rule['depth_band_bps'] / 100:g}% on the {take} "
                        f"side of {market}, less than {rule['min_depth_multiple']:g} times this "
                        f"{_order_usd(notional)} order")
    closed = bk.get("session") == "closed"
    detail.update({"mid": m["mid"], "spread_bps": None if sp is None else round(sp, 3),
                   "usual_spread_bps": usual["bps"] if usual else None,
                   "usual_from": usual["from"] if usual else None,
                   "notional_usd": round(notional, 2), "expected_avg_price": m["avg_price"],
                   "expected_cost_usd": None if cost is None else round(cost, 4),
                   "expected_cost_bps": m["cost_bps"], "limit_usd": round(limit_usd, 4), "limit_from": limit_from,
                   "depth_usd": m["depth_usd"], "band_bps": rule["depth_band_bps"], "session": bk.get("session"),
                   "read_ms": bk.get("read_ms"), "took_s": bk.get("took_s"), "seq": bk.get("seq"),
                   "problems": problems})
    tail = (" The market is outside its trading hours now, so its book quotes around the venue's own price."
            if closed else "")
    if not problems:
        says = (f"the book of {market} is fine for this order: filling {_order_usd(notional)} would cost about "
                f"{_usd(cost)} (spread {sp:.1f} bps).{tail}" if sp is not None else
                f"the book of {market} is fine for this order.{tail}")
        return {"action": "pass", "says": says, "detail": {**detail, "says": says, "would": "pass"}}
    says = problems[0] + ("; also " + "; ".join(problems[1:]) if len(problems) > 1 else "") + tail
    if rule["mode"] == "watch":
        note = f"book check (watch, nothing held back) would refuse: {says}"
        return {"action": "note", "says": note, "detail": {**detail, "says": says, "would": "refuse"}}
    return {"action": "refuse", "says": f"the {PHRASE} refused this entry: {says}",
            "detail": {**detail, "says": says, "would": "refuse"}}


def note_line(detail: Dict) -> str:
    """The warning an opened entry carries when watch would have refused it, or its book could not
    be read and it went ahead unchecked."""
    if detail.get("unreadable"):
        return f"the {PHRASE} could not read the book ({detail['unreadable']}), so this entry was not checked"
    return f"the {PHRASE} (watch, nothing held back) would have refused it: {detail.get('says')}"


def real_cost(detail: Dict, fill_price, qty, side: str) -> Optional[float]:
    """What the fill really cost against the middle the check saw (positive = worse for you)."""
    m = (detail or {}).get("mid")
    if not (_num(m) and _num(fill_price) and _num(qty)):
        return None
    d = 1 if side == "long" else -1
    return round((float(fill_price) - m) * d * float(qty), 4)


# ---------------------------------------------------------------- a look on request (CLI, page)

def resolve(symbol: str, source: Optional[str] = None, connection: Optional[Dict] = None):
    """(source, market) for a look asked by name: a connection's book (from its adapter class, no
    keys), else a named source, else the only source with a book. Raises ValueError."""
    if connection is not None:
        from . import adapters
        cls = adapters.adapter_class(connection)
        src = orderbook.for_adapter_class(cls, symbol)
        if src is None:
            raise ValueError("no order book for this venue: the book check changes nothing there")
        return src
    names = orderbook.sources()
    if source is None:
        if len(names) != 1:
            raise ValueError(f"say which source, one of {', '.join(names) or 'none'}")
        source = names[0]
    if not orderbook.has_book(source):
        raise ValueError(f"no order book for {source}; sources with one: {', '.join(names) or 'none'}")
    return source, orderbook.market_of(source, symbol)


def book_view(source: str, market: str, orders_usd=(100.0,), timeout_s: float = 3.0) -> Dict:
    """One read of a book and the cost of filling each order size, buying and selling. The read
    goes through the source's paced reader like any other."""
    sizes = []
    for x in orders_usd:
        if not _num(x) or not 0 < float(x) <= 10_000_000:
            raise ValueError("an order size is a dollar amount above 0")
        sizes.append(float(x))
    bk = orderbook.read(source, market, timeout_s=timeout_s)
    s = orderbook.summary(bk)
    m = s["mid"]
    out = {"source": source, "market": market,
           "read_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(bk["read_ms"] / 1000)),
           "read_weekday": time.strftime("%A", time.gmtime(bk["read_ms"] / 1000)),
           "took_s": bk.get("took_s"), "seq": bk.get("seq"), "session": bk.get("session"),
           "session_changes_utc": (time.strftime("%Y-%m-%d %H:%M", time.gmtime(bk["session_until_ms"] / 1000))
                                   if bk.get("session_until_ms") else None),
           "stale": bk.get("stale"), "stale_why": bk.get("stale_why"), **s, "orders": []}
    parts = []
    for usd in sizes:
        row = {"order_usd": usd}
        for side, word in (("long", "buy"), ("short", "sell")):
            if not m:
                row[word] = None
                continue
            r = orderbook.measure(bk, side, usd / m)
            row[word] = {"cost_usd": r["cost_usd"], "cost_bps": r["cost_bps"], "avg_price": r["avg_price"],
                         "levels_used": r["levels_used"], "short_usd": r["short_usd"]}
        out["orders"].append(row)
        b, a = row.get("buy") or {}, row.get("sell") or {}
        parts.append(f"filling {_order_usd(usd)} would cost about {_usd(b.get('cost_usd'))} to buy and "
                     f"{_usd(a.get('cost_usd'))} to sell")
    sp = s["spread_bps"]
    when = {"closed": " The market is outside its trading hours now: its book quotes around the venue's own price.",
            "open": " The market is in its trading hours.", "always": " This market trades all day."}.get(
        bk.get("session") or "", "")
    stale = f" The book looks stale ({bk.get('stale_why')}): do not use these numbers." if bk.get("stale") else ""
    out["says"] = (f"{market} on {source} at {out['read_utc']} UTC: spread "
                   f"{'unknown' if sp is None else f'{sp:.1f} bps'}; " + "; ".join(parts) + "." + when + stale)
    return out
