"""Tell me when: plain-word price watches that never trade.

The user says, in plain words to their agent, "tell me when SPY hits $800" or "tell me if BTC
drops 5% in a day". The agent turns that into one watch here. When it happens, the dashboard
shows a notice, and (if the user turned it on) the same away-alert channels they already use get a
message too. Nothing is ever ordered, and no strategy is needed.

What a watch can be (version 1):

* ``above`` / ``below`` -- the price reaches a level (at or above, or at or below).
* ``up`` / ``down`` -- the price moves by X percent within a time (1 hour to 7 days), measured
  against the price that many hours/days ago.

A watch tells once and is then done (the default), or each time with a quiet period between. It
can carry an end date, after which it stops on its own.

How it is watched:

* One light background thread in the dashboard, started only when at least one watch exists and
  stopped when the last one is removed. It never takes a trading lock and never calls the engine.
* Prices come from the same public candle readers the rest of the app uses (``data.load``),
  grouped so twenty watches on one market make one read, paced by each provider's own request
  budget. The user's exchange key is never used, and the Fortell source is never read here.
* For a level, the candle high and low since the last look are used, so a quick touch between two
  looks is not missed. For a move, the close now is compared with the close that long ago.
* A price that is zero, not a number, or a lone wild tick is ignored and never fires a watch.
* For a market with trading hours (a stock), a closed market is said, not mistaken for a problem.
* When the computer was asleep, or prices could not be read, the watch says the moment may have
  been missed or come late: it never pretends it was watching the whole time.

What is stored: ``market_alerts.json`` holds the watches and what each has been told. It survives
a restart, never tells the same thing twice, and one damaged watch stops none of the others. A
watch never carries advice or an order button.
"""
import hashlib
import json
import re
import threading
import time
from typing import Dict, List, Optional, Tuple

from . import state

FILE = "market_alerts.json"

#: The most watches that may exist at once. A plain cap so one runaway agent cannot make the read
#: budget or the file unbounded.
MAX_ALERTS = 50

TICK = 15.0              # seconds between rounds of the thread
SLEPT_AFTER = 90         # this long between two rounds: the computer was asleep (say it was missed)
STALE_AFTER = 600        # the newest candle this much older than now: the price is stale, do not fire
WILD_HI, WILD_LO = 3.0, 0.34   # a candle whose high/low is this far from the median close is a bad tick
LEVEL_MAX_BARS = 240     # a level read looks back at most this many 1-minute candles (4 hours)
PCT_MAX_BARS = 400       # a move read stays within this many candles; the timeframe is chosen to fit
MIN_WINDOW = 3600        # a move window is at least 1 hour
MAX_WINDOW = 7 * 86400   # and at most 7 days

#: The data sources a watch may read. The Fortell source is never one of them (it needs the user's
#: key), and neither is stdin. Any other built-in or user-written source is allowed, plus ``csv:``.
BAD_SOURCE = "fortell"
DEFAULT_SOURCE = "phoenix"   # public, no key, covers crypto, US stocks, ETFs, commodities and FX

KINDS = ("above", "below", "up", "down")
LEVEL_KINDS = ("above", "below")
MOVE_KINDS = ("up", "down")

#: A market symbol as typed: letters, digits and a few punctuation marks a real ticker uses. Kept
#: short so it cannot be a path, a URL or anything that forms a link or a command downstream.
#: Checked with ``fullmatch`` so a trailing newline is refused (``$`` would allow one).
_SYMBOL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,31}")

_TF_SECONDS = (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600), ("4h", 14400), ("1d", 86400))


class AlertError(ValueError):
    """Plain words for the user, safe to show. Never holds a key, an address or a venue's text."""


# ------------------------------------------------------------------ storage

def _load() -> Dict:
    try:
        d = state.read_json(FILE, {})
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    alerts = d.get("alerts")
    d["alerts"] = alerts if isinstance(alerts, dict) else {}
    return d


def _save(d: Dict) -> None:
    state.write_json(FILE, d)


def _armed(d: Optional[Dict] = None) -> List[Dict]:
    d = _load() if d is None else d
    out = []
    for a in d["alerts"].values():
        if isinstance(a, dict) and a.get("status") == "armed":
            out.append(a)
    return out


def configured() -> bool:
    """True when at least one watch exists at all (armed or already told): the thread runs while
    any watch is armed, and :func:`start_if_needed` decides from the armed ones."""
    return bool(_armed())


# ------------------------------------------------------------------ parsing what the user asked

def _num(v, what: str, low: Optional[float] = None) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise AlertError(f"the {what} must be a number") from None
    if f != f or f in (float("inf"), float("-inf")):
        raise AlertError(f"the {what} must be a real number")
    if low is not None and f <= low:
        raise AlertError(f"the {what} must be more than {low:g}")
    return f


def _symbol_ok(s) -> bool:
    """A market symbol that is safe to put in a cache file name or a web address. The one shared
    check: ``fullmatch`` the short-ticker shape (so a trailing newline is refused), then refuse a
    path trick in any ``/`` or ``:`` separated part -- an empty part (``a//b``), ``..`` (``a/../x``)
    or a part that starts with a dot (``.x``, ``a/.b``)."""
    if not isinstance(s, str) or not _SYMBOL_RE.fullmatch(s):
        return False
    return all(part and part != ".." and not part.startswith(".") for part in re.split(r"[/:]", s))


def _symbol(v) -> str:
    s = str(v or "").strip(" \t")   # tolerate surrounding spaces, never a newline or a path char
    if not _symbol_ok(s):
        raise AlertError("give the market as a short symbol, for example SPY or BTC")
    return s


def _source(v) -> str:
    """A candle source a watch may read: exactly one name in ``data.sources()``, never the Fortell
    source (it needs the user's key), never ``-`` (stdin), ``csv:<path>`` or anything with a path in
    it. The same rule the screen uses, so neither the page nor the CLI can make the app read a local
    file or standard input."""
    s = str(v or "").strip() or DEFAULT_SOURCE
    if s.lower() == BAD_SOURCE:
        raise AlertError("this watch cannot use the Fortell source; pick a public one such as phoenix")
    try:
        from . import screen
        return screen._source_name_ok(s, "the source")
    except AlertError:
        raise
    except Exception:  # noqa: BLE001 - screen raises its own error type; turn it into plain words
        raise AlertError(f"{s[:40]!r} is not a market source here; pick a public one such as phoenix") from None


def _source_ok(v) -> bool:
    try:
        _source(v)
        return True
    except AlertError:
        return False


def _row_allowed(a: Dict) -> bool:
    """A saved row is only read when its market and source still pass the checks: the file can be
    hand-edited, so a row with a source or symbol that is not allowed is never read."""
    return _symbol_ok(str(a.get("symbol") or "")) and _source_ok(a.get("source"))


def _duration(v) -> int:
    """A window like ``1h``, ``30m`` is not used; the window is seconds already here, or a plain
    hour count. A move window must land between 1 hour and 7 days."""
    s = str(v or "").strip().lower()
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    unit = s[-1:] if s and s[-1] in units else "h"
    num = s[:-1] if s and s[-1] in units else s
    try:
        secs = int(round(float(num) * units[unit]))
    except (TypeError, ValueError):
        raise AlertError("the time window is like 1h, 6h or 2d (1 hour to 7 days)") from None
    if not MIN_WINDOW <= secs <= MAX_WINDOW:
        raise AlertError("the time window must be between 1 hour and 7 days, for example 6h or 2d")
    return secs


def _parse(body: Dict) -> Dict:
    """One watch from what the page or the CLI sent, checked and normalised. Does no reading."""
    kind = str(body.get("kind") or "").strip().lower()
    if kind not in KINDS:
        raise AlertError(f"choose what to watch for: {', '.join(KINDS)}")
    symbol = _symbol(body.get("market") or body.get("symbol"))
    source = _source(body.get("source"))
    repeat = body.get("repeat") is True
    a: Dict = {"market": symbol, "symbol": symbol, "source": source, "kind": kind, "repeat": repeat}
    if kind in LEVEL_KINDS:
        a["level"] = _num(body.get("level"), "price level", low=0)
    else:
        a["percent"] = _num(body.get("percent"), "percent", low=0)
        a["window_sec"] = _duration(body.get("window") or body.get("window_sec"))
    if repeat:
        a["quiet_sec"] = max(300, int(_duration(body.get("quiet") or body.get("quiet_sec") or "1h")))
    until = body.get("until")
    if until not in (None, "", 0):
        a["until"] = int(_num(until, "end date"))
        if a["until"] <= time.time():
            raise AlertError("the end date is already past")
    return a


def _alert_id(a: Dict, now: float) -> str:
    raw = f"{a['source']}|{a['symbol']}|{a['kind']}|{a.get('level')}|{a.get('percent')}|" \
          f"{a.get('window_sec')}|{int(now * 1000)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _sentence(a: Dict) -> str:
    """One plain line that reads back the watch, with no advice in it."""
    m = a["market"]
    if a["kind"] == "above":
        return f"Tell me when {m} is at or above {_money(a['symbol'], a['level'])}."
    if a["kind"] == "below":
        return f"Tell me when {m} is at or below {_money(a['symbol'], a['level'])}."
    way = "up" if a["kind"] == "up" else "down"
    return f"Tell me when {m} moves {way} {_g(a['percent'])}% within {_window_words(a['window_sec'])}."


# ------------------------------------------------------------------ numbers and words

def _g(x) -> str:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return ""
    s = f"{f:.4f}".rstrip("0").rstrip(".")
    return s or "0"


#: Quote currencies that are not US dollars: a market whose symbol ends in one of these (and not
#: in USD) is not priced in dollars, so no ``$`` is shown for it.
_NON_USD = ("EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "CNY", "KRW", "INR", "BRL")


def _usd(symbol) -> bool:
    u = str(symbol or "").upper()
    return not any(u.endswith(q) and not u.endswith("USD") for q in _NON_USD)


def _money(symbol, x) -> str:
    """A price in words. With a dollar-priced market a ``$`` and thousands separators: ``$772.00``,
    ``$64,000``. Otherwise the plain number, so a market priced in another currency is not dressed
    up as dollars."""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return ""
    if not _usd(symbol):
        return _g(f)
    a = abs(f)
    if a >= 1000:
        return f"${f:,.0f}"
    if a >= 1:
        return f"${f:,.2f}"
    return "$" + _g(f)


def _ago(now_ms: int, ts) -> str:
    try:
        secs = max(0, int((now_ms - int(ts)) / 1000))
    except (TypeError, ValueError):
        return "earlier"
    if secs < 90:
        return "just now"
    if secs < 5400:
        return f"{int(round(secs / 60))} minutes ago"
    if secs < 172800:
        return f"{int(round(secs / 3600))} hours ago"
    return f"{int(round(secs / 86400))} days ago"


def _price(x) -> str:
    return _g(x)


def _window_words(sec) -> str:
    sec = int(sec or 0)
    if sec % 86400 == 0:
        n = sec // 86400
        return f"{n} day" if n == 1 else f"{n} days"
    if sec % 3600 == 0:
        n = sec // 3600
        return f"{n} hour" if n == 1 else f"{n} hours"
    n = sec // 60
    return f"{n} minutes"


# ------------------------------------------------------------------ price reading

def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x \
        and x not in (float("inf"), float("-inf"))


def _sane(candles: List[dict]) -> List[dict]:
    """Candles with a usable, finite, positive open/high/low/close, and no lone wild tick: a
    candle whose high or low is far from the median close of the window is dropped as bad data,
    so one stray print never fires a watch."""
    good = []
    for c in candles or []:
        vals = [c.get("open"), c.get("high"), c.get("low"), c.get("close")]
        if all(_finite(v) and v > 0 for v in vals) and c.get("high") >= c.get("low"):
            good.append(c)
    if len(good) < 3:
        return good
    closes = sorted(float(c["close"]) for c in good)
    med = closes[len(closes) // 2]
    if med <= 0:
        return good
    return [c for c in good if c["low"] >= med * WILD_LO and c["high"] <= med * WILD_HI]


def _tf_bars_for_window(window_sec: int) -> Tuple[str, int]:
    """A timeframe and bar count that cover a move window while staying within ``PCT_MAX_BARS``."""
    from . import data
    for tf, tf_sec in _TF_SECONDS:
        bars = window_sec / tf_sec
        if bars <= PCT_MAX_BARS:
            return tf, int(bars) + 5
    return "1d", max(5, int(window_sec / 86400) + 5)


def _read(source: str, symbol: str, timeframe: str, bars: int) -> List[dict]:
    """Recent candles including the one still forming, sanitised. Never raises for a plain data
    problem: an empty list means the price could not be read this round."""
    from . import data, ratelimit
    if ratelimit.blocked_until(source):
        return []
    try:
        got = data.load(source, symbol, timeframe, max(2, int(bars)), closed_only=False)
    except Exception:  # noqa: BLE001 - one unreadable market never stops the others
        return []
    return _sane(got)


def _market_shut(source: str, symbol: str, now_ms: int) -> bool:
    """True when the real market behind ``symbol`` has trading hours and is closed now (a stock out
    of session). No network. Any doubt returns False, so a 24/7 market is never called shut."""
    try:
        from . import sessions
        cal = sessions.for_market(source, symbol)   # for_market(*sources, then the symbol)
        row = sessions.now(cal, now_ms) if cal is not None else None
        return bool(row is not None and row.get("open") is False)
    except Exception:  # noqa: BLE001
        return False


def check_now(body: Dict) -> Dict:
    """What a watch would see right now: the current price and how far it is from the level or the
    move. Reads once. Used by ``market-alert check`` and before adding, to catch an already-true
    watch. ``says`` is a plain line; errors name the next step."""
    a = _parse(body)
    src, sym = a["source"], a["symbol"]
    now = time.time()
    now_ms = int(now * 1000)
    if a["kind"] in MOVE_KINDS:
        tf, bars = _tf_bars_for_window(a["window_sec"])
    else:
        tf, bars = "1m", 5
    candles = _read(src, sym, tf, bars)
    if not candles:
        shut = _market_shut(src, sym, now_ms)
        return {"ok": False, "market": sym, "source": src,
                "says": (f"{sym} looks closed right now on {src}, so there is no live price."
                         if shut else
                         f"No price could be read for {sym} from {src}. Check the market symbol, "
                         f"or give a different source.")}
    price = float(candles[-1]["close"])
    pmoney = _money(sym, price)
    out = {"ok": True, "market": sym, "source": src, "price": price, "money": pmoney,
           "already_true": False, "sentence": _sentence(a)}
    if a["kind"] in LEVEL_KINDS:
        level = a["level"]
        out["level"] = level
        out["distance"] = round(price - level, 10)
        out["distance_pct"] = round((price - level) / level * 100, 4) if level else None
        out["already_true"] = price >= level if a["kind"] == "above" else price <= level
        side = "at or above" if a["kind"] == "above" else "at or below"
        gap = abs(price - level)
        gap_pct = abs(price - level) / level * 100 if level else 0.0
        out["says"] = (f"{sym} is {pmoney} now, already {side} {_money(sym, level)}."
                       if out["already_true"] else
                       f"{sym} is {pmoney} now, {_money(sym, gap)} ({_g(gap_pct)}%) away from "
                       f"{_money(sym, level)}.")
    else:
        ref, ref_at, enough = _extreme(candles, now_ms, a["window_sec"], tf, a["kind"])
        if not enough:
            out["says"] = (f"{sym} is {pmoney} now, but there is not enough history to "
                           f"measure the move over {_window_words(a['window_sec'])} yet.")
            return out
        change = (price - ref) / ref * 100 if ref else 0.0
        out["reference_price"] = ref
        out["reference_at"] = ref_at
        out["change_pct"] = round(change, 4)
        want = a["percent"] if a["kind"] == "up" else -a["percent"]
        out["already_true"] = change >= want if a["kind"] == "up" else change <= want
        edge = "its lowest" if a["kind"] == "up" else "its highest"
        out["says"] = (f"{sym} is {pmoney} now, {_g(change)}% from {_money(sym, ref)} ({edge} "
                       f"in the last {_window_words(a['window_sec'])}, {_ago(now_ms, ref_at)}); "
                       f"watching for {'+' if a['kind'] == 'up' else '-'}{_g(a['percent'])}%.")
    return out


def _extreme(candles: List[dict], now_ms: int, window_sec: int, tf: str,
             kind: str) -> Tuple[Optional[float], Optional[int], bool]:
    """The price a move is measured from, and when it was. "Down X%" is X% below the HIGHEST price
    in the window; "up X%" is X% above the LOWEST. Returns ``(reference, reference_ts, enough)``;
    ``enough`` is False when the candles do not reach back across the whole window yet."""
    if not candles:
        return (None, None, False)
    target = now_ms - window_sec * 1000
    oldest = candles[0]["ts"]
    if oldest > target + _tf_ms(tf):   # the window is not covered: too little history
        return (None, None, False)
    win = [c for c in candles if c["ts"] >= target] or [candles[-1]]
    if kind == "down":
        c = max(win, key=lambda x: float(x["high"]))
        return (float(c["high"]), int(c["ts"]), True)
    c = min(win, key=lambda x: float(x["low"]))
    return (float(c["low"]), int(c["ts"]), True)


def price_now(symbol, source=None) -> Dict:
    """The latest price of a market, for the dialog to show while the user types. One read, with the
    same source check as everywhere here, so the dialog cannot be used to read a local file."""
    sym = _symbol(symbol)
    src = _source(source)
    candles = _read(src, sym, "1m", 2)
    now_ms = int(time.time() * 1000)
    if not candles:
        shut = _market_shut(src, sym, now_ms)
        return {"ok": False, "market": sym, "source": src,
                "says": (f"{sym} looks closed right now on {src}." if shut else
                         f"No price could be read for {sym} from {src}.")}
    price = float(candles[-1]["close"])
    return {"ok": True, "market": sym, "source": src, "price": price, "money": _money(sym, price)}


# ------------------------------------------------------------------ the thread

_lock = threading.RLock()
_worker: Optional["Engine"] = None
AUTOSTART = True   # tests switch this off and drive ``Engine.tick`` themselves


class Engine:
    """Reads prices for the armed watches and fires the ones that come true. One per dashboard
    process. It holds no trading lock and calls nothing in the trading engine."""

    def __init__(self):
        self.stop = threading.Event()
        self.ended: Optional[float] = None

    def run(self) -> None:
        global _worker
        while not self.stop.is_set():
            try:
                if not _armed():
                    break   # the last watch was removed or finished: no thread is left running
                self.tick()
            except Exception as e:  # noqa: BLE001 - the type only; a message could echo data
                print(json.dumps({"market_alerts": f"a round failed ({type(e).__name__})"}), flush=True)
            self.stop.wait(TICK)
        with _lock:
            if _worker is self:
                _worker = None
        start_if_needed()   # a watch added at that very moment still gets a thread

    def tick(self, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        now_ms = int(now * 1000)
        slept = self.ended is not None and now - self.ended > SLEPT_AFTER
        # Phase A: read prices with no lock held, and work out each watch's new state and whether it
        # fired. One read per (source, symbol, timeframe), so many watches on one market share it.
        armed = _armed()
        reads: Dict[Tuple[str, str, str], List[dict]] = {}
        updates: Dict[str, Dict] = {}
        fires: List[Dict] = []
        for a in armed:
            try:
                upd, fire = self._evaluate(a, now, now_ms, slept, reads)
            except Exception:  # noqa: BLE001 - one damaged watch never stops the rest
                upd, fire = ({"status": "error",
                              "error": "this watch could not be read; remove it and add it again"}, None)
            updates[a["id"]] = upd
            if fire is not None:
                fires.append(fire)
        self.ended = now
        if not updates:
            return
        # Phase B: apply under the cross-process lock. Reload the file (the command line may have
        # added or removed a watch while prices were read) and change only the rows we looked at,
        # and only if they still exist. A fired watch is saved as told here, before it is told.
        with state.exclusive(FILE):
            d = _load()
            for aid, upd in updates.items():
                row = d["alerts"].get(aid)
                if isinstance(row, dict):
                    row.update(upd)
            _save(d)
        # Phase C: now that "told" is on disk, journal the dashboard notice and hand each message to
        # the away-alert worker. A hand-off that fails is recorded where it can be seen, never
        # raised, and never undoes the saved "told", so nothing is ever told twice.
        for f in fires:
            if d["alerts"].get(f["id"]) is None:   # removed between the read and the save
                continue
            state.journal("market_alert", action="fired", id=f["id"], market=f["market"],
                          kind=f["kind"], price=f["price"], says=f["lines"][0])
            try:
                from . import alerts
                alerts.queue_market(f["id"], f["at"], f["title"], f["lines"])
            except Exception as e:  # noqa: BLE001 - the type only; a message could echo data
                self._note_send_error(f["id"], type(e).__name__)

    def _note_send_error(self, aid: str, why: str) -> None:
        with state.exclusive(FILE):
            d = _load()
            row = d["alerts"].get(aid)
            if isinstance(row, dict):
                row["send_error"] = f"the away message could not be sent ({why}); the notice still shows here"
                _save(d)

    def _needs(self, a: Dict, now_ms: int) -> Tuple[str, int]:
        if a["kind"] in MOVE_KINDS:
            return _tf_bars_for_window(a["window_sec"])
        since = a.get("last_ts_ms")
        if not since:
            return "1m", 5
        gap_min = max(1, int((now_ms - since) / 60000) + 2)
        return "1m", min(LEVEL_MAX_BARS, max(5, gap_min))

    def _evaluate(self, a: Dict, now: float, now_ms: int, slept: bool,
                  reads: Dict[Tuple[str, str, str], List[dict]]) -> Tuple[Dict, Optional[Dict]]:
        """Work out one watch's field changes and, if it fired, the message to send. Reads prices
        but holds no lock and never writes: :meth:`tick` applies the result under the lock."""
        upd: Dict = {}
        if not _row_allowed(a):   # the file was hand-edited to an unknown source or symbol
            return ({"status": "error",
                     "error": "this watch names a market or source that is not allowed; "
                              "remove it and add it again"}, None)
        if a.get("until") and now > a["until"]:
            return ({"status": "expired", "ended_reason": "its end date passed"}, None)
        tf, bars = self._needs(a, now_ms)
        key = (a["source"], a["symbol"], tf)
        if key not in reads:
            reads[key] = _read(a["source"], a["symbol"], tf, bars)
        candles = reads[key]
        upd["last_check_at"] = int(now)
        if not candles:
            upd["note"] = ("the market looks closed" if _market_shut(a["source"], a["symbol"], now_ms)
                           else "the price could not be read last time")
            return (upd, None)
        newest = candles[-1]
        if now_ms - (newest["ts"] + _tf_ms(tf)) > STALE_AFTER * 1000:
            upd["note"] = ("the market looks closed" if _market_shut(a["source"], a["symbol"], now_ms)
                           else "the last price looked stale, so it was not acted on")
            upd["last_price"] = float(newest["close"])
            return (upd, None)
        price = float(newest["close"])
        prev_ts = a.get("last_ts_ms")
        upd["last_price"] = price
        upd["last_ts_ms"] = int(newest["ts"])
        missed = bool(slept or (prev_ts and candles[0]["ts"] > prev_ts + _tf_ms(tf) * 1.5))
        upd["note"] = ("the computer was asleep or offline, so a brief touch may have been missed"
                       if missed else None)
        if a["kind"] in LEVEL_KINDS:
            crossed, at_price, ref, ref_at, went_other = self._level(a, candles, price, prev_ts)
        else:
            crossed, at_price, ref, ref_at, went_other = self._move(a, candles, price, now_ms, tf)
        # "Each time" on a level only fires again after the price goes back to the other side and
        # crosses once more; a move re-arms when it is no longer true. A quiet period is the floor.
        can_fire = crossed
        if a.get("repeat"):
            waiting = bool(a.get("needs_cross"))
            if a["kind"] in LEVEL_KINDS and went_other:
                waiting = False
            upd["needs_cross"] = waiting
            if waiting or (a.get("quiet_until") and now < a["quiet_until"]):
                can_fire = False
        if not can_fire:
            return (upd, None)
        count = int(a.get("fired_count") or 0) + 1
        upd["fired_at"] = int(now)
        upd["fired_count"] = count
        upd["last_fired_price"] = at_price
        upd["send_error"] = None
        if ref is not None:
            upd["last_ref_price"], upd["last_ref_at"] = ref, ref_at
        if a.get("repeat"):
            upd["quiet_until"] = int(now + int(a.get("quiet_sec") or 3600))
            if a["kind"] in LEVEL_KINDS:
                upd["needs_cross"] = True
        else:
            upd["status"] = "done"
        title, line = _fired_words(a, at_price, ref, ref_at, now_ms)
        if missed:
            line += " It may have come late."
        fire = {"id": a["id"], "at": int(now), "title": title, "lines": [line],
                "market": a["market"], "kind": a["kind"], "price": at_price}
        return (upd, fire)

    def _level(self, a: Dict, candles: List[dict], price: float, prev_ts):
        """A level touch. The window starts at the candle the last look left off in (``>=``, so the
        candle that was still forming then is counted again), or at the moment the watch was added
        on the first look, so nothing before then counts. Returns whether the far side was also
        touched, for the repeat "cross back" rule."""
        boundary = max(int(prev_ts or 0), int(a.get("start_ms") or 0))   # the candle it was added in may
        # hold an older touch, so only the price itself counts until the next one begins
        fresh = [c for c in candles if c["ts"] >= boundary]
        his = [price] + [float(c["high"]) for c in fresh]
        los = [price] + [float(c["low"]) for c in fresh]
        hi, lo = max(his), min(los)
        if a["kind"] == "above":
            return (hi >= a["level"], hi, None, None, lo < a["level"])
        return (lo <= a["level"], lo, None, None, hi > a["level"])

    def _move(self, a: Dict, candles: List[dict], price: float, now_ms: int, tf: str):
        ref, ref_at, enough = _extreme(candles, now_ms, a["window_sec"], tf, a["kind"])
        if not enough or not ref or ref <= 0:
            return (False, price, None, None, True)
        change = (price - ref) / ref * 100
        if a["kind"] == "up":
            return (change >= a["percent"], price, ref, ref_at, change < a["percent"])
        return (change <= -a["percent"], price, ref, ref_at, change > -a["percent"])


def _tf_ms(tf: str) -> int:
    from . import data
    try:
        return data.timeframe_ms(tf)
    except Exception:  # noqa: BLE001
        return 60000


def _fired_words(a: Dict, at_price: float, ref: Optional[float] = None,
                 ref_at: Optional[int] = None, now_ms: Optional[int] = None) -> Tuple[str, str]:
    m, sym = a["market"], a.get("symbol", a["market"])
    if a["kind"] == "above":
        return (f"{m} reached {_money(sym, a['level'])}",
                f"{m} touched {_money(sym, at_price)}, at or above {_money(sym, a['level'])}.")
    if a["kind"] == "below":
        return (f"{m} reached {_money(sym, a['level'])}",
                f"{m} touched {_money(sym, at_price)}, at or below {_money(sym, a['level'])}.")
    way = "up" if a["kind"] == "up" else "down"
    edge = "its lowest" if a["kind"] == "up" else "its highest"
    frm = ""
    if ref is not None:
        when = f", {_ago(now_ms, ref_at)}" if now_ms is not None and ref_at is not None else ""
        frm = f" from {_money(sym, ref)} ({edge} in the window{when})"
    return (f"{m} moved {way} {_g(a['percent'])}%",
            f"{m} moved {way} {_g(a['percent'])}%{frm}, now {_money(sym, at_price)}.")


def start_if_needed() -> Optional["Engine"]:
    """Start the thread when a watch is armed. With none armed, nothing runs."""
    global _worker
    try:
        if not AUTOSTART or not _armed():
            return None
        if _worker is not None:
            return _worker
        with _lock:
            if _worker is None:
                _worker = Engine()
                threading.Thread(target=_worker.run, name="market-alerts", daemon=True).start()
            return _worker
    except Exception:  # noqa: BLE001 - market alerts never take the dashboard down
        return None


# ------------------------------------------------------------------ add / list / remove

def add(body: Dict, confirm_true: bool = False, tags: Optional[Dict] = None) -> Dict:
    """Add one watch. Reads the price once first: if the condition is already true, it is not
    added unless ``confirm_true`` is set, and the answer says so and asks."""
    a = _parse(body)
    check = check_now(body)   # one read, no lock held while on the network
    if check.get("already_true") and not confirm_true:
        return {"added": False, "already_true": True, "needs_confirm": True,
                "price": check.get("price"), "sentence": _sentence(a),
                "says": check.get("says", "") + " Add it anyway to be told again at the next check, "
                                               "or change the level."}
    if not check.get("ok") and not confirm_true:   # a mistyped market would be watched for nothing
        return {"added": False, "no_price": True, "needs_confirm": True, "sentence": _sentence(a),
                "says": check.get("says", "") + " Nothing was added. Correct the name, or add it anyway "
                                               "if you are sure it is right."}
    now = time.time()
    a["id"] = _alert_id(a, now)
    a.update(status="armed", created_at=int(now), start_ms=int(now * 1000),
             created_by=(tags or state.agent_tags()).get("agent"),
             fired_count=0, last_price=check.get("price") if check.get("ok") else None)
    with state.exclusive(FILE):
        d = _load()
        if len([x for x in d["alerts"].values()
                if isinstance(x, dict) and x.get("status") == "armed"]) >= MAX_ALERTS:
            raise AlertError(f"there are already {MAX_ALERTS} watches; remove one before adding another")
        d["alerts"][a["id"]] = a
        _save(d)
    state.journal("market_alert", action="added", id=a["id"], market=a["market"], kind=a["kind"],
                  says=_sentence(a), **(tags or state.agent_tags()))
    # A short command-line add does not start a watcher: the dashboard runs the one background
    # thread and picks a new watch up on its next round (and at start-up).
    return {**status(), "added": True, "id": a["id"], "sentence": _sentence(a),
            "says": "Watching. " + _sentence(a)}


def remove(alert_id: str, tags: Optional[Dict] = None) -> Dict:
    with state.exclusive(FILE):
        d = _load()
        a = d["alerts"].get(str(alert_id or ""))
        if not a:
            raise AlertError("no watch by that id; run list to see the ids")
        d["alerts"].pop(a["id"], None)
        _save(d)
    state.journal("market_alert", action="removed", id=a["id"], market=a.get("market"),
                  **(tags or state.agent_tags()))
    return {"removed": True, **status()}


def clear_done(tags: Optional[Dict] = None) -> Dict:
    """Remove every watch that is done, expired or in error, keeping the armed ones."""
    with state.exclusive(FILE):
        d = _load()
        gone = [k for k, a in d["alerts"].items()
                if isinstance(a, dict) and a.get("status") in ("done", "expired", "error")]
        for k in gone:
            d["alerts"].pop(k, None)
        _save(d)
    return {"removed": len(gone), **status()}


# ------------------------------------------------------------------ status (safe to show)

def _public(a: Dict) -> Dict:
    out = {k: a.get(k) for k in ("id", "market", "source", "kind", "level", "percent", "window_sec",
                                 "repeat", "quiet_sec", "until", "status", "created_at", "created_by",
                                 "last_price", "last_check_at", "fired_at", "fired_count",
                                 "last_fired_price", "last_ref_price", "last_ref_at", "note",
                                 "ended_reason", "error", "send_error")}
    out["sentence"] = _sentence(a)
    out["last_price_money"] = _money(a.get("symbol", a.get("market")), a["last_price"]) \
        if a.get("last_price") is not None else None
    if a.get("level") is not None:
        out["level_money"] = _money(a.get("symbol", a.get("market")), a["level"])
    return out


def signature() -> Tuple:
    """What an open page must hear about: a watch added, removed, told or in trouble at once, and the
    prices once a minute. Empty without a watch. One small file is read, nothing else."""
    if not (state.home() / FILE).exists():
        return ()
    return tuple(sorted((str(k), str(a.get("status")), int(a.get("fired_count") or 0), str(a.get("note") or ""),
                         str(a.get("send_error") or ""), int(a.get("last_check_at") or 0) // 60)
                        for k, a in _load()["alerts"].items() if isinstance(a, dict)))


def status() -> Dict:
    d = _load()
    alerts = [_public(a) for a in d["alerts"].values() if isinstance(a, dict)]
    alerts.sort(key=lambda x: (0 if x["status"] == "armed" else 1, -(x.get("created_at") or 0)))
    armed = [a for a in alerts if a["status"] == "armed"]
    running = bool(_worker)
    if not alerts:
        says = "No watches. Your agent can add one, for example: tell me when SPY hits $800."
    else:
        bits = [f"{len(armed)} watch{'es' if len(armed) != 1 else ''} armed"]
        done = [a for a in alerts if a["status"] == "done"]
        if done:
            bits.append(f"{len(done)} told")
        if not running and armed:
            bits.append("watching only while the dashboard runs")
        says = ". ".join(bits) + "."
    return {"says": says, "alerts": alerts, "armed": len(armed), "max": MAX_ALERTS,
            "running": running, "kinds": list(KINDS)}
