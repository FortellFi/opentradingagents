"""The event calendar, and the optional rule that opens no new trades around big scheduled news.

Three US releases move markets on a known schedule: consumer prices (CPI) and the jobs report
from the Bureau of Labor Statistics, at 08:30 US Eastern, and the Fed's rate decision (FOMC), at
14:00 US Eastern. This module holds when they were and will be, and a rule built on them.

**The calendar.** A small file ships with the code (``eventdata/us.json``): every date read from
the official pages, past and announced, with ``covered_from`` and ``covered_to`` per kind, so a
backtest works offline. Nothing in it is inferred. A refresh from the official feeds (the Data
page's two sources, :mod:`providers.fed_calendar` and :mod:`providers.bls_calendar`) runs only
from a command the person or their agent ran, with the source switched on; it is kept in the app
home as ``event_calendar.json``. A refresh replaces only dates still to come: a past date stays
what really happened (the late 2025 government shutdown moved several releases; the file holds the
dates they really came out). A moment the calendar does not cover is unknown, and unknown is never
read as "no event".

Times are US Eastern and turned into UTC with the right daylight saving: through ``zoneinfo`` when
the system has its data, else through the US rule written out here (second Sunday of March to the
first Sunday of November since 2007).

**The rule** ("event pause"). The person's own setting, OFF by default: no new trades from N hours
before to M hours after chosen kinds of events, optionally only on some asset classes. When it is
switched on the suggested window is 4 hours before and 1 hour after. A strategy may opt in on its
own in ``strategy.md``::

    event_pause: true            # the person's window, or the suggested one when theirs is off
    event_pause:                 # or its own
      kinds: [us-cpi, us-fomc]
      before_hours: 6
      after_hours: 2

When both apply, the stricter of the two holds: every kind of either, the longer hours of each.

Only new entries are held. Exits, stops, targets and open positions are never touched. A held
entry is refused with one plain sentence that names the event and when entries resume; it is not
queued or sent later. The decision time is the candle close the signal was made on, the same in
the backtest, paper, the practice run and live (:func:`check` for the trader, :func:`gate_for` for
the backtester), so the two cannot disagree. A real entry sent later than that is checked again
at the moment it goes out (:func:`mark_sending`): an approval that waited, a second try after a
passing fault, a signal found when the app was back on, or one that a slow price source brought
late. The pause then holds it when it covers the signal's moment or the moment of sending.

Who may change it: the person's agent may make it stricter (switch it on, add kinds, widen hours,
add asset classes). Loosening is the person's, on the dashboard page, as with the other limits.
Stored in ``event_pause.json`` in the app home.
"""
import calendar as _cal
import datetime as _dt
import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import certs, state

#: The kinds of events, in the order they are shown.
KINDS = ("us-cpi", "us-jobs", "us-fomc")
KIND_WORDS = {"us-cpi": "US consumer prices (CPI)", "us-jobs": "the US jobs report", "us-fomc": "the Fed rate decision (FOMC)"}
CLASS_WORDS = {"us_equity": "US stocks", "etf": "ETFs", "index": "indices", "commodity": "commodities", "fx": "FX"}
SHIPPED = Path(__file__).parent / "eventdata" / "us.json"
REFRESHED = "event_calendar.json"
RULE_FILE = "event_pause.json"
SUGGESTED = {"before_hours": 4.0, "after_hours": 1.0}
MAX_HOURS = 72.0
USER_SOURCE = "dashboard"
PAGE_ONLY = "that is the user's own choice: they make it on the dashboard page (Your profile)"
APPLIES = ("New entries only, at the candle close the signal was made on, in the backtest, paper, "
           "the practice run and live. Open positions, stops, targets and exits are never touched; a "
           "held entry is not queued or sent later. A live entry that goes out late is checked again when it is sent.")
_HOUR_MS = 3_600_000
#: An entry sent within this many seconds of its candle's close is on time and is decided at that close
#: alone, as in the backtest. It covers a normal poll of a price source and the read of an order book.
ON_TIME_S = 120.0
#: Said first when only the second look, at the moment of sending, holds an entry.
CAME_NEAR = "The event came near while this entry waited, so it was not sent"
#: What the rule does at a moment the calendar has no dates for. Shown with the setting and the coverage.
WHEN_UNKNOWN = ("Where the calendar has no dates (before its first covered day, or after its last), or cannot be "
                "read, an event then is unknown, never read as no event: while the event pause applies, a new entry there is "
                "held with a sentence saying so, until the calendar is refreshed or the pause is changed on the "
                "dashboard page.")
#: The phrase every held-entry sentence carries, so a refusal is grouped and found by it.
PHRASE = "around a scheduled event"


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _g(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def fmt_utc(ms: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(ms) // 1000))


def iso_utc(ms: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ms) // 1000))


# ------------------------------------------------------------------ US Eastern to UTC

def _nth_sunday(y: int, m: int, n: int) -> _dt.date:
    first = _dt.date(y, m, 1)
    return first + _dt.timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))


def _last_sunday(y: int, m: int) -> _dt.date:
    last = _dt.date(y, m, _cal.monthrange(y, m)[1])
    return last - _dt.timedelta(days=(last.weekday() + 1) % 7)


def _rule_is_dst(local: _dt.datetime) -> bool:
    """Daylight saving in US Eastern by the written rule (02:00 local on the switch days)."""
    y = local.year
    if y >= 2007:
        start, end = _nth_sunday(y, 3, 2), _nth_sunday(y, 11, 1)
    elif y >= 1987:
        start, end = _nth_sunday(y, 4, 1), _last_sunday(y, 10)
    else:
        raise ValueError("US Eastern times before 1987 are not supported")
    return (_dt.datetime(start.year, start.month, start.day, 2) <= local
            < _dt.datetime(end.year, end.month, end.day, 2))


def eastern_to_utc_ms_rule(local: _dt.datetime) -> int:
    off = 4 if _rule_is_dst(local) else 5
    return int(_cal.timegm((local + _dt.timedelta(hours=off)).timetuple())) * 1000


def eastern_to_utc_ms(local: _dt.datetime) -> Tuple[int, str]:
    """``(utc ms, how)`` for a naive US Eastern time. ``how`` is ``zoneinfo`` or ``US rule``."""
    try:
        from zoneinfo import ZoneInfo   # Python 3.9+; its data can be missing (Windows, slim images)
        z = ZoneInfo("America/New_York")
        aware = local.replace(tzinfo=z)
        return int(aware.timestamp() * 1000), "zoneinfo"
    except Exception:  # noqa: BLE001 - no zone data: the written US rule
        return eastern_to_utc_ms_rule(local), "US rule"


def _local(date_s: str, hm: str) -> _dt.datetime:
    y, m, d = (int(x) for x in date_s.split("-"))
    hh, mm = (int(x) for x in hm.split(":"))
    return _dt.datetime(y, m, d, hh, mm)


# ------------------------------------------------------------------ the calendar

_CACHE: Dict[str, Any] = {"key": None, "cal": None}
_CACHE_LOCK = threading.Lock()


def _read_json(p: Path) -> Optional[Dict]:
    try:
        data = json.loads(p.read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _shipped_events(kinds: Dict[str, Dict]) -> List[Dict]:
    """The shipped file's dates (one line per year, ``"2026": "01-13 02-13 ..."``) as one row per
    event. A past release links its own page, a date to come the schedule it is on."""
    out: List[Dict] = []
    for k, info in kinds.items():
        for st in ("released", "scheduled", "tentative"):
            for year, days in (info.get(st) or {}).items():
                for md in days.split():
                    mm, dd = md.split("-")
                    date = f"{year}-{md}"
                    note = (info.get("date_notes") or {}).get(date)
                    out.append({"kind": k, "date": date, "status": st,
                                "url": (info["released_url"].format(yyyy=year, mm=mm, dd=dd) if st == "released"
                                        else info["source_url"]),
                                **({"note": note} if note else {})})
    return out


def _build(raw: Dict, refreshed: Optional[Dict]) -> Dict:
    """The calendar ready to query: kinds with coverage in UTC ms, and events sorted by time."""
    kinds_raw = dict(raw.get("kinds") or {})
    events_raw = _shipped_events(kinds_raw)
    meta: Dict[str, Dict] = {}
    if refreshed:
        # the copy read later wins, per kind: an update that ships newer dates is not hidden by an
        # older refresh
        newer = {k: v for k, v in (refreshed.get("kinds") or {}).items() if isinstance(v, dict)
                 and time.strftime("%Y-%m-%d", time.gmtime(v.get("refreshed_at") or 0)) >= str(raw.get("checked_at"))}
        for k, v in newer.items():
            if k in kinds_raw:
                kinds_raw[k] = {**kinds_raw[k], **{x: v[x] for x in ("covered_to", "refreshed_at", "refreshed_from")
                                                   if x in v}}
        if isinstance(refreshed.get("events"), list):
            events_raw = ([e for e in events_raw if e.get("kind") not in newer]
                          + [e for e in refreshed["events"] if e.get("kind") in newer])
    how_used = set()
    kinds: Dict[str, Dict] = {}
    for k in KINDS:
        info = kinds_raw.get(k)
        if not info:
            continue
        cf, h1 = eastern_to_utc_ms(_local(info["covered_from"], "00:00"))
        ct, h2 = eastern_to_utc_ms(_local(info["covered_to"], "23:59"))
        how_used |= {h1, h2}
        kinds[k] = {**info, "covered_from_ms": cf, "covered_to_ms": ct + 59_999}
    events: List[Dict] = []
    for e in events_raw:
        k = e.get("kind")
        if k not in kinds:
            continue
        info = kinds[k]
        hm = e.get("local_time") or info["local_time"]
        at, how = eastern_to_utc_ms(_local(e["date"], hm))
        how_used.add(how)
        events.append({
            "id": f"{k}-{e['date']}", "kind": k, "name": info["name"], "country": info["country"],
            "importance": info["importance"], "date": e["date"], "local_time": f"{hm} US Eastern",
            "at_ms": at, "at_utc": iso_utc(at), "status": e.get("status") or "scheduled",
            "source": info["source"], "source_url": e.get("url") or info["source_url"],
            **({"note": e["note"]} if e.get("note") else {})})
    events.sort(key=lambda x: (x["at_ms"], x["kind"]))
    for k, info in kinds.items():
        meta[k] = info
    return {"kinds": meta, "events": events, "times_by": sorted(how_used),
            "checked_at": raw.get("checked_at")}


def calendar() -> Dict:
    """The calendar in force: the shipped file, with the refreshed copy in the app home over it.
    Read from local files only and kept in memory until either file changes. Never a network call."""
    rp = state.home() / REFRESHED
    try:
        key = (os.path.getmtime(SHIPPED), os.path.getmtime(rp) if rp.exists() else None, str(rp))
    except OSError:
        key = None
    with _CACHE_LOCK:
        if key is not None and _CACHE["key"] == key and _CACHE["cal"] is not None:
            return _CACHE["cal"]
    raw = _read_json(SHIPPED)
    if raw is None:
        raise ValueError("the shipped event calendar could not be read")
    problem = None
    try:
        copy = _read_json(rp) if rp.exists() else {}
        if copy is None:
            raise ValueError("not JSON")
        cal = _build(raw, copy)
    except (AttributeError, KeyError, TypeError, ValueError):   # the shipped dates, and it is said
        cal = _build(raw, None)
        problem = (f"The refreshed dates ({REFRESHED}) could not be read, so the dates that came with "
                   f"opentradingagents are used. Refresh them again: opentradingagents events --refresh")
    cal["problem"] = problem
    with _CACHE_LOCK:
        _CACHE.update(key=key, cal=cal)
    return cal


#: From this many days before a kind's last covered day, every reader says the dates are ending.
WARN_DAYS = 60
_SOURCE_OF = {"us-cpi": "us-events-bls", "us-jobs": "us-events-bls", "us-fomc": "us-events-fed"}


def ending_soon(now_ms: Optional[int] = None, cal: Optional[Dict] = None, kinds=None) -> List[Dict]:
    """A warning per kind whose dates end within :data:`WARN_DAYS` (or have ended), so nobody is
    surprised when the event pause starts holding every entry there as unknown."""
    cal = cal or calendar()
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    out = []
    for k in kinds or KINDS:
        info = cal["kinds"].get(k)
        if not info:
            continue
        left = info["covered_to_ms"] - now_ms
        if left > WARN_DAYS * 86_400_000:
            continue
        day = info["covered_to"]
        when = (f"end on {day}, in {max(0, int(left // 86_400_000))} days" if left > 0 else f"ended on {day}")
        out.append({"kind": k, "ends": day, "days_left": int(left // 86_400_000),
                    "says": (f"The {info['name']} dates {when}: after that, the event pause holds every new entry "
                             f"as unknown. Switch on {_SOURCE_OF[k]} in Data and run `opentradingagents events "
                             f"--refresh`, or update opentradingagents for a newer calendar.")})
    return out


def not_applied_note(strategy: Any, symbols) -> Optional[str]:
    """For the runs that do not apply the event pause (pooled and rank-the-markets backtests): one
    sentence when the person's rule or the strategy asks for it, so it is never silently ignored."""
    person = load_rule()["rule"]
    asks = bool(getattr(strategy, "event_pause", None)) or any(
        effective(person, None, s) is not None for s in (symbols or [None]))
    if not asks:
        return None
    return ("The event pause is not applied in this kind of run (pooled or ranked markets): its entries "
            "around scheduled events were taken as usual. Backtest one market with --symbol to see it applied.")


def coverage(cal: Optional[Dict] = None) -> List[Dict]:
    cal = cal or calendar()
    out = []
    for k in KINDS:
        info = cal["kinds"].get(k)
        if not info:
            continue
        n = sum(1 for e in cal["events"] if e["kind"] == k)
        out.append({"kind": k, "name": info["name"], "source": info["source"],
                    "source_url": info["source_url"], "covered_from": iso_utc(info["covered_from_ms"]),
                    "covered_to": iso_utc(info["covered_to_ms"]), "covered_from_ms": info["covered_from_ms"],
                    "covered_to_ms": info["covered_to_ms"], "events": n,
                    "covered_to_day": info.get("covered_to"), "covered_from_day": info.get("covered_from"),
                    "refreshed_at": info.get("refreshed_at"),
                    # when these dates were last read from the official pages: a refresh, else the shipped copy
                    "checked_day": (time.strftime("%Y-%m-%d", time.gmtime(info["refreshed_at"]))
                                    if info.get("refreshed_at") else cal.get("checked_at")), "notes": list(info.get("notes") or []),
                    "says": (f"{info['name']}: every release from {info['covered_from']} to "
                             f"{info['covered_to']} is known; outside that a moment is unknown, "
                             f"never read as no event.")})
    return out


def listing(*, kinds=None, upcoming: int = 10, past: int = 0, now_ms: Optional[int] = None,
            cal: Optional[Dict] = None) -> Dict:
    """The next ``upcoming`` events and the last ``past`` ones, for the CLI and the page."""
    cal = cal or calendar()
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    want = set(kinds or KINDS)
    evs = [e for e in cal["events"] if e["kind"] in want]
    nxt = [e for e in evs if e["at_ms"] >= now_ms][:max(0, upcoming)]
    prev = [e for e in evs if e["at_ms"] < now_ms][-max(0, past):] if past else []
    # a past date that is still only the schedule's (never confirmed by the archive or a refresh)
    prev = [{**e, "confirmed": False} if e["status"] == "scheduled" else e for e in prev]
    says = []
    if nxt:
        says.append(f"Next: {nxt[0]['name']} at {fmt_utc(nxt[0]['at_ms'])} ({nxt[0]['local_time']}).")
    else:
        says.append("No upcoming event is known for these kinds: the calendar ends at "
                    + ", ".join(str(c["covered_to_day"]) for c in coverage(cal) if c["kind"] in want)
                    + ". Refresh it from the Data page sources.")
    warn = ending_soon(now_ms, cal, want)
    if cal.get("problem"):
        warn.insert(0, {"kind": None, "says": cal["problem"]})
    says = [w["says"] for w in warn] + says
    return {"now": iso_utc(now_ms), "upcoming": nxt, "past": list(reversed(prev)), "warnings": warn,
            "coverage": [c for c in coverage(cal) if c["kind"] in want],
            "times_by": cal["times_by"], "says": says}


# ------------------------------------------------------------------ the window

def _window_ms(rule: Dict) -> Tuple[int, int]:
    return int(round(float(rule["before_hours"]) * _HOUR_MS)), int(round(float(rule["after_hours"]) * _HOUR_MS))


def window_at(t_ms: int, rule: Dict, cal: Optional[Dict] = None) -> Optional[Dict]:
    """Whether a new entry decided at ``t_ms`` is held by ``rule`` (``{"kinds", "before_hours",
    "after_hours"}``). None when it is not. Otherwise ``{"held": True, "unknown": bool, "why",
    "events", "resume_ms"}``. The window around an event at E is ``[E - before, E + after)``.
    A moment whose window reaches outside a kind's coverage is unknown and held."""
    cal = cal or calendar()
    before, after = _window_ms(rule)
    kinds = [k for k in rule["kinds"] if k in KINDS]
    t = int(t_ms)
    hits = [e for e in cal["events"] if e["kind"] in kinds and e["at_ms"] - before <= t < e["at_ms"] + after]
    if hits:
        resume = max(e["at_ms"] + after for e in hits)
        moved = True
        while moved:   # a window that starts before the first one ends extends the hold
            moved = False
            for e in cal["events"]:
                if e["kind"] in kinds and e["at_ms"] - before <= resume < e["at_ms"] + after:
                    resume, moved = e["at_ms"] + after, True
        first = hits[0]
        why = (f"No new entries {PHRASE} ({first['name']}, {fmt_utc(first['at_ms'])}); entries resume at "
               f"{fmt_utc(resume)}")
        return {"held": True, "unknown": False, "why": why, "resume_ms": resume,
                "events": [{"id": e["id"], "name": e["name"], "at_utc": e["at_utc"]} for e in hits]}
    gaps = []
    for k in kinds:
        info = cal["kinds"].get(k)
        if info is None or not (info["covered_from_ms"] <= t - after and t + before <= info["covered_to_ms"]):
            gaps.append(k)
    if gaps:
        names = ", ".join(cal["kinds"][k]["name"] if k in cal["kinds"] else k for k in gaps)
        why = (f"No new entries {PHRASE}: the event calendar does not cover {fmt_utc(t)} for {names}, so an "
               f"event then is unknown; refresh the calendar or change the event pause on the dashboard page")
        return {"held": True, "unknown": True, "why": why, "resume_ms": None, "kinds": gaps, "events": []}
    return None


# ------------------------------------------------------------------ the person's rule

def _clean_kinds(kinds) -> List[str]:
    if kinds is None:
        return list(KINDS)
    if isinstance(kinds, str):
        kinds = [x for x in kinds.replace(" ", "").split(",") if x]
    if not isinstance(kinds, (list, tuple)) or not kinds:
        raise ValueError(f"kinds must be a list of {', '.join(KINDS)}")
    bad = [k for k in kinds if k not in KINDS]
    if bad:
        raise ValueError(f"unknown event kind {bad[0]!r}; choose from {', '.join(KINDS)}")
    return [k for k in KINDS if k in kinds]


def _clean_hours(v, name: str) -> float:
    if not (_num(v) and 0 <= float(v) <= MAX_HOURS):
        raise ValueError(f"{name} must be a number of hours from 0 to {MAX_HOURS:g} (got {v!r})")
    return float(v)


def _classes():
    from . import markets
    return tuple(c for c in markets.ASSET_CLASSES if c != "unknown")


def validate_rule(rule) -> Dict:
    """A clean person's rule ``{"on", "kinds", "before_hours", "after_hours", "classes"}``.
    ``classes`` None means every market. Raises ValueError with a plain sentence."""
    if not isinstance(rule, dict):
        raise ValueError("the event pause must be a mapping, e.g. {\"on\": true}")
    on = rule.get("on", False)
    if not isinstance(on, bool):
        raise ValueError("on must be true or false")
    before = _clean_hours(rule.get("before_hours", SUGGESTED["before_hours"]), "before_hours")
    after = _clean_hours(rule.get("after_hours", SUGGESTED["after_hours"]), "after_hours")
    if on and before + after <= 0:
        raise ValueError("a window of 0 hours before and 0 after holds nothing: give some hours, or switch it off")
    classes = rule.get("classes")
    if classes is not None:
        if isinstance(classes, str):
            classes = [x for x in classes.replace(" ", "").split(",") if x]
        allowed = _classes()
        if classes in ([], ["all"]):
            classes = None
        elif not isinstance(classes, (list, tuple)) or any(c not in allowed for c in classes):
            raise ValueError(f"classes must be 'all' or a list of {', '.join(allowed)}")
        else:
            classes = [c for c in allowed if c in classes]
    return {"on": on, "kinds": _clean_kinds(rule.get("kinds")), "before_hours": before,
            "after_hours": after, "classes": classes}


DEFAULT = {"on": False, "kinds": list(KINDS), **SUGGESTED, "classes": None}


def load_rule() -> Dict:
    """``{"rule", "is_default", "set_by", "set_at", "problem"}``. Never raises. A file that cannot
    be read holds entries the safe way: on, every kind, the suggested window, and says why."""
    p = state.home() / RULE_FILE
    base = {"rule": dict(DEFAULT), "is_default": True, "set_by": None, "set_at": None, "problem": None}
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text())
        rule = validate_rule(raw)
    except Exception as e:  # noqa: BLE001 - a bad file holds, never opens
        return {**base, "rule": {**DEFAULT, "on": True},
                "problem": f"{RULE_FILE} could not be read ({str(e)[:120]}), so the event pause is on with the "
                           f"suggested window until it is set again on the dashboard page"}
    return {"rule": rule, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def describe(rule: Dict) -> str:
    if not rule.get("on"):
        return "Off: no entry is held for scheduled events."
    names = ", ".join(KIND_WORDS[k] for k in rule["kinds"])
    where = "every market" if not rule.get("classes") else ", ".join(CLASS_WORDS.get(c, c) for c in rule["classes"])
    return (f"On: no new entries from {_g(rule['before_hours'])} h before to {_g(rule['after_hours'])} h after "
            f"{names}, on {where}.")


def _sample_blocks() -> List[Tuple[str, Optional[Dict]]]:
    """Every kind of strategy the person's rule can reach, for :func:`loosening_reason`: one that
    does not opt in, one that opts in with the defaults (it inherits the person's window, or the
    suggested one while the rule is off), and ones with their own kinds or hours (none, zero or the
    most), so a change that weakens any of them is found."""
    out: List[Tuple[str, Optional[Dict]]] = [("strategies that do not opt in", None),
                                             ("strategies that opt in with the default window",
                                              {"kinds": None, "before_hours": None, "after_hours": None})]
    for kinds in [None] + [[k] for k in KINDS]:
        for before in (None, 0.0, MAX_HOURS):
            for after in (None, 0.0, MAX_HOURS):
                if kinds is None and before is None and after is None:
                    continue
                out.append(("strategies that opt in with their own kinds or hours",
                            {"kinds": kinds, "before_hours": before, "after_hours": after}))
    return out


def _weaker(a: Optional[Dict], b: Optional[Dict]) -> Optional[str]:
    """How the window ``b`` holds less than ``a`` (both from :func:`effective`), or None."""
    if a is None:
        return None
    if b is None:
        return "no pause at all"
    gone = [k for k in a["kinds"] if k not in b["kinds"]]
    if gone:
        return f"no pause for {', '.join(gone)}"
    if b["before_hours"] < a["before_hours"] - 1e-9:
        return f"{_g(b['before_hours'])} h before instead of {_g(a['before_hours'])} h"
    if b["after_hours"] < a["after_hours"] - 1e-9:
        return f"{_g(b['after_hours'])} h after instead of {_g(a['after_hours'])} h"
    return None


def loosening_reason(old: Dict, new: Dict) -> Optional[str]:
    """None when ``new`` holds every entry ``old`` holds, for every kind of strategy and every asset
    class (what each would really get, :func:`effective`); else one plain sentence naming the first
    one that would get a weaker pause. Switching on with a short window, fewer kinds or a class
    filter can weaken a strategy that opted in with the defaults, so it is checked too."""
    for klass in list(_classes()) + ["unknown"]:
        for who, block in _sample_blocks():
            why = _weaker(effective(old, block, None, klass), effective(new, block, None, klass))
            if why:
                return f"{who} on {klass.replace('_', ' ')} markets would get {why}, which loosens the event pause"
    return None


def status(loaded: Optional[Dict] = None) -> Dict:
    ld = loaded or load_rule()
    rule = ld["rule"]
    says = describe(rule)
    if ld["is_default"]:
        says += " This is the default, not yet chosen by you."
    try:   # the day the dates of the chosen events run out
        cal = calendar()
        known_to = min((cal["kinds"][k]["covered_to"] for k in rule["kinds"] if k in cal["kinds"]), default=None)
    except Exception:  # noqa: BLE001 - the setting still shows; now_status says why entries are held
        known_to = None
    return {**rule, "is_default": ld["is_default"], "known_to": known_to,
            "chosen_by_you": (not ld["is_default"]) and ld.get("set_by") == USER_SOURCE,
            "set_by": ld.get("set_by"), "set_at": ld.get("set_at"), "problem": ld.get("problem"),
            "says": says, "applies_to": APPLIES, "when_unknown": WHEN_UNKNOWN, "suggested": dict(SUGGESTED),
            "choices": {"kinds": list(KINDS), "classes": list(_classes()), "max_hours": MAX_HOURS}}


def set_rule(new_rule: Dict, source: str, page: bool = False) -> Dict:
    """Write the person's rule. Without the page it may only get stricter. A switch to on with no
    hours given takes the suggested window. Journalled as ``event_pause_set``."""
    with state.exclusive(RULE_FILE):   # read, judged and written in one step
        old = load_rule()
        merged = {**old["rule"], **{k: v for k, v in new_rule.items() if v is not None}}
        rule = validate_rule(merged)
        why = None if page else page_only_reason(new_rule)
        if why:
            raise ValueError(why)
        state.write_json(RULE_FILE, {**rule, "set_by": source, "set_at": int(time.time())})
    from . import trader   # late: trader imports risk, which imports this module
    trader._journal("event_pause_set", old=old["rule"], new=rule, says=describe(rule), source=source)
    return status()


def page_only_reason(change: Dict, clear: bool = False) -> Optional[str]:
    """Why this change is the user's own step on the page, or None when anyone may make it. Writes
    nothing. The same judgement as :func:`set_rule` and :func:`clear_rule` without the page."""
    old = load_rule()
    if old["problem"]:
        return (f"the event pause in force cannot be read, so a stricter one cannot be told from a looser one; "
                f"{PAGE_ONLY}")
    new = dict(DEFAULT) if clear else validate_rule({**old["rule"], **{k: v for k, v in change.items() if v is not None}})
    why = loosening_reason(old["rule"], new)
    return f"{why}; {PAGE_ONLY}" if why else None


def clear_rule(source: str, page: bool = False) -> Dict:
    """Remove the setting (back to the default, off). The same check as any change: without the
    page it is refused when it weakens any strategy's pause, or when the stored rule cannot be read.
    Journalled as ``event_pause_set`` with the default as the new rule."""
    with state.exclusive(RULE_FILE):
        old = load_rule()
        why = None if page else page_only_reason({}, clear=True)
        if why:
            raise ValueError(why)
        p = state.home() / RULE_FILE
        if p.exists():
            p.unlink()
    from . import trader
    trader._journal("event_pause_set", old=old["rule"], new=dict(DEFAULT), says=describe(DEFAULT) + " Cleared.",
                    source=source)
    return status()


# ------------------------------------------------------------------ a strategy's own block

def validate_block(block: Any) -> List[str]:
    """Errors in a strategy's ``event_pause:`` block (empty when fine)."""
    if block is None or isinstance(block, bool):
        return []
    if not isinstance(block, dict):
        return ["event_pause must be true, false, or a mapping with kinds, before_hours and after_hours"]
    unknown = set(block) - {"kinds", "before_hours", "after_hours"}
    if unknown:
        return [f"event_pause: unknown keys {sorted(unknown)}"]
    try:
        _clean_kinds(block.get("kinds"))
        for k in ("before_hours", "after_hours"):
            if k in block:
                _clean_hours(block[k], f"event_pause.{k}")
    except ValueError as e:
        return [f"event_pause: {e}"]
    return []


def own(block: Any) -> Optional[Dict]:
    """A strategy's block, ready for :func:`effective`: None when it does not opt in, else
    ``{"kinds", "before_hours", "after_hours"}`` with ``None`` for what it leaves to the person."""
    if block is None or block is False:
        return None
    if block is True:
        return {"kinds": None, "before_hours": None, "after_hours": None}
    return {"kinds": _clean_kinds(block["kinds"]) if block.get("kinds") is not None else None,
            "before_hours": float(block["before_hours"]) if block.get("before_hours") is not None else None,
            "after_hours": float(block["after_hours"]) if block.get("after_hours") is not None else None}


SIGNAL_KEY = "event_pause"


def carry(sig: Dict, strategy: Any) -> Dict:
    """Put the strategy's own block on a signal bound for the trader, so an entry, an approval
    decided later and a practice run read the version that made it. Only when it opts in."""
    block = getattr(strategy, "event_pause", None)
    if block:
        sig[SIGNAL_KEY] = block
    return sig


def effective(person: Optional[Dict], block: Optional[Dict], symbol: Optional[str],
              klass: Optional[str] = None) -> Optional[Dict]:
    """The window that holds an entry on ``symbol`` (or on any market of asset class ``klass``),
    the stricter of the person's rule and the strategy's own block, or None when neither applies."""
    applies = []
    if person and person.get("on"):
        classes = person.get("classes")
        if not classes:
            applies.append(person)
        else:
            from . import markets
            if (klass or markets.asset_class(symbol or "")) in classes:
                applies.append(person)
    if block:
        base = person if (person and person.get("on")) else {"kinds": list(KINDS), **SUGGESTED}
        applies.append({"kinds": block.get("kinds") or base["kinds"],
                        "before_hours": block["before_hours"] if block.get("before_hours") is not None
                        else base["before_hours"],
                        "after_hours": block["after_hours"] if block.get("after_hours") is not None
                        else base["after_hours"]})
    if not applies:
        return None
    kinds = [k for k in KINDS if any(k in a["kinds"] for a in applies)]
    return {"kinds": kinds, "before_hours": max(float(a["before_hours"]) for a in applies),
            "after_hours": max(float(a["after_hours"]) for a in applies),
            "from": "both" if len(applies) == 2 else ("strategy" if block else "you")}


# ------------------------------------------------------------------ the checks

def _unread(e: Exception) -> Dict:
    """The hold for a calendar that cannot be read at all: nothing is known, so nothing is opened."""
    return {"held": True, "unknown": True, "resume_ms": None, "events": [], "kinds": list(KINDS),
            "why": f"No new entries {PHRASE}: the event calendar could not be read ({str(e)[:80]})"}


def mark_sending(order: Dict, waited: bool = False) -> Dict:
    """Called for a real entry about to go out, never for a backtest, paper or a practice run. When it
    goes out late, :func:`check` looks at the moment of sending too. ``waited``: it is known to have
    waited (an approval, a second try), however short. Nothing is marked when no rule can apply."""
    if SIGNAL_KEY in order or "decided_ms" in order:
        decided = order.get("decided_ms")
        if waited or (_num(decided) and time.time() * 1000 - decided > ON_TIME_S * 1000):
            order["event_recheck_now"] = True
    return order


def check(order: Dict, ctx: Dict) -> List[str]:
    """The event pause as a refusal for ``risk.check``: empty when no rule applies (so the check is
    unchanged for every strategy without it). Reads the person's rule from ``ctx["event_rule"]``
    (put there by ``Trader._ctx_from``) and the strategy's block and decision time from the order
    (``Trader._size``). Local files only, never the network."""
    person = ctx.get("event_rule")
    eff = effective(person, order.get(SIGNAL_KEY), order.get("symbol"))
    if eff is None:
        return []
    now = ctx.get("now")
    now_ms = int((time.time() if now is None else float(now)) * 1000)
    times = [int(order["decided_ms"])] if _num(order.get("decided_ms")) else [now_ms]
    if order.get("event_recheck_now") and now_ms not in times:
        times.append(now_ms)   # it goes out late (mark_sending): the window may have started since
    try:
        cal = calendar()
    except Exception as e:  # noqa: BLE001 - a calendar that cannot be read holds, never opens
        return [_unread(e)["why"]]
    for i, t in enumerate(times):
        w = window_at(t, eff, cal)
        if w:   # a day the calendar does not cover is not an event that came near: only its own sentence
            return [f"{CAME_NEAR}. {w['why']}" if i and not w["unknown"] else w["why"]]
    return []


def gate_for(strategy: Any, symbol: Optional[str], person: Optional[Dict] = None,
             probe: bool = False) -> Optional[Callable[[int], Optional[Dict]]]:
    """The backtester's form of :func:`check`: a function of the decision time (the signal
    candle's close, ms) that returns the hold or None. None when no rule applies, so a backtest
    of a strategy without it runs exactly the code it ran before. ``person`` defaults to the rule
    in force. ``probe`` gives a gate that never holds (it only marks decision times)."""
    if probe:
        return lambda t: None
    if person is None:
        person = load_rule()["rule"]
    eff = effective(person, getattr(strategy, "event_pause", None), symbol)
    if eff is None:
        return None
    cal = calendar()

    def gate(t_ms: int) -> Optional[Dict]:
        return window_at(t_ms, eff, cal)
    gate.rule = eff   # type: ignore[attr-defined]
    return gate


# ------------------------------------------------------------------ the rule as it stood (records)

_HIST_CACHE: Dict[str, Any] = {"key": None, "hist": None, "taken": None}
#: Journal rows that say an entry was sent, by their signal id.
_ENTERED = ("opened", "open_unknown", "open_unprotected", "open_confirmed")


def _taken(strategy: str, symbol: Optional[str], tf_ms: Optional[int]) -> set:
    """The decision times (ms) of the entries of this strategy and market that were really opened,
    from the trade journal and the open positions."""
    from . import trader
    history()   # fills the cache from the same journal
    with _CACHE_LOCK:
        ids = set(_HIST_CACHE["taken"] or ())
    ids |= {p.get("signal") for p in (state.read_json(trader.POSITIONS, {}) or {}).values() if isinstance(p, dict)}
    head, out = f"{strategy}:{symbol}:".upper(), set()
    for sid in ids:
        if isinstance(sid, str) and sid.upper().startswith(head):
            bar = sid[len(head):].split(":")[0]
            if bar.isdigit():
                out.add(int(bar) + (tf_ms or 0))
    return out


def history() -> List[Tuple[int, Dict]]:
    """The person's rule over time, from the trade journal's ``event_pause_set`` rows: ``[(from_ms,
    rule)]``, oldest first. Before the first row the rule was off (the default). Kept in memory
    until the journal changes. A row whose rule cannot be read counts as on, the safe reading."""
    from . import trader   # late: trader imports risk, which imports this module
    p = state.home() / trader.JOURNAL
    try:
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
    except OSError:
        with _CACHE_LOCK:
            _HIST_CACHE.update(key=None, hist=None, taken=None)
        return []
    with _CACHE_LOCK:
        if _HIST_CACHE["key"] == key:
            return _HIST_CACHE["hist"]
    rows, _ = trader._journal_rows()
    out: List[Tuple[int, Dict]] = []
    for r in rows:
        if r.get("event") != "event_pause_set" or not _num(r.get("at")):
            continue
        try:
            rule = validate_rule(r.get("new") or {})
        except ValueError:
            rule = {**DEFAULT, "on": True}
        out.append((int(float(r["at"]) * 1000), rule))
    out.sort(key=lambda x: x[0])
    taken = {r.get("signal") for r in rows if r.get("event") in _ENTERED and isinstance(r.get("signal"), str)}
    with _CACHE_LOCK:
        _HIST_CACHE.update(key=key, hist=out, taken=taken)
    return out


def gate_on_record(strategy: Any, symbol: Optional[str],
                   hist: Optional[List[Tuple[int, Dict]]] = None) -> Optional[Callable[[int], Optional[Dict]]]:
    """The gate for a record kept over time (paper, the strategy card that mirrors live, the live
    check): the person's rule as it stood at each decision, from :func:`history`, so switching it
    on, changing its hours or switching it off never rewrites a decision made before. A strategy's
    own ``event_pause`` is part of its locked version and applies over the whole track. None when
    the rule was never on and the strategy has no block of its own: the run is exactly as before.

    An entry that was really opened is never held here. The live loop reads a strategy's exit from
    this simulated history, so a live trade missing from it (the pause was off when a second try
    filled, or a refresh moved a date) would never get its exit signal."""
    import bisect
    hist = history() if hist is None else hist
    block = getattr(strategy, "event_pause", None)
    if block is None and not any(r["on"] for _, r in hist):
        return None
    try:
        cal = calendar()
    except Exception as e:  # noqa: BLE001 - this runs the exits too: it holds entries, never stops
        cal, blind = None, _unread(e)
    times = [t for t, _ in hist]
    from . import pauses
    opened = _taken(strategy.name, symbol, pauses._tf_ms(strategy.timeframe))

    def gate(t_ms: int) -> Optional[Dict]:
        if int(t_ms) in opened:
            return None
        i = bisect.bisect_right(times, int(t_ms)) - 1
        eff = effective(hist[i][1] if i >= 0 else None, block, symbol)
        if not eff:
            return None
        return window_at(t_ms, eff, cal) if cal else blind
    gate.rule = None   # type: ignore[attr-defined] - it changes over time: see history()
    return gate


def rule_record(gate) -> Optional[Dict]:
    """What a run records about the rule it ran with."""
    if gate is None or not hasattr(gate, "rule"):
        return None
    if gate.rule is None:
        return {"on": True, "from": "record",
                "says": "The event pause as it stood at each decision: on and off times and hours from the journal."}
    r = gate.rule
    return {"on": True, "kinds": r["kinds"], "before_hours": r["before_hours"], "after_hours": r["after_hours"],
            "from": r.get("from")}


# ------------------------------------------------------------------ splitting trades

def _stats(rs: List[float]) -> Dict:
    n = len(rs)
    if not n:
        return {"trades": 0, "avg_r": None, "total_r": 0.0, "win_rate_pct": None}
    return {"trades": n, "avg_r": round(sum(rs) / n, 3), "total_r": round(sum(rs), 3),
            "win_rate_pct": round(100.0 * sum(1 for r in rs if r > 0) / n, 1)}


FEW = 30


def few_words(n: int) -> Optional[str]:
    if n < FEW:
        return (f"Only {n} trade{'s' if n != 1 else ''} fell inside the window: too few to tell whether the "
                f"rule helps; a difference this small can be luck.")
    return None


def split_trades(trades: List[Dict], rule: Dict, cal: Optional[Dict] = None, bar_ms: Optional[int] = None) -> Dict:
    """Recorded trades split into those decided inside the window and the rest. A trade's
    decision time is ``decided_ts`` when the run kept it, else its entry time (the open of the bar
    after the signal candle, which is that candle's close when the data has no gap). A trade whose
    time the calendar does not cover is counted apart, never as outside."""
    cal = cal or calendar()
    inside, outside, unknown = [], [], []
    for t in trades:
        ts = t.get("decided_ts", t.get("entry_ts"))
        r = t.get("r")
        if not _num(ts) or not _num(r):
            continue
        w = window_at(int(ts), rule, cal)
        (unknown if (w and w["unknown"]) else inside if w else outside).append(float(r))
    out = {"inside": _stats(inside), "outside": _stats(outside), "not_covered": _stats(unknown)}
    words = few_words(len(inside))
    out["says"] = words or (f"{len(inside)} trades inside the window: avg {out['inside']['avg_r']} R against "
                            f"{out['outside']['avg_r']} R outside. Still a backtest: check it forward.")
    return out


# ------------------------------------------------------------------ refresh (network, on request only)

#: How far a known date may move and still be matched by a new date in the feed (a release moved by
#: a shutdown or a holiday), in days. A known date with no such match is a date the feed dropped.
MOVE_DAYS = 45


def _day(d: str) -> _dt.date:
    return _dt.date(*(int(x) for x in d.split("-")))


def merge_kind(kind: str, known: List[Dict], fetched: List[Dict], unreadable: int, now_ms: int,
               old_to: str) -> Dict:
    """Decide what a refresh may change for one kind. Pure: ``known`` are the calendar's events of
    this kind (each with ``date``, ``at_ms``, ``status``, ``source_url``), ``fetched`` the feed's
    dates for it (``date``, ``local_time``, ``status``, ``url``), ``unreadable`` the feed rows for
    it that could not be read.

    Returns ``{"ok": True, "events", "covered_to", "changed"}`` or ``{"ok": False, "why"}``. A
    refusal keeps the old schedule for the kind, whole. The rules:

    * Past dates (before now) are never changed: they are what really happened.
    * Only the range the feed really covers is replaced (its first to its last date); a known date
      after the feed's last one is kept.
    * Refused when the feed has no date to come for the kind, when any of its rows for the kind
      could not be read, or when a known date to come inside the feed's range is missing from the
      feed with no new date within ``MOVE_DAYS`` days that it could have moved to.
    * ``covered_to`` never passes the last date in hand: the later of the old one (whose dates are
      all kept) and the feed's last date."""
    kind_id, kind = kind, KIND_WORDS.get(kind, kind)   # the sentences name it in words
    if unreadable:
        return {"ok": False, "why": f"{unreadable} row{'s' if unreadable != 1 else ''} of the feed for {kind} "
                                    f"could not be read, so its schedule was kept as it was"}
    rows = []
    for f in fetched:
        try:
            at, _ = eastern_to_utc_ms(_local(f["date"], f["local_time"]))
        except (KeyError, ValueError):
            return {"ok": False, "why": f"a date in the feed for {kind} could not be read, so its schedule was kept"}
        rows.append({**f, "at_ms": at})
    future = sorted((r for r in rows if r["at_ms"] >= now_ms), key=lambda r: r["date"])
    if not future:
        return {"ok": False, "why": f"the feed held no date to come for {kind}, so its schedule was kept as it was"}
    lo = min(r["date"] for r in rows)          # the range the feed really covers
    hi = future[-1]["date"]
    in_range = [e for e in known if e["at_ms"] >= now_ms and lo <= e["date"] <= hi]
    new_dates = {r["date"] for r in future}
    missing = sorted(e["date"] for e in in_range if e["date"] not in new_dates)
    extra = sorted(d for d in new_dates if d not in {e["date"] for e in in_range})
    unmatched = []
    for d in missing:   # a dropped date passes only when a new date nearby can be the move
        near = [x for x in extra if abs((_day(x) - _day(d)).days) <= MOVE_DAYS]
        if near:
            extra.remove(min(near, key=lambda x: abs((_day(x) - _day(d)).days)))
        else:
            unmatched.append(d)
    if unmatched:
        return {"ok": False, "why": (f"the feed for {kind} leaves out {', '.join(unmatched[:3])}"
                                     f"{' and more' if len(unmatched) > 3 else ''} with no moved date in its "
                                     f"place, so its schedule was kept as it was")}
    keep = [e for e in known if not (e["at_ms"] >= now_ms and lo <= e["date"] <= hi)]
    out = [{"kind": kind_id, "date": e["date"], "status": e["status"], "url": e["source_url"],
            **({"local_time": e["local_time"].split(" ")[0]} if e.get("local_time") else {}),
            **({"note": e["note"]} if e.get("note") else {})} for e in keep]
    out += [{"kind": kind_id, "date": r["date"], "status": r.get("status") or "scheduled", "url": r.get("url"),
             "local_time": r["local_time"]} for r in future]
    out.sort(key=lambda e: e["date"])
    changed = sorted(set(missing) | {r["date"] for r in future if r["date"] not in {e["date"] for e in in_range}})
    return {"ok": True, "events": out, "covered_to": max(old_to, hi), "changed": changed}


def _feed(sid: str) -> Tuple[Dict[str, List[Dict]], Dict[str, int]]:
    """One feed read, as fetched dates and unreadable row counts per kind. Network: only here."""
    from . import sources
    from .providers import bls_calendar, fed_calendar
    if sid == fed_calendar.SOURCE:
        got = fed_calendar.fetch()
        rows = [{"kind": "us-fomc", "date": m["date"], "local_time": fed_calendar.LOCAL_TIME,
                 "status": m["status"],
                 "url": (fed_calendar.STATEMENT_URL.format(d=m["date"].replace("-", ""))
                         if m.get("statement") else fed_calendar.URL)} for m in got["meetings"]]
        return {"us-fomc": rows}, {"us-fomc": int(got.get("unreadable") or 0)}
    got = bls_calendar.fetch(sources.contact_of(sid))
    by: Dict[str, List[Dict]] = {"us-cpi": [], "us-jobs": []}
    bad = {"us-cpi": 0, "us-jobs": 0}
    for k, n in (got.get("unreadable") or {}).items():
        bad[k] = bad.get(k, 0) + int(n)
    for e in got["events"]:
        if e["tz"] != "eastern":
            bad[e["kind"]] += 1   # this calendar keeps Eastern times; another zone is not guessed
            continue
        by[e["kind"]].append({"kind": e["kind"], "date": e["date"], "local_time": e["local_time"],
                              "status": "scheduled",
                              "url": f"https://www.bls.gov/schedule/news_release/"
                                     f"{'cpi' if e['kind'] == 'us-cpi' else 'empsit'}.htm"})
    return by, bad


def refresh(source_id: Optional[str] = None, now_ms: Optional[int] = None) -> Dict:
    """Read the official feeds of the sources that are switched on (or just ``source_id``) and keep
    what :func:`merge_kind` accepts in the app home. A source that is off makes no request. The
    network read happens before the lock; the lock is held only for the small atomic file write,
    and a kind that was refused keeps its stored schedule untouched."""
    from . import sources
    from .providers import bls_calendar, fed_calendar, polite
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    plan = [(fed_calendar.SOURCE, ("us-fomc",)), (bls_calendar.SOURCE, ("us-cpi", "us-jobs"))]
    if source_id:
        plan = [p for p in plan if p[0] == source_id]
        if not plan:
            raise ValueError(f"unknown event source {source_id!r}")
    results: List[Dict] = []
    accepted: Dict[str, Dict] = {}
    cal = calendar()
    for sid, kinds in plan:
        if not sources.settings_for(sid)["on"]:
            results.append({"source": sid, "ok": False, "skipped": True,
                            "says": f"{sid} is off, so it was not read; switch it on in Data to refresh it"})
            continue
        try:
            by, bad = _feed(sid)
        except (polite.SourceError, ValueError, OSError) as e:
            results.append({"source": sid, "ok": False, **certs.fields(e, limit=300),
                            "says": f"{sid}: {certs.brief(e, 300)}; the schedule was kept as it was"})
            continue
        for k in kinds:
            known = [e for e in cal["events"] if e["kind"] == k]
            m = merge_kind(k, known, by.get(k) or [], bad.get(k, 0), now_ms, cal["kinds"][k]["covered_to"])
            if m["ok"]:
                accepted[k] = m
                results.append({"source": sid, "kind": k, "ok": True, "dates": len(by.get(k) or []),
                                "changed": m["changed"],
                                "says": f"{cal['kinds'][k]['name']}: {len(by.get(k) or [])} dates read, "
                                        f"{len(m['changed'])} changed."})
            else:
                results.append({"source": sid, "kind": k, "ok": False, "says": m["why"]})
    if accepted:
        with state.exclusive(REFRESHED):   # its own lock: trading never waits for it
            cur = _read_json(state.home() / REFRESHED) or {}
            evs = [e for e in cur.get("events") or [] if e.get("kind") not in accepted]
            kinds_meta = dict(cur.get("kinds") or {})
            for k, m in accepted.items():
                evs += m["events"]
                kinds_meta[k] = {"covered_to": m["covered_to"], "refreshed_at": int(time.time())}
            state.write_json(REFRESHED, {"events": evs, "kinds": kinds_meta})   # temp file, then one replace
        with _CACHE_LOCK:
            _CACHE.update(key=None, cal=None)
    return {"results": results, "coverage": coverage(), "says": [r["says"] for r in results]}


# ------------------------------------------------------------------ now, for the page

def now_status(now_ms: Optional[int] = None, symbol: Optional[str] = None) -> Dict:
    """Whether the person's rule holds entries right now, and the next window, with no network."""
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    rule = load_rule()["rule"]
    if not rule["on"]:
        return {"on": False, "held_now": False, "says": "The event pause is off."}
    try:
        cal = calendar()
    except Exception as e:  # noqa: BLE001 - the page still shows the setting, and why it holds
        w = _unread(e)
        return {"on": True, "held_now": True, "unknown_now": True, "now": w, "when_unknown": WHEN_UNKNOWN,
                "calendar_ends": [], "next_window": None, "says": w["why"] + "."}
    w = window_at(now_ms, rule, cal)
    before, _ = _window_ms(rule)
    nxt = next((e for e in cal["events"] if e["kind"] in rule["kinds"] and e["at_ms"] - before > now_ms), None)
    out = {"on": True, "held_now": bool(w), "unknown_now": bool(w and w["unknown"]), "now": w,
           "when_unknown": WHEN_UNKNOWN, "calendar_ends": ending_soon(now_ms, cal, rule["kinds"]),
           "next_window": ({"event": nxt["name"], "at_utc": nxt["at_utc"],
                            "starts_utc": iso_utc(nxt["at_ms"] - before)} if nxt else None)}
    out["says"] = (w["why"] + "." if w else
                   f"No hold now. Next: {nxt['name']} at {fmt_utc(nxt['at_ms'])}; entries hold from "
                   f"{fmt_utc(nxt['at_ms'] - before)}." if nxt else "No hold now, and no later event is known.")
    return out


def held_recently(limit: int = 20) -> List[Dict]:
    """The latest entries this rule refused, from the trade journal (local file only)."""
    from .trader import _journal_rows   # late: trader imports risk, which imports this module
    rows, _ = _journal_rows()
    out = [{k: r.get(k) for k in ("at", "strategy", "symbol", "connection", "signal", "reasons")}
           for r in rows if r.get("event") == "rejected"
           and any(PHRASE in str(x) for x in (r.get("reasons") or []))]
    return out[-limit:]
