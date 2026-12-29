"""The book recorder: small order book snapshots saved at fixed times, for later tests. Off by default.

While the dashboard runs and the recorder is on, it saves one snapshot of each chosen market at a
fixed time every ``every_minutes`` (default each hour, a few seconds past the hour, the markets
spread a few seconds apart): the time it was read, the best bid and ask, the middle, and the
dollars resting each side within 10, 25, 50, 100 and 200 bps of the middle. Open interest is not
in the book read, so it is not recorded (the column is there and empty).

Which markets: by default those your strategies run on (worked out by the dashboard from the
markets it watches and the connections that fill on a book), or a named list. At most ``cap``.

Manners. Every read goes through the venue's shared, paced request budget and leaves
``KEEP_TOKENS`` of it for trading: when trading reads are using the budget, the recorder waits and
tries again, and after ``GIVE_UP_S`` it records the snapshot as a gap. On a rate limit it pauses
itself until the venue's back-off is over. A failure here never touches trading: it is recorded as
a gap and the recorder goes on. Requests a day: markets x snapshots a day (24 at the default), plus
about one or two trading-hours reads per market a day (``requests_per_day``). With 50 markets at
the default that is about 1,200 book reads and at most 100 trading-hours reads a day.

Storage: ``book-history/<source>/<market>/<YYYY-MM>.csv`` in the app home, one row a snapshot, the
finished months compressed to ``.csv.gz``. About 1.6 MB a market a year before compression and
about 0.75 MB after (``size_estimate``, hourly); 50 markets come to about 37 MB a year. The recorder
stops writing at ``size_cap_mb`` (default 200 MB) and warns from 80% of it; month files older than
``keep_months`` (default 24) are deleted.

Gaps are rows of their own: ``gap`` says why (``not running`` while the dashboard was closed,
``rate limited``, ``busy``, the read error) and ``gap_to_ms`` where it ends.

Reading it back for tests: ``history(source, market, start_ms, end_ms)`` returns
{"rows": [...], "gaps": [...]}, each row with ``known_ms``, the time the snapshot was read. A test
at time T may only use rows with ``known_ms <= T``: that is when the numbers were known. Nothing
builds strategy inputs from it yet.
"""
import csv
import gzip
import io
import math
import os
import re
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from . import orderbook, ratelimit, state

FILE = "book_record.json"
STATE_FILE = "book_record_state.json"
FOLDER = "book-history"
JOURNAL_SET = "book_record_set"
EVERY = (15, 30, 60)
DEFAULT = {"on": False, "markets": None, "cap": 50, "every_minutes": 60, "size_cap_mb": 200, "keep_months": 24}
CAP_MAX = 100
OFFSET_S = 7          # seconds past the slot the first market is read
SPACING_S = 3         # seconds between markets
KEEP_TOKENS = 2.0     # budget tokens left for trading reads
READ_TIMEOUT_S = 5.0
GIVE_UP_S = 600       # a snapshot not taken this long after its time is a gap ("busy")
WARN_SHARE = 0.8
MAX_GAP_SLOTS = 31 * 24 * 4
COLUMNS = ("known_ms", "seq", "session", "bid", "ask", "mid", "spread_bps",
           "bid_10", "ask_10", "bid_25", "ask_25", "bid_50", "ask_50", "bid_100", "ask_100",
           "bid_200", "ask_200", "levels_bid", "levels_ask", "open_interest", "gap", "gap_to_ms")
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def _safe(name: str) -> str:
    s = _SAFE.sub("_", str(name))[:40]
    return s or "_"


# ---------------------------------------------------------------- settings

def validate(rule) -> Dict:
    if not isinstance(rule, dict):
        raise ValueError("the recorder setting is a set of named values: on, markets, cap")
    unknown = set(rule) - set(DEFAULT) - {"set_by", "set_at"}
    if unknown:
        raise ValueError(f"the recorder has no {', '.join(sorted(unknown))}; it has {', '.join(DEFAULT)}")
    out = {**DEFAULT, **{k: v for k, v in rule.items() if k in DEFAULT}}
    if not isinstance(out["on"], bool):
        raise ValueError("on is true or false")
    if not isinstance(out["cap"], int) or isinstance(out["cap"], bool) or not 1 <= out["cap"] <= CAP_MAX:
        raise ValueError(f"cap is a whole number from 1 to {CAP_MAX}")
    if out["every_minutes"] not in EVERY:
        raise ValueError(f"every_minutes is one of {', '.join(str(e) for e in EVERY)}")
    if not isinstance(out["size_cap_mb"], (int, float)) or isinstance(out["size_cap_mb"], bool) \
            or not 10 <= out["size_cap_mb"] <= 10_000:
        raise ValueError("size_cap_mb is from 10 to 10000")
    if not isinstance(out["keep_months"], int) or isinstance(out["keep_months"], bool) \
            or not 1 <= out["keep_months"] <= 120:
        raise ValueError("keep_months is a whole number from 1 to 120")
    mk = out["markets"]
    if mk is not None:
        if not isinstance(mk, list) or not all(isinstance(x, str) for x in mk):
            raise ValueError("markets is a list such as phoenix:BTC phoenix:ETH, or none for your strategies' markets")
        clean = []
        for x in mk:
            clean.append("%s:%s" % parse_market(x))
        out["markets"] = sorted(dict.fromkeys(clean))
        if len(out["markets"]) > out["cap"]:
            raise ValueError(f"{len(out['markets'])} markets named, more than the cap of {out['cap']}")
    return out


def parse_market(text: str) -> Tuple[str, str]:
    """"phoenix:BTC" -> ("phoenix", "BTC"). A bare name is taken for the only source with a book."""
    t = str(text).strip()
    if ":" in t:
        src, mkt = t.split(":", 1)
    else:
        srcs = orderbook.sources()
        if len(srcs) != 1:
            raise ValueError(f"say which source {t!r} is from, e.g. {srcs[0] if srcs else 'source'}:{t}")
        src, mkt = srcs[0], t
    src, mkt = src.strip(), mkt.strip()
    if not orderbook.has_book(src):
        raise ValueError(f"{src!r} has no order book here; sources with one: {', '.join(orderbook.sources())}")
    if not mkt or len(mkt) > 32 or _SAFE.search(mkt):
        raise ValueError(f"{mkt!r} is not a market name")
    return src, mkt


def load() -> Dict:
    p = state.home() / FILE
    if not p.exists():
        return {"rule": dict(DEFAULT), "is_default": True, "problem": None}
    try:
        import json
        raw = json.loads(p.read_text())
        return {"rule": validate(raw), "is_default": False, "problem": None,
                "set_by": raw.get("set_by"), "set_at": raw.get("set_at")}
    except Exception as e:  # noqa: BLE001 - a bad file means the recorder stays off
        return {"rule": dict(DEFAULT), "is_default": True,
                "problem": f"{FILE} could not be read ({str(e)[:120]}), so the recorder is off"}


def set_rule(change: Dict, source: str) -> Dict:
    """Change the recorder. It never touches trading, so an agent may change it too. Read and
    written as one step, so of two changes at once neither is lost."""
    from . import trader
    with state.exclusive(FILE):
        old = load()
        rule = validate({**old["rule"], **(change or {})})
        state.write_json(FILE, {**rule, "set_by": source, "set_at": int(time.time())})
        trader._journal("book_record_set", old=old["rule"], new=rule, source=source)
    return status()


def _state() -> Dict:
    s = state.read_json(STATE_FILE, {})
    return s if isinstance(s, dict) else {}


def _save_state(s: Dict) -> None:
    try:
        state.write_json(STATE_FILE, s)
    except OSError:
        pass


def requests_per_day(markets: int, every_minutes: int = 60) -> Dict:
    snaps = int(markets) * (1440 // int(every_minutes))
    return {"book_reads": snaps, "hours_reads_at_most": 2 * int(markets), "total_at_most": snaps + 2 * int(markets)}


def size_on_disk() -> int:
    root = state.home() / FOLDER
    total = 0
    if root.exists():
        for dp, _dn, fn in os.walk(root):
            for f in fn:
                try:
                    total += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
    return total


def size_estimate(markets: int = 50, every_minutes: int = 60) -> Dict:
    """MB a year, from a made-up year of rows written and compressed the way the recorder does."""
    row = {c: "" for c in COLUMNS}
    row.update({"known_ms": "1798362301000", "seq": "486540378", "session": "always", "bid": "49716.0",
                "ask": "49717.0", "mid": "49716.5", "spread_bps": "0.201"})
    for i, bp in enumerate(orderbook.BANDS_BPS):
        row[f"bid_{bp}"] = f"{123456.78 * (i + 1):.2f}"
        row[f"ask_{bp}"] = f"{98765.43 * (i + 1):.2f}"
    row.update({"levels_bid": "260", "levels_ask": "189"})
    n = 24 * 31 * (60 // every_minutes)
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS)
    w.writeheader()
    x = 12345
    for k in range(n):
        # made-up numbers that move from row to row the way real ones do, so compression is not flattered
        x = (1103515245 * x + 12345) % 2 ** 31
        r = x / 2 ** 31
        px = 49716.0 * (1 + (r - 0.5) * 0.02)
        row["known_ms"] = str(1798362301000 + k * 3_600_000 + int(r * 900))
        row["seq"] = str(486540378 + k * 9000 + int(r * 40))
        row.update({"bid": f"{px:.1f}", "ask": f"{px + 1 + r * 3:.1f}", "mid": f"{px + 0.5 + r * 1.5:.2f}",
                    "spread_bps": f"{(1 + r * 3) / px * 1e4:.3f}"})
        for i, bp in enumerate(orderbook.BANDS_BPS):
            row[f"bid_{bp}"] = f"{123456.78 * (i + 1) * (0.5 + r):.2f}"
            row[f"ask_{bp}"] = f"{98765.43 * (i + 1) * (1.5 - r):.2f}"
        row.update({"levels_bid": str(200 + int(r * 90)), "levels_ask": str(150 + int(r * 70))})
        w.writerow(row)
    raw = buf.getvalue().encode()
    gz = gzip.compress(raw)
    per_year_raw = len(raw) * 12 / 1e6
    per_year_gz = len(gz) * 11 / 1e6 + len(raw) / 1e6   # eleven finished months, one open
    return {"mb_per_market_year_raw": round(per_year_raw, 2), "mb_per_market_year": round(per_year_gz, 2),
            "mb_per_year": round(per_year_gz * markets, 1), "markets": markets}


def status() -> Dict:
    ld = load()
    rule = ld["rule"]
    st = _state()
    named = rule["markets"]
    now_list = named if named is not None else list(st.get("markets_now") or [])
    used = size_on_disk()
    cap_b = rule["size_cap_mb"] * 1_000_000
    warn = None
    if used >= cap_b:
        warn = f"the recorder reached its size cap of {rule['size_cap_mb']:g} MB and stopped saving; raise it or clear old months"
    elif used >= WARN_SHARE * cap_b:
        warn = f"the recorder uses {used / 1e6:.1f} MB, over 80% of its {rule['size_cap_mb']:g} MB cap"
    n = len(now_list)
    req = requests_per_day(n, rule["every_minutes"])
    if not rule["on"]:
        says = "The book recorder is off: it reads and saves nothing."
    else:
        which = "the markets you named" if named is not None else "the markets your strategies run on"
        says = (f"The book recorder is on for {which} ({n}): one snapshot each every {rule['every_minutes']} minutes "
                f"while the dashboard runs, about {req['total_at_most']} requests a day.")
    paused = st.get("paused_until")
    if isinstance(paused, (int, float)) and paused > time.time():
        says += f" Paused until {ratelimit.until_text(paused)}: {st.get('paused_why') or 'the venue asked us to wait'}."
    return {**rule, "markets_now": now_list, "markets_from": "named" if named is not None else "strategies",
            "problem": ld["problem"], "says": says, "requests_per_day": req, "size_bytes": used,
            "size_mb": round(used / 1e6, 3), "size_warning": warn, "retention_months": rule["keep_months"],
            "last": st.get("last") or {}, "last_error": st.get("last_error"),
            "paused_until": paused if isinstance(paused, (int, float)) and paused > time.time() else None,
            "estimate": size_estimate(max(n, 1), rule["every_minutes"]),
            "open_interest": "not recorded: the order book read does not carry it",
            "read_back": "book_record.history(source, market, start_ms, end_ms): rows with known_ms, the time each was known"}


# ---------------------------------------------------------------- files

def _month(ms: int) -> str:
    return time.strftime("%Y-%m", time.gmtime(ms / 1000))


def _dir(source: str, market: str) -> Path:
    return state.home() / FOLDER / _safe(source) / _safe(market)


def _write(source: str, market: str, row: Dict) -> None:
    d = _dir(source, market)
    d.mkdir(parents=True, exist_ok=True)
    month = _month(int(row["known_ms"]))
    path = d / f"{month}.csv"
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({c: ("" if row.get(c) is None else row.get(c)) for c in COLUMNS})
    if new:
        _compress_finished(d, month)


def _compress_finished(d: Path, current: str) -> None:
    for p in d.glob("*.csv"):
        if p.stem < current:
            try:
                gz = p.with_suffix(".csv.gz")
                with open(p, "rb") as src, gzip.open(gz, "wb") as dst:
                    dst.write(src.read())
                p.unlink()
            except OSError:
                pass


def _prune(keep_months: int, now_ms: int) -> None:
    root = state.home() / FOLDER
    if not root.exists():
        return
    y, m = (int(x) for x in _month(now_ms).split("-"))
    k = y * 12 + (m - 1) - keep_months
    oldest = f"{k // 12:04d}-{k % 12 + 1:02d}"
    for p in list(root.glob("*/*/*.csv*")):
        if p.name[:7] < oldest:
            try:
                p.unlink()
            except OSError:
                pass


def _num(x: str) -> Optional[float]:
    if x in (None, ""):
        return None
    try:
        v = float(x)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def history(source: str, market: str, start_ms: Optional[int] = None, end_ms: Optional[int] = None) -> Dict:
    """The recorded snapshots and gaps of one market, oldest first. Every row has ``known_ms``,
    when the snapshot was read; use only rows with ``known_ms`` at or before the moment a test
    stands at."""
    d = _dir(source, market)
    rows: List[Dict] = []
    gaps: List[Dict] = []
    if not d.exists():
        return {"rows": rows, "gaps": gaps}
    files = sorted(d.glob("*.csv*"), key=lambda p: p.name)
    for p in files:
        month = p.name[:7]
        if start_ms is not None and month < _month(start_ms):
            continue
        if end_ms is not None and month > _month(end_ms):
            continue
        try:
            opener = gzip.open if p.suffix == ".gz" else open
            with opener(p, "rt", newline="") as f:
                for r in csv.DictReader(f):
                    k = _num(r.get("known_ms"))
                    if k is None:
                        continue
                    k = int(k)
                    if (start_ms is not None and k < start_ms) or (end_ms is not None and k > end_ms):
                        continue
                    if r.get("gap"):
                        to = _num(r.get("gap_to_ms"))
                        gaps.append({"from_ms": k, "to_ms": int(to) if to is not None else k, "why": r["gap"]})
                        continue
                    out = {"known_ms": k, "seq": _num(r.get("seq")), "session": r.get("session") or None}
                    for c in COLUMNS[3:20]:
                        out[c] = _num(r.get(c))
                    rows.append(out)
        except (OSError, EOFError, csv.Error):
            gaps.append({"from_ms": None, "to_ms": None, "why": f"{p.name} could not be read"})
    rows.sort(key=lambda r: r["known_ms"])
    return {"rows": rows, "gaps": gaps}


# ---------------------------------------------------------------- the recorder

def slot_start(now_ms: int, every_minutes: int) -> int:
    step = every_minutes * 60_000
    return now_ms - now_ms % step


def _key(src: str, mkt: str) -> str:
    return f"{src}:{mkt}"


def choose_markets(rule: Dict, from_strategies: Iterable[Tuple[str, str]]) -> List[Tuple[str, str]]:
    if rule["markets"] is not None:
        return [parse_market(x) for x in rule["markets"]][: rule["cap"]]
    seen = sorted({(s, m) for s, m in from_strategies if orderbook.has_book(s) and m})
    return seen[: rule["cap"]]


class Recorder:
    """Called by the dashboard's own thread (``tick``), which sleeps the answer. Holds no lock."""

    def __init__(self, reader: Callable[..., Dict] = orderbook.read, clock: Callable[[], float] = time.time):
        self.read = reader
        self.clock = clock

    def tick(self, from_strategies=()) -> float:
        """Do at most one snapshot that is due and return how long to sleep before the next look.
        ``from_strategies`` is the (source, market) list, or a callable giving it (asked only while
        the recorder is on)."""
        ld = load()
        rule = ld["rule"]
        if not rule["on"]:
            return 60.0
        if callable(from_strategies):
            from_strategies = from_strategies()
        st = _state()
        now = self.clock()
        now_ms = int(now * 1000)
        markets = choose_markets(rule, from_strategies)
        st["markets_now"] = [_key(s, m) for s, m in markets]
        paused = st.get("paused_until")
        if isinstance(paused, (int, float)) and paused > now:
            _save_state(st)
            return min(60.0, paused - now + 1)
        if size_on_disk() >= rule["size_cap_mb"] * 1_000_000:
            st["last_error"] = "size cap reached: nothing is saved"
            _save_state(st)
            return 300.0
        step_ms = rule["every_minutes"] * 60_000
        slot = slot_start(now_ms, rule["every_minutes"])
        last = st.setdefault("last", {})
        ticked = st.get("tick_ms")
        st["tick_ms"] = now_ms
        # it was running at this slot's time when its previous look came before the slot plus the
        # give-up time, and not a whole slot before (a dashboard closed for hours was not running)
        was_running = isinstance(ticked, int) and slot - step_ms < ticked
        late = now - slot / 1000 > GIVE_UP_S
        for i, (src, mkt) in enumerate(markets):
            k = _key(src, mkt)
            done = last.get(k)
            if isinstance(done, int) and done >= slot:
                continue
            if isinstance(done, int) and done < slot - step_ms:
                # missed slots while the dashboard was closed (or the recorder was off): one gap row
                first = done + step_ms
                to = slot - step_ms
                if (to - first) // step_ms <= MAX_GAP_SLOTS:
                    _write(src, mkt, {"known_ms": first, "gap": "not running", "gap_to_ms": to})
                last[k] = done = to
            if late:
                # too late for this slot's fixed time: a gap when the recorder knew this market and
                # missed it; a market seen for the first time just starts at the next slot
                tried = (st.get("tried") or {}).get(k) == slot
                if isinstance(done, int) or tried:
                    why = ("busy: no request room before the snapshot was too late" if (was_running or tried)
                           else "not running")
                    _write(src, mkt, {"known_ms": slot, "gap": why, "gap_to_ms": slot})
                last[k] = slot
                continue
            due = slot / 1000 + OFFSET_S + i * SPACING_S
            if now < due:
                _save_state(st)
                return max(1.0, min(60.0, due - now))
            self._one(src, mkt, slot, st)
            _save_state(st)
            return 1.0
        _prune(rule["keep_months"], now_ms)
        _save_state(st)
        nxt = (slot + step_ms) / 1000 + OFFSET_S
        return max(1.0, min(60.0, nxt - now))

    def _one(self, src: str, mkt: str, slot: int, st: Dict) -> None:
        k = _key(src, mkt)
        try:
            bk = self.read(src, mkt, timeout_s=READ_TIMEOUT_S, keep_tokens=KEEP_TOKENS)
        except orderbook.BudgetBusy as e:
            st["last_error"] = str(e)[:160]
            st["tried"] = {**{a: b for a, b in (st.get("tried") or {}).items() if b == slot}, k: slot}
            return                # not written: tried again on the next tick, until GIVE_UP_S
        except orderbook.BookUnreadable as e:
            why = str(e)[:160]
            until = getattr(e, "until", None) if isinstance(e, orderbook.RateLimited) else None
            if isinstance(e, orderbook.RateLimited):
                until = until or (self.clock() + 300)
                st["paused_until"] = until
                st["paused_why"] = why
            _write(src, mkt, {"known_ms": slot, "gap": ("rate limited: " if until else "") + why, "gap_to_ms": slot})
            st["last"][k] = slot
            st["last_error"] = why
            return
        except Exception as e:  # noqa: BLE001 - a failure here never reaches trading
            _write(src, mkt, {"known_ms": slot, "gap": str(e)[:160] or type(e).__name__, "gap_to_ms": slot})
            st["last"][k] = slot
            return
        if bk.get("stale"):
            _write(src, mkt, {"known_ms": bk["read_ms"], "gap": f"stale: {bk.get('stale_why')}", "gap_to_ms": bk["read_ms"]})
        else:
            _write(src, mkt, {"known_ms": bk["read_ms"], "seq": bk.get("seq"), "session": bk.get("session"),
                              **orderbook.summary(bk), "open_interest": None})
        st["last"][k] = slot
        st["last_error"] = None
