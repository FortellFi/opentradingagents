"""What the app has learned from every idea and strategy, from all parts of the dashboard together.

**Records.** One record for each strategy, brought up to date and never added to: a second reading of the
same paper account replaces the first (``records``). Stored as short events, one line each, only when
something changed (``record``, ``idea_memory.jsonl``). ``gather`` reads what the app already has (ideas,
backtests, sceptic, paper with its last 7 and 30 days, trials, live trades, live against its test, refused
signals from What if, parked ideas, screener, events), one source after another. Each can
be switched off, what did not change is not read again, and a file that cannot be read costs only its source.

**Lessons** (``lessons``) are short sentences from fixed templates with their proof. Two kinds, never mixed:

* *From tests*: only why ideas failed and what trading costs. A test never says that a kind works: the same
  old prices were looked at too often.
* *What works*: only from paper and live, prices nobody had seen when the idea was written. The sealed months never
  teach it: the next ideas are judged on nearly the same months, so a lesson from them would open them. Each strategy counts once,
  from ``MIN_NEW`` independent trades on, and paper and live of the same days are one record, not two. A
  group is compared with the overall share by ``ideas.shrunk``, with its range widened for the number of groups.

States: ``early`` (the usual one: cannot be told apart), ``hint`` (it stands out), ``holds`` (``CONFIRM_NEW``
or more NEW strategies, mostly measured after the hint and ``CONFIRM_DAYS`` or more later, say the same), ``over``
(it did, and no longer does). No lesson says to avoid a kind, and none changes a setting.

How often that is luck, in made-up histories whose kinds do not differ, looked at after every 8 strategies: with
80 strategies 3% ever showed a hint and none "holds"; with 160, 14% and 3%. It is slow to see what is real: a
kind that holds up 70% of the time where the others do 35% gave a hint in 17% of histories with 80 strategies
and in 53% with 160. What it cannot see: strategies measured in the same months share the same market, so a
hint can be the weather of those months. That is why "holds" asks for later ones.

**The person's word is final.** An edit, a mute or a delete stays until the evidence changes clearly
(``_changed_clearly``): the lesson turns the other way, or its number moves by half on half as much more evidence.
Lessons written by hand (``lessons.py``) are kept apart, come first, and are never changed here.

All text is data. A lesson holds only our own words, numbers and checked names; nothing an agent, a page or a
news source wrote is copied into one. This module starts nothing, sends nothing and changes no setting.
"""
import json
import math
import re
import statistics
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import ideas, kept, state, stats
from .plain_words import per_dollar, times_risk
from . import lessons as by_hand

FILE = "idea_memory.jsonl"
NOTES = "idea_lessons.json"
SEEN = "idea_memory_state.json"
DAY = 86_400

STATES = ("dropped", "candidate", "trial", "proven", "retired", "parked", "unfinished")
CAUSES = ("no_edge", "costs", "too_few_trades", "one_market", "drop_too_big", "sealed_failed", "duplicate", "does_not_fit")
AVOIDABLE = ("duplicate", "does_not_fit", "costs", "too_few_trades")
KINDS, HOLDS = ("crypto", "stocks", "commodities"), ("hours", "days", "weeks")
#: The sources in the order they are read, and the switch in the settings ("learn_from") each belongs to.
#: None: always read, it is the app's own record of what was tried.
SOURCES: Dict[str, Optional[str]] = {
    "ideas": None, "backtests": "backtests", "sceptic": "backtests", "trials": "paper", "paper": "paper", "live": "live",
    "live_check": "live", "whatif": "whatif", "parked": None, "screener": "screener", "events": "events"}
SECTIONS = ("direction", "tested", "sealed", "paper", "live", "live_check", "sceptic", "refused", "parked", "trial", "goal")
#: Measured on one version of the rules: gone from the record when the version changes.
OF_A_VERSION = ("tested", "sealed", "trial", "live_check", "sceptic")

MIN_NEW = 10            # independent trades on new prices before a strategy counts for "what works"
CONFIRM_NEW, CONFIRM_DAYS = 5, 60
OVER_DAYS = 90          # how long "no longer true" is shown
MIN_FAILED = 10         # failed ideas before a cause is more than "early"
PAPER_AGE = 6 * 3600    # one paper replay a strategy in six hours
CHECK_AGE = DAY         # live against its test replays every pair: once a day
EVERY = 1800
MAX_SECONDS = 180.0

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
_WORD = re.compile(r"[A-Za-z0-9^][A-Za-z0-9 .:/_=^-]{0,63}")
_TF = re.compile(r"\d{1,2}[mhdw]")


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _pct(v: float) -> str:
    return f"{round(v * 100)}%"


def _s(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _month(at: float) -> str:
    return time.strftime("%Y-%m", time.localtime(at))


def _month_words(at: float) -> str:
    return time.strftime("%b %Y", time.localtime(at))


# ================================================================== events and records

def _plain(text: Any, limit: int = 240) -> str:
    s = by_hand._collapse("".join(" " if by_hand._bad_char(c) else c for c in str(text or "")))
    try:
        by_hand._check_secret(s)
    except ValueError:
        return ""
    return s[:limit]


def _tidy(v: Any, depth: int = 0) -> Any:
    """Numbers, yes or no, checked names, and short lists of them. Everything else is left out: a
    record is no place for a sentence somebody wrote."""
    if isinstance(v, bool) or v is None:
        return v
    if _num(v):
        return v if isinstance(v, int) else round(float(v), 4)
    if isinstance(v, str):
        return v if _WORD.fullmatch(v) else None
    if isinstance(v, (list, tuple)) and depth < 2:
        return [x for x in (_tidy(i, depth + 1) for i in v[:24]) if x is not None]
    if isinstance(v, dict) and depth < 3:
        return {k: x for k, x in ((k, _tidy(i, depth + 1)) for k, i in list(v.items())[:40] if isinstance(k, str) and _WORD.fullmatch(k))
                if x is not None}
    return None


_JUDGED = ("trades", "independent_trades", "avg_r", "avg_r_low", "cost_r", "gross_r", "drop_r", "drop_usd", "separate_markets",
           "from", "to", "results_per_month")


def _direction(d: Any) -> Dict:
    d = d if isinstance(d, dict) else {}
    out = {"family": d.get("family") if d.get("family") in ideas.FAMILIES else None, "kind": d.get("kind") if d.get("kind") in KINDS else None,
           "hold": d.get("hold") if d.get("hold") in HOLDS else None,
           "timeframe": d.get("timeframe") if isinstance(d.get("timeframe"), str) and _TF.fullmatch(d["timeframe"]) else None,
           "reason": d.get("reason") if isinstance(d.get("reason"), str) and _NAME.fullmatch(d["reason"]) else None}
    return {k: v for k, v in out.items() if v}


def _from_judge(j: Any) -> Dict:
    """What a record keeps of the judge's answer, for a first test or the sealed months."""
    j = j if isinstance(j, dict) else {}
    out = {k: _tidy(j.get(k)) for k in _JUDGED if _num(j.get(k))}
    if isinstance(j.get("markets"), dict):
        out["markets"] = [m for m in list(j["markets"])[:24] if isinstance(m, str) and _WORD.fullmatch(m)]
    if isinstance(j.get("passed"), bool):
        out["passed"] = j["passed"]
    elif j.get("state") in STATES:
        out["passed"] = j["state"] not in ("dropped", "parked", "unfinished")
    return {**out, "by": "judge"} if out else {}


def _clean(event: Any) -> Tuple[str, Dict]:
    """``(key, event)`` with only known fields. The key is the strategy's name, or ``idea:ID`` for an idea
    that never became one, or ``fact:NAME`` for what is about no strategy."""
    if not isinstance(event, dict):
        raise ValueError("an event is a set of fields")
    name, idea, fact = event.get("strategy"), event.get("idea"), event.get("fact")
    if isinstance(name, str) and _NAME.fullmatch(name):
        key = name
    elif isinstance(idea, str) and _NAME.fullmatch(idea):
        key = f"idea:{idea}"
    elif isinstance(fact, str) and _NAME.fullmatch(fact):
        return f"fact:{fact}", {"value": _tidy(event.get("value"))}
    else:
        raise ValueError("an event needs a strategy's name, or the id of its idea")
    out: Dict[str, Any] = {}
    for k, allowed in (("state", STATES), ("cause", CAUSES), ("source", ("auto", "user"))):
        if event.get(k) in allowed:
            out[k] = event[k]
    judged = event.get("judged")
    if isinstance(judged, dict):
        for k, allowed in (("state", STATES), ("cause", CAUSES)):
            if k not in out and judged.get(k) in allowed:
                out[k] = judged[k]
        out["tested"] = _from_judge(judged)
        if isinstance(judged.get("goal"), dict):
            out["goal"] = {k: _tidy(judged["goal"].get(k)) for k in ("no_edge", "now", "with_idea", "months") if _num(judged["goal"].get(k))}
    if out.get("state") in ("candidate", "trial", "proven") or (event.get("tested") or {}).get("passed") is True:
        out.setdefault("cause", None)
    if isinstance(event.get("sealed"), dict):
        out["sealed"] = _from_judge(event["sealed"])
    if isinstance(event.get("direction"), dict):
        out["direction"] = _direction(event["direction"])
    if isinstance(event.get("parked"), dict):
        out["parked"] = {k: _plain(event["parked"].get(k)) for k in ("why", "change") if event["parked"].get(k)}
    for k in ("tested", "paper", "live", "live_check", "sceptic", "refused", "trial"):
        if k not in out and isinstance(event.get(k), dict):
            out[k] = _tidy(event[k]) or {}
    if isinstance(event.get("cards"), (list, tuple)):
        ids = [c.get("id") if isinstance(c, dict) else c for c in event["cards"][:16]]
        out["cards"] = [c for c in ids if isinstance(c, str) and _NAME.fullmatch(c)]
    if isinstance(event.get("version"), str) and _NAME.fullmatch(event["version"]):
        out["version"] = event["version"]
    return key, {k: v for k, v in out.items() if v not in ({}, [])}


def _merge(rec: Optional[Dict], ev: Dict, at: float) -> Dict:
    """The record after one event. A section is replaced whole, so nothing is ever counted twice."""
    rec = dict(rec or {"first_at": int(at)})
    version = ev.get("version")
    if version and rec.get("version") and version != rec["version"]:
        for k in OF_A_VERSION:
            rec.pop(k, None)
    for k, v in ev.items():
        rec[k] = {**(rec.get(k) or {}), **v} if k == "direction" else v
    if ev.get("state") and ev["state"] not in ("dropped", "retired", "parked") and "cause" not in ev:
        rec["cause"] = None
    if (ev.get("trial") or {}).get("state") in STATES:      # the trial has the last word on what an idea is
        rec["state"] = ev["trial"]["state"]
    rec["at"], rec["first_at"] = max(int(at), rec.get("at") or 0), min(int(at), rec.get("first_at") or int(at))
    return rec


_cache: Dict[str, Tuple] = {}
_cache_lock = threading.Lock()


def _stamp(p) -> Tuple[int, int]:
    try:
        st = p.stat()
        return st.st_size, st.st_mtime_ns
    except OSError:
        return 0, 0


def _load() -> Dict[str, Dict]:
    """Every current record and fact by key. A line that cannot be read is skipped."""
    p = state.home() / FILE
    st = _stamp(p)
    with _cache_lock:
        hit = _cache.get(str(p))
        if hit and hit[0] == st:
            return hit[1]
    out: Dict[str, Dict] = {}
    goals: List[Dict] = []
    if st[0]:
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    key, at, ev = row["key"], float(row["at"]), row["ev"]
                    if not isinstance(key, str) or not isinstance(ev, dict):
                        continue
                    merged = _merge(out.get(key), ev, at)
                    json.dumps(merged)
                except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                    continue
                out[key] = merged
                if isinstance(ev.get("goal"), dict) and _num(ev["goal"].get("now")):
                    goals.append({"at": at, **ev["goal"]})
    out["_goals"] = {"rows": goals}
    with _cache_lock:
        _cache[str(p)] = (st, out)
        if len(_cache) > 4:      # one home in the app; tests have many
            _cache.pop(next(iter(_cache)))
    return out


def _put(events: Iterable[Dict], now: float) -> int:
    """Append what is new in these events. Returns how many lines that were."""
    if state.READ_ONLY:
        return 0
    n = 0
    with state.exclusive(FILE):
        have = dict(_load())
        for e in events:
            try:
                key, ev = _clean(e)
            except ValueError:
                continue
            old = have.get(key)
            if e.get("weak") and old:            # only what is not known yet
                judged = (old.get("tested") or {}).get("by") == "judge"
                d = {k: v for k, v in (ev.get("direction") or {}).items() if k not in (old.get("direction") or {})}
                ev = {k: v for k, v in ev.items() if k not in old and k != "direction" or k == "tested" and not judged
                      or k == "cause" and not judged and "state" not in old}
                ev.update({"direction": d} if d else {})
            at = float(e["at"]) if _num(e.get("at")) else now
            new = _merge(old, ev, at)
            if old and all(new.get(k) == old.get(k) for k in set(new) | set(old) if k not in ("at", "first_at")):
                continue
            kept.append(state.home() / FILE, {"key": key, "at": int(at), "ev": ev})
            have[key] = new
            n += 1
    return n


def record(event: Dict) -> Dict:
    """Write down what happened to one idea or strategy: ``{"strategy" (or "idea"), "at", "version", "source",
    "state", "cause", "direction", "cards", "judged", "sealed", "parked": {"why", "change"}, ...}``. ``judged`` and
    ``sealed`` are the judge's answers as they are. Only what is given changes. Returns the record after it."""
    key, _ = _clean(event)
    _put([event], time.time())
    return _shape(key, _load().get(key) or {})


def _new_prices(rec: Dict) -> Optional[Dict]:
    """The strategy's one result on prices nobody had seen. Live and paper of the same days are the same
    signals, so of pieces that overlap in time only the one with more trades counts."""
    pieces = []
    for src in ("live", "paper"):      # never "sealed": its months judge the next ideas too
        p = rec.get(src) or {}
        n = p.get("independent_trades") if _num(p.get("independent_trades")) else p.get("trades")
        if _num(n) and n > 0 and _num(p.get("avg_r")):
            a, b = p.get("from"), p.get("to")
            pieces.append((float(n), src, float(p["avg_r"]), float(a) if _num(a) else None, float(b) if _num(b) else None))
    used: List[Tuple] = []
    for p in sorted(pieces, key=lambda p: -p[0]):
        clash = any(None in (p[3], p[4], u[3], u[4]) or p[3] < u[4] and u[3] < p[4] for u in used)
        if not clash:
            used.append(p)
    if not used:
        return None
    n = sum(p[0] for p in used)
    avg = sum(p[0] * p[2] for p in used) / n
    return {"trades": int(round(n)), "avg_r": round(avg, 4), "sources": sorted(p[1] for p in used),
            "from": min((p[3] for p in used if p[3]), default=None), "to": max((p[4] for p in used if p[4]), default=None),
            "held_up": (avg > 0) if n >= MIN_NEW else None}


def _shape(key: str, r: Dict) -> Dict:
    d = r.get("direction") or {}
    return {"strategy": None if key.startswith("idea:") else key, "idea": key[5:] if key.startswith("idea:") else None,
            "state": r.get("state"), "cause": r.get("cause"), "source": r.get("source") or "user", "version": r.get("version"),
            "family": d.get("family"), "kind": d.get("kind"), "hold": d.get("hold"), "timeframe": d.get("timeframe"),
            "reason": d.get("reason"), "direction": d, "cards": r.get("cards") or [], "first_at": r.get("first_at"), "at": r.get("at"),
            **{k: r.get(k) for k in SECTIONS if k != "direction"}, "new_prices": _new_prices(r)}


def records() -> List[Dict]:
    """One current record for each strategy or idea, oldest first."""
    rows = [_shape(k, v) for k, v in _load().items() if not k.startswith(("fact:", "_"))]
    return sorted(rows, key=lambda r: (r["first_at"] or 0, r["strategy"] or r["idea"] or ""))


def facts() -> Dict[str, Any]:
    """What is known about no single strategy: refused signals, the last screen, events, live against test."""
    return {k[5:]: v.get("value") for k, v in _load().items() if k.startswith("fact:")}


# ================================================================== the lessons

def _word(dim: str, v: str) -> str:
    if dim == "family":
        return f"{ideas.word(v)} ideas"
    if dim == "kind":
        return f"ideas on {v}"
    return f"ideas held for {v}" if dim == "hold" else f"ideas on {v} candles"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _lesson(id_: str, text: str, st: str, proof: str, source: str, n: int, on: Optional[Dict] = None, value: Optional[float] = None,
            stands: Optional[str] = None, sources: Sequence[str] = (), what: str = "fact") -> Dict:
    return {"id": f"app:{id_}", "text": text, "state": st, "proof": proof, "about": " ".join((on or {}).values()) or None,
            "source": source, "muted": False, "by": "app", "what": what, "on": on or {}, "sources": sorted(set(sources) or {source}),
            "evidence": {"n": n, "value": round(value, 4) if value is not None else None, "stands": stands}}


def _later(new: Dict, since: float) -> bool:
    """Whether most of a result comes from after ``since``. Without dates it counts as later."""
    a, b = new.get("from"), new.get("to")
    return not (_num(a) and _num(b)) or (a + b) / 2 >= since


def _works(recs: List[Dict], history: Dict[str, Dict], now: float) -> List[Dict]:
    """Which kinds held up on new prices. ``history`` ({id: when and on whom a hint began}) is brought up to date."""
    rows = [r for r in recs if (r["new_prices"] or {}).get("held_up") is not None]
    dims = ("family", "kind", "hold")
    groups: Dict[Tuple[str, str], List[Dict]] = {}
    for r in rows:
        for d in dims:
            if r[d] and r[d] != "other":
                groups.setdefault((d, r[d]), []).append(r)
    good = sum(1 for r in rows if r["new_prices"]["held_up"])
    p0 = good / len(rows) if rows else 0.0
    enough = good >= ideas.ENOUGH_PASSES
    out = []
    for (d, v), rs in sorted(groups.items()):
        n, k = len(rs), sum(1 for r in rs if r["new_prices"]["held_up"])
        sh = ideas.shrunk(k, n, p0, len(groups)) if enough or f"works:{d}:{v}" in history else {}      # the draws take time
        edge = min(max(p0, 0.01), 0.99)
        stands = ("above" if sh["wide_low"] > edge else "below" if sh["wide_high"] < edge else None) if enough else None
        id_ = f"works:{d}:{v}"
        h = history.get(id_)
        if h and h.get("over") and now - h["over"] > OVER_DAYS * DAY:
            h = history.pop(id_) and None
        st = "early"
        if stands and (not h or h.get("stands") != stands or h.get("over")):
            h = history[id_] = {"stands": stands, "since": int(now), "of": sorted(str(r["strategy"]) for r in rs)}
        if h:
            fresh = [r for r in rs if str(r["strategy"]) not in h["of"] and _later(r["new_prices"], h["since"])]
            share = sum(1 for r in fresh if r["new_prices"]["held_up"]) / len(fresh) if fresh else None
            same = share is not None and (share > p0 if h["stands"] == "above" else share < p0)
            waited = now - h["since"] >= CONFIRM_DAYS * DAY and len(fresh) >= CONFIRM_NEW
            still = sh["low"] > edge if h["stands"] == "above" else sh["high"] < edge
            if h.get("over") or not still or (waited and not same):
                h["over"], st = h.get("over") or int(now), "over"
            else:
                st, stands = ("holds" if waited and same and stands else "hint"), h["stands"]
        ends = [r["new_prices"][x] for r in rs for x in ("from", "to") if r["new_prices"][x]]
        span = f", {_month_words(min(ends))} to {_month_words(max(ends))}" if ends else ""
        srcs = sorted({s for r in rs for s in r["new_prices"]["sources"]})
        trades = sum(r["new_prices"]["trades"] for r in rs)
        name, over_all = _word(d, v), f"{_pct(p0)} over all"
        if st == "early":
            text = f"{_cap(name)}: {k} of {n} made money after costs on new prices, against {over_all}. Too early to say more."
        elif st == "over":
            text = f"No longer true: {name} once stood out on new prices. Now {k} of {n} made money after costs, against {over_all}."
        else:
            text = f"{_cap(name)} did {'better' if stands == 'above' else 'worse'} than the rest on new prices: {k} of {n} made money after " \
                   f"costs, against {over_all}." + (" So far in one stretch of time only." if st == "hint" else "")
        out.append(_lesson(id_, text, st, f"{_s(n, 'strategy', 'strategies')}, {_s(trades, 'trade')} on new prices ({', '.join(srcs)}){span}. Each strategy counts once.",
                           max(srcs, key=("sealed", "paper", "live").index), n, {d: v}, k / n, stands, srcs, "works"))
    return out


_CAUSE_TEXT = {
    "costs": "{k} of {n} ideas that failed made money before costs and lost it to costs.{more}",
    "too_few_trades": "{k} of {n} ideas that failed opened too few trades to judge.{more}",
    "drop_too_big": "{k} of {n} ideas that failed made money but fell too far on the way.{more}",
    "one_market": "{k} of {n} ideas that failed made their money in one market only.{more}",
    "duplicate": "{k} of {n} ideas that failed were the same bet as a strategy that already exists.{more}",
    "does_not_fit": "{k} of {n} ideas that failed did not fit the account or its venue.{more}",
    "sealed_failed": "{k} of {n} ideas that failed had passed the first test and lost it in the sealed months.{more}",
    "no_edge": "{k} of {n} ideas that failed made nothing even before costs.{more}"}
_CAUSE_NUMBER = {"costs": ("cost_r", " Costs usually took ${v:.2f} of each $1 risked."), "too_few_trades": ("trades", " They usually had {v:.0f}."),
                 "drop_too_big": ("drop_r", " The usual fall was {v:.0f} times what one trade risks.")}


def _causes(recs: List[Dict]) -> List[Dict]:
    failed = [r for r in recs if r["cause"] in CAUSES]
    n = len(failed)
    out: List[Dict] = []
    for cause in CAUSES:
        rs = [r for r in failed if r["cause"] == cause]
        k = len(rs)
        if not k:
            continue
        more, key = "", _CAUSE_NUMBER.get(cause)
        vals = [float((r["tested"] or {})[key[0]]) for r in rs if key and _num((r["tested"] or {}).get(key[0]))]
        if len(vals) >= 3:
            more = key[1].format(v=statistics.median(vals))
        st = "early" if n < MIN_FAILED or k < 3 else "holds" if n >= 3 * MIN_FAILED and k >= 5 else "hint"
        text = _CAUSE_TEXT[cause].format(k=k, n=n, more=more)
        late = failed[-20:]                       # did it stop? 20 failures in a row without it, when it used to be common
        if st == "holds" and n > 20 and not any(r["cause"] == cause for r in late) and (1 - k / (n - 20)) ** 20 < 0.05:
            st, text = "over", f"No longer true: {k} of the first {n - 20} failures had this cause, none of the last 20. " + text
        out.append(_lesson(f"cause:{cause}", text, st, f"{_s(n, 'failed idea')}, each counted once by its main cause.", "backtests", n,
                           {}, k / n, None, what="cause"))
    pairs = [(c, d, v) for c in ("costs", "too_few_trades") for d in ("hold", "timeframe", "kind", "family")
             for v in sorted({r[d] for r in failed if r[d] and r[d] != "other"})]
    for cause, d, v in pairs:
        total = sum(1 for r in failed if r["cause"] == cause)
        rs = [r for r in failed if r[d] == v]
        k = sum(1 for r in rs if r["cause"] == cause)
        if total < ideas.ENOUGH_PASSES or k < 5 or k / len(rs) <= 1.2 * total / n:      # nothing to look at: no draws needed
            continue
        sh = ideas.shrunk(k, len(rs), total / n, len(pairs))
        if sh["wide_low"] <= total / n:
            continue
        what = "Costs were the main cause" if cause == "costs" else "Too few trades was the main cause"
        out.append(_lesson(f"cause:{cause}:{d}:{v}", f"{what} for {k} of {len(rs)} failed {_word(d, v)}, against {_pct(total / n)} over all.",
                           "holds" if len(rs) >= 20 else "hint", f"{_s(len(rs), 'failed idea')} of {n}.", "backtests", len(rs), {d: v}, k / len(rs), "above",
                           what="cause"))
    return out


def _costs(recs: List[Dict], known: Dict) -> List[Dict]:
    by: Dict[Tuple[str, str], List[float]] = {}
    for r in recs:
        c = (r["tested"] or {}).get("cost_r")
        if r["kind"] and r["timeframe"] and _num(c):
            by.setdefault((r["kind"], r["timeframe"]), []).append(float(c))
    out = []
    for (kind, tf), cs in sorted(by.items()):
        mid = statistics.median(cs)
        out.append(_lesson(f"cost:{kind}:{tf}", f"Costs usually took ${mid:.2f} of each $1 risked on {kind} with {tf} candles. A stop further from the price "
                           f"makes that smaller.", "early" if len(cs) < 5 else "hint" if len(cs) < 15 else "holds",
                           f"The middle of {_s(len(cs), 'tested strategy', 'tested strategies')}.", "backtests", len(cs), {"kind": kind, "timeframe": tf}, mid, what="cost"))
    return out


def _gap(recs: List[Dict]) -> Dict:
    """Paper against its own test, one difference for each strategy."""
    rows = [{"strategy": r["strategy"], "trades": r["paper"].get("independent_trades") or r["paper"]["trades"], "paper_avg_r": r["paper"]["avg_r"],
             "test_avg_r": r["tested"]["avg_r"]} for r in recs
            if _num((r["paper"] or {}).get("avg_r")) and _num((r["tested"] or {}).get("avg_r")) and
            (r["paper"].get("independent_trades") or r["paper"].get("trades") or 0) >= MIN_NEW]
    n = len(rows)
    if not n:
        return {"strategies": 0, "trades": 0, "paper_avg_r": None, "test_avg_r": None, "gap": None, "low": None, "high": None, "rows": []}
    gaps = [r["paper_avg_r"] - r["test_avg_r"] for r in rows]
    ci = stats.mean_interval(gaps) if n >= 5 else None
    return {"strategies": n, "trades": int(sum(r["trades"] for r in rows)), "paper_avg_r": round(sum(r["paper_avg_r"] for r in rows) / n, 3),
            "test_avg_r": round(sum(r["test_avg_r"] for r in rows) / n, 3), "gap": round(sum(gaps) / n, 3),
            "low": round(ci[0], 3) if ci else None, "high": round(ci[1], 3) if ci else None, "rows": rows}


def _others(recs: List[Dict], known: Dict) -> List[Dict]:
    out = []
    g = _gap(recs)
    if g["strategies"] >= 3:
        clear = g["low"] is not None and (g["low"] > 0 or g["high"] < 0)
        out.append(_lesson("paper_vs_test", f"On paper, strategies made {per_dollar(g['paper_avg_r'])} where their own tests said {per_dollar(g['test_avg_r']).split(' ')[0]}."
                           + ("" if clear else " That can still be luck."), ("holds" if g["strategies"] >= 15 else "hint") if clear else "early",
                           f"{_s(g['strategies'], 'strategy', 'strategies')}, {_s(g['trades'], 'paper trade')}.", "paper", g["strategies"], {}, g["gap"],
                           ("above" if g["gap"] > 0 else "below") if clear else None, what="check"))
    lc = known.get("live_check") if isinstance(known.get("live_check"), dict) else {}
    if _num(lc.get("mean_live_r")) and _num(lc.get("mean_backtest_r")) and _num(lc.get("both")) and lc["both"] >= 5:
        clear = lc.get("within_luck") is False and not lc.get("fees_decide")
        out.append(_lesson("live_vs_test", f"Live trades made {per_dollar(lc['mean_live_r'])} where the same trades in the test made {per_dollar(lc['mean_backtest_r']).split(' ')[0]}."
                           + ("" if clear else " That can still be luck."), ("holds" if lc["both"] >= 50 else "hint") if clear else "early",
                           f"{_s(int(lc['both']), 'finished trade')} matched one by one.", "live", int(lc["both"]), {}, lc["mean_live_r"] - lc["mean_backtest_r"],
                           ("above" if lc["mean_live_r"] > lc["mean_backtest_r"] else "below") if clear else None, what="check"))
    from . import whatif
    for row in known.get("whatif") if isinstance(known.get("whatif"), list) else ():
        label = dict(whatif.RULE_LABELS).get(row.get("rule")) if isinstance(row, dict) else None
        if not label or row["rule"] in ("other", "order_failed") or not _num(row.get("net_r")) or not _num(row.get("finished")) or not row["finished"]:
            continue
        clear = row.get("verdict") in ("helped", "cost you")
        n, net = int(row["finished"]), float(row["net_r"])
        out.append(_lesson(f"refused:{row['rule']}", f"Signals not taken because of \"{label}\" would have {'made' if net >= 0 else 'lost'} {times_risk(net)} in all."
                           + ("" if clear else " Too few or too uneven to say more.") + " That is about the limit, not about a kind of idea.",
                           ("holds" if n >= 100 and (row.get("days") or 0) >= 30 else "hint") if clear else "early", f"{_s(n, 'finished signal')} over {_s(int(row.get('days') or 0), 'day')}.",
                           "whatif", n, {}, net, ("above" if net > 0 else "below") if clear else None, what="limit"))
    seen = [r for r in recs if (r["sceptic"] or {}).get("verdict") in ("pass", "fix", "reject")]
    if len(seen) >= 3:
        k = sum(1 for r in seen if r["sceptic"]["verdict"] == "reject")
        out.append(_lesson("sceptic", f"The sceptic check rejected {k} of {len(seen)} strategies.", "early" if len(seen) < 10 else "hint" if len(seen) < 30 else "holds",
                           f"{_s(len(seen), 'review')}, the newest of each strategy.", "backtests", len(seen), {}, k / len(seen), what="check"))
    return out


_RANK = {"holds": 0, "hint": 1, "over": 2, "early": 3}


def _build(now: float, history: Dict[str, Dict]) -> List[Dict]:
    recs, known = records(), facts()
    out: List[Dict] = []
    for part in (lambda: _works(recs, history, now), lambda: _causes(recs), lambda: _costs(recs, known), lambda: _others(recs, known)):
        try:
            out += part()
        except (TypeError, ValueError, KeyError, AttributeError, ArithmeticError):   # an odd record costs its own part only
            continue
    return sorted(out, key=lambda x: (_RANK[x["state"]], ("works", "cost", "cause", "check", "limit", "fact").index(x["what"]), -x["evidence"]["n"]))


def _notes() -> Dict:
    """``{"stamp", "at", "current": [...], "history": {...}, "overrides": {...}}``; ``bad`` when unreadable."""
    try:
        d = state.read_json(NOTES, {})
        ok = isinstance(d, dict) and isinstance(d.get("current", []), list) and all(isinstance(x, dict) and isinstance(x.get("id"), str) and
                                                                                    isinstance(x.get("evidence"), dict) for x in d.get("current", [])) \
            and all(isinstance(d.get(k, {}), dict) and all(isinstance(v, dict) for v in d.get(k, {}).values()) for k in ("history", "overrides"))
    except (ValueError, OSError):
        ok = False
    return d if ok else {"bad": True}


def _notes_or_stop() -> Dict:
    """For a change: a file with the person's own edits that cannot be read is never written over."""
    d = _notes()
    if d.get("bad"):
        raise ValueError(f"{NOTES} cannot be read, so nothing was changed. Its content is left as it is.")
    return d


def _current(now: Optional[float] = None) -> Tuple[List[Dict], Dict]:
    """``(the app's lessons as computed, the notes)``. Worked out again only when a record changed or once a day."""
    now = time.time() if now is None else now
    stamp = list(_stamp(state.home() / FILE))
    d = _notes()
    if d.get("bad"):
        return _build(now, {}), {"overrides": {}, "bad": True}
    if d.get("stamp") == stamp and 0 <= now - (d.get("at") or 0) < DAY:
        return d["current"], d
    if not stamp[0]:
        return [], d
    if state.READ_ONLY:
        return _build(now, json.loads(json.dumps(d.get("history") or {}))), d
    with state.exclusive(NOTES):
        d = _notes_or_stop()
        d["history"] = dict(d.get("history") or {})
        d.update(current=_build(now, d["history"]), stamp=stamp, at=int(now))
        try:
            state.write_json(NOTES, d)
        except OSError:      # a full disk: the lessons are still right, only worked out again next time
            pass
    return d["current"], d


def _changed_clearly(seen: Dict, lesson: Dict, act: str) -> bool:
    """Whether the evidence says something else than when the person decided. A lesson that only got older,
    or a bit stronger, does not. After a mute or a delete it must point the other way or move by half."""
    e = lesson["evidence"]
    if lesson["state"] == "early":
        return False
    if e.get("stands") and seen.get("stands") and e["stands"] != seen["stands"]:
        return True
    if lesson["state"] == "over":
        return act == "edit" and seen.get("state") != "over"
    a, b = seen.get("value"), e.get("value")
    more = e["n"] >= 1.5 * (seen.get("n") or 0) + 5
    return bool(more and _num(a) and _num(b) and abs(b - a) > 0.5 * max(abs(a), 0.05))


def app_lessons(now: Optional[float] = None) -> List[Dict]:
    """The lessons written by the app, with the person's edits, mutes and deletes applied."""
    rows, d = _current(now)
    ovs = d.get("overrides") or {}
    out = []
    for x in rows:
        x = dict(x)
        o = ovs.get(x["id"])
        if o:
            act = o.get("act")
            if _changed_clearly(o.get("seen") or {}, x, str(act)):
                x["was"] = {"act": act, "at": o.get("at"), **({"text": o["text"]} if o.get("text") else {})}
            elif act == "delete":
                continue
            else:
                x["muted"] = bool(o.get("muted"))
                if o.get("text"):
                    x.update(app_text=x["text"], text=o["text"], by="user")
        out.append(x)
    return out


def lessons(now: Optional[float] = None) -> List[Dict]:
    """All lessons: the ones written by hand first, newest first, then the app's, the surest first."""
    ovs = _notes().get("overrides") or {}
    good, _bad, _existed, _ok = by_hand._read_file()
    hand = [{"id": x["id"], "text": x["text"], "state": "holds", "proof": _hand_proof(x), "about": x.get("about"), "source": "lessons",
             "muted": bool((ovs.get(x["id"]) or {}).get("muted")), "by": "user", "hand": True, "strategy": x.get("strategy")} for x in reversed(good)]
    return hand + app_lessons(now)


def _hand_proof(x: Dict) -> str:
    r = x.get("result") if isinstance(x.get("result"), dict) else {}
    bits = [_s(r["trades"], "trade") if isinstance(r.get("trades"), int) else "", f"{r['return_pct']:g}% return" if _num(r.get("return_pct")) else ""]
    return "Written by hand" + (f", {', '.join(b for b in bits if b)} in its test" if any(bits) else "") + "."


# ------------------------------------------------------------------ the person's word

def _override(id_: Any, change: Callable[[Dict, Dict], None], act: str, added_by: Optional[Dict]) -> Dict:
    id_ = str(id_ or "")
    _current()
    with state.exclusive(NOTES):
        d = _notes_or_stop()
        x = next((x for x in d.get("current") or [] if x["id"] == id_), None)
        if x is None:
            raise ValueError("There is no lesson with that id. Read the list again.")
        ovs = d.setdefault("overrides", {})
        o = dict(ovs.get(id_) or {})
        if o and _changed_clearly(o.get("seen") or {}, x, str(o.get("act"))):
            o = {}                      # an old decision about other evidence
        change(o, x)
        if o:
            o.update(at=int(time.time()), seen={**x["evidence"], "state": x["state"]})
            ovs[id_] = o
        else:
            ovs.pop(id_, None)
        state.write_json(NOTES, d)
    tags = dict(by_hand._by(added_by))
    if tags.get("source") in (None, "you"):
        tags = {k: v for k, v in tags.items() if k != "model"}
        tags["source"] = "dashboard"
    state.journal("lesson_removed" if act == "deleted" else "lesson_edited", id=id_, change=act, text=o.get("text") or x["text"], **tags)
    return next((y for y in app_lessons() if y["id"] == id_), {"id": id_, "deleted": True})


def _is_hand(id_: Any) -> bool:
    return any(x.get("id") == id_ for x in by_hand._read_file()[0])


def edit(id_: str, text: str, added_by: Optional[Dict] = None) -> Dict:
    """The person's own words for a lesson. They stay until the evidence changes clearly."""
    if _is_hand(id_):
        return by_hand.edit(id_, text, added_by=added_by)["lesson"]
    text = by_hand._clean_text(text)

    def change(o: Dict, _x: Dict) -> None:
        o.update(act="edit", text=text)
    return _override(id_, change, "edited", added_by)


def mute(id_: str, on: bool = True, added_by: Optional[Dict] = None) -> Dict:
    """Keep a lesson on the page but out of every prompt, or take that back."""
    if _is_hand(id_):
        with state.exclusive(NOTES):
            d = _notes_or_stop()
            ovs = d.setdefault("overrides", {})
            if on:
                ovs[id_] = {"act": "mute", "muted": True, "at": int(time.time())}
            else:
                ovs.pop(id_, None)
            state.write_json(NOTES, d)
        return next(x for x in lessons() if x["id"] == id_)

    def change(o: Dict, _x: Dict) -> None:
        if on:
            o.update(act="edit" if o.get("text") else "mute", muted=True)
        elif o.get("text"):
            o.pop("muted", None)
        else:
            o.clear()
    return _override(id_, change, "muted" if on else "unmuted", added_by)


def unmute(id_: str, added_by: Optional[Dict] = None) -> Dict:
    return mute(id_, False, added_by)


def delete(id_: str, added_by: Optional[Dict] = None) -> Dict:
    """Take a lesson away. The app writes it again only when the evidence changes clearly."""
    if _is_hand(id_):
        return {**by_hand.remove(id_, added_by=added_by)["removed"], "deleted": True}

    def change(o: Dict, _x: Dict) -> None:
        o.clear()
        o["act"] = "delete"
    return _override(id_, change, "deleted", added_by)


# ------------------------------------------------------------------ for a prompt

def _on(learn_from: Optional[Dict], key: Optional[str]) -> bool:
    return key is None or not isinstance(learn_from, dict) or learn_from.get(key) is not False


def for_prompt(direction: Optional[Dict], limit: int = 8, learn_from: Optional[Dict] = None) -> List[Dict]:
    """The few lessons that apply to a direction, by hand first: ``[{"id", "text", "state", "by"}]``. Muted ones,
    those that are still early or no longer true, and those from a source that is switched off stay out."""
    d, limit = _direction(direction), max(0, int(limit))
    words = by_hand._norm_words(" ".join(str(ideas.word(v) if k == "family" else v) for k, v in d.items()))
    rows = [x for x in lessons() if not x["muted"]]
    fam = {r["strategy"]: r["family"] for r in records()}
    hand = []
    for i, x in enumerate(x for x in rows if x.get("hand") and _on(learn_from, "lessons")):
        text = _plain(x["text"])
        if text:
            fits = bool(words & by_hand._norm_words(f"{x['text']} {x.get('about') or ''}")) or bool(d.get("family") and fam.get(x.get("strategy")) == d["family"])
            hand.append((not fits, i, {**x, "text": text}))
    switch = {"sealed": "backtests"}
    app = []
    for i, x in enumerate(x for x in rows if not x.get("hand")):
        if x["id"].startswith("app:cause:sealed_failed"):      # what the sealed months said stays out of every prompt
            continue
        if x["state"] not in ("hint", "holds") or not all(_on(learn_from, switch.get(s, s)) for s in x["sources"]):
            continue
        if any(d.get(k) != v for k, v in x["on"].items()):
            continue
        app.append((not x["on"], x["what"] == "limit" or x["id"] == "app:cause:no_edge", i, x))
    app_rows = [a[-1] for a in sorted(app, key=lambda a: a[:3])]
    hand_rows = [h[-1] for h in sorted(hand, key=lambda h: h[:2])]
    room = limit - min(len(app_rows), limit // 2)        # half the room is the app's, when it has something to say
    picked = hand_rows[:room]
    picked += app_rows[:limit - len(picked)]
    return [{"id": x["id"], "text": x["text"], "state": x["state"], "by": x["by"]} for x in picked]


# ================================================================== is it getting better?

def _avoidable(recs: List[Dict]) -> Dict:
    rows = [r for r in recs if r["source"] == "auto" and r["state"] and r["state"] != "unfinished"]
    hit = [r["cause"] in AVOIDABLE for r in rows]
    months: Dict[str, List[bool]] = {}
    for r, h in zip(rows, hit):
        months.setdefault(_month(r["first_at"] or 0), []).append(h)
    series = [{"month": m, "ideas": len(v), "avoidable": sum(v)} for m, v in sorted(months.items())]
    n = min(30, len(rows) // 2)
    out = {"state": "too_early", "before": None, "now": None, "n_before": len(rows) - n, "n_now": n, "series": series}
    if n < 20:
        return {**out, "says": f"Too early to tell: {_s(len(rows), 'finished idea')}, 40 needed."}
    a, b = hit[:-n], hit[-n:]
    pa, pb = sum(a) / len(a), sum(b) / len(b)
    pool = sum(hit) / len(hit)
    se = math.sqrt(max(pool * (1 - pool), 1e-9) * (1 / len(a) + 1 / len(b)))
    st = "no_change" if abs(pa - pb) <= stats.Z95 * se else "better" if pb < pa else "worse"
    word = {"no_change": "No clear change", "better": "Getting better", "worse": "Getting worse"}[st]
    return {**out, "state": st, "before": round(pa, 3), "now": round(pb, 3),
            "says": f"{word}: {_pct(pb)} of the last {n} ideas failed in a way that could be seen before (the same bet again, does not fit, costs, "
                    f"too few trades), {_pct(pa)} before that."}


def _goal_line(rows: List[Dict]) -> Dict:
    """The chance of the goal at the end of each month. It is compared only while the question stays the same:
    the chance without any edge moves when the goal, the loss room or the size of a trade does."""
    by: Dict[str, Dict] = {}
    for g in sorted(rows, key=lambda g: g["at"]):
        by[_month(g["at"])] = {"month": _month(g["at"]), "now": g.get("now"), "no_edge": g.get("no_edge")}
    months = [by[m] for m in sorted(by)]
    same = []
    for m in reversed(months):
        if same and (m["no_edge"] is None or same[0]["no_edge"] is None or abs(m["no_edge"] - same[0]["no_edge"]) > 0.03):
            break
        same.insert(0, m)
    out = {"state": "too_early", "months": months}
    if len(same) < 3:
        why = " The goal, the room to lose or the size of a trade changed on the way." if len(months) >= 3 else ""
        return {**out, "says": f"Too early to tell: {_s(len(same), 'month')} that can be compared, 3 needed.{why}"}
    diff = same[-1]["now"] - same[0]["now"]
    st = "no_change" if abs(diff) < 0.05 else "better" if diff > 0 else "worse"
    word = {"no_change": "No clear change", "better": "Going up", "worse": "Going down"}[st]
    return {**out, "state": st, "says": f"{word}: the chance to reach your goal with all that runs was {_pct(same[0]['now'])} in {same[0]['month']} and is "
                                        f"{_pct(same[-1]['now'])} now" + (f", {_pct(same[-1]['no_edge'])} without any edge." if _num(same[-1]["no_edge"]) else ".")}


def progress() -> Dict:
    """Three plain measures of whether this gets better the longer it runs. "Too early to tell" is the usual answer."""
    recs = records()
    g = _gap(recs)
    if g["strategies"] < 5:
        gap = {**g, "state": "too_early", "says": f"Too early to tell: {_s(g['strategies'], 'strategy', 'strategies')} with {MIN_NEW} or more paper trades and a test, 5 needed."}
    else:
        st = "worse" if g["high"] < 0 else "better" if g["low"] > 0 else "no_change"
        gap = {**g, "state": st, "says": f"Paper made {per_dollar(g['paper_avg_r'])}, the tests of the same strategies said {per_dollar(g['test_avg_r']).split(' ')[0]}: "
               + {"worse": "tests promise too much.", "better": "paper does better.", "no_change": "no difference beyond luck."}[st]}
    out = {"avoidable": _avoidable(recs), "paper_vs_test": gap, "goal": _goal_line(_load()["_goals"]["rows"])}
    early = sum(1 for v in out.values() if v["state"] == "too_early")
    return {**out, "says": "Too early to tell." if early == 3 else " ".join(v["says"] for v in out.values() if v["state"] != "too_early")}


# ================================================================== reading the other parts

def _spread(trades: Sequence[Tuple[str, float, float, float]], timeframe: Any, now: float) -> Dict:
    """``(market, entered, closed, R)`` of finished trades as one section: how many, how many independent ones,
    the average, and the last 7 and 30 days."""
    from . import data, idea_trial
    rs = [t[3] for t in trades]
    try:
        candle = data.timeframe_ms(timeframe) // 1000
    except Exception:  # noqa: BLE001 - an unknown timeframe: as for 4h candles
        candle = 14_400
    alone = idea_trial.group([list(t) for t in trades], len({t[0] for t in trades}), candle, math.inf)
    last = {f"d{d}": {"trades": len(x), "sum_r": round(sum(x), 3)} for d in (7, 30) for x in [[t[3] for t in trades if t[2] >= now - d * DAY]]}
    return {"trades": len(rs), "independent_trades": len(alone), "sum_r": round(sum(rs), 3), "avg_r": round(sum(rs) / len(rs), 4) if rs else None,
            "from": int(min(t[1] for t in trades)) if trades else None, "to": int(max(t[2] for t in trades)) if trades else None,
            "markets": sorted({t[0] for t in trades})[:24], **last}


class _Ctx:
    """What one gathering shares, so a large file is read once at most."""

    def __init__(self, now: float, seen: Dict, stop_at: float):
        self.now, self.seen, self.stop_at = now, seen, stop_at
        self._runs: Optional[List[Dict]] = None

    def runs(self) -> List[Dict]:
        if self._runs is None:
            self._runs = state.read_runs()
        return self._runs


def _family(name: str, front: Optional[Dict]) -> Optional[str]:
    try:
        from . import idea_pick  # lazy: it reads the whole library
        f = idea_pick.families_for(name)
        f = f[0] if isinstance(f, (list, tuple)) and f else f
        if f in ideas.FAMILIES:
            return f
    except Exception:  # noqa: BLE001 - not there yet, or it cannot say: the tags decide
        pass
    f = ideas.label(front)["family"]
    return None if f == "other" else f


_CLASS = {"crypto": "crypto", "us_equity": "stocks", "etf": "stocks", "index": "stocks", "commodity": "commodities"}


def _hold(trades: Sequence[Dict]) -> Optional[str]:
    held = [(t["exit_ts"] - t["entry_ts"]) / 86_400_000 for t in trades if _num(t.get("exit_ts")) and _num(t.get("entry_ts"))]
    if len(held) < 5:
        return None
    mid = statistics.median(held)
    return "hours" if mid < 1 else "days" if mid < 7 else "weeks"


def _run_section(run: Dict) -> Tuple[Dict, Optional[str]]:
    """``(tested, main cause)`` of one saved backtest, before and after costs. None when no cause is clear."""
    c = run.get("costs") or {}
    side = (float(c.get("fee_bps") or 0) + float(c.get("slippage_bps") or 0)) / 10_000
    net, cost = [], []
    for t in run.get("trades") or []:
        if not isinstance(t, dict) or t.get("exit_reason") == "end" or not _num(t.get("r")):
            continue
        net.append(float(t["r"]))
        if all(_num(t.get(k)) for k in ("entry", "exit", "stop", "qty")) and t["entry"] != t["stop"] and t["qty"]:
            risk = abs(t["entry"] - t["stop"])
            cost.append((side * (t["entry"] + t["exit"]) + float(t.get("funding_usd") or 0) / t["qty"]) / risk)
    m = run.get("metrics") or {}
    n = len(net) or (m.get("trades") if _num(m.get("trades")) else 0)
    avg = sum(net) / len(net) if net else m.get("avg_r") if _num(m.get("avg_r")) else None
    cost_r = statistics.mean(cost) if len(cost) >= max(1, len(net) // 2) else None
    best = total = drop = 0.0
    for r in net:
        total += r
        best = max(best, total)
        drop = max(drop, best - total)
    out = {"trades": n, "avg_r": avg, "cost_r": cost_r, "gross_r": avg + cost_r if avg is not None and cost_r is not None else None,
           "drop_r": drop if net else None, "run": run.get("n"), "by": "backtest",
           "from": int(run["from_ts"] / 1000) if _num(run.get("from_ts")) else None, "to": int(run["to_ts"] / 1000) if _num(run.get("to_ts")) else None,
           "markets": [str(x).upper() for x in (run.get("symbols") or [])[:24]]}
    if n < 30:
        cause = "too_few_trades"
    elif out["gross_r"] is not None and out["gross_r"] <= 0:
        cause = "no_edge"
    elif avg is not None and avg <= 0:
        cause = "costs" if out["gross_r"] is not None else None
    else:
        cause = None
    return out, cause


def _src_ideas(ctx: _Ctx) -> Iterable[Dict]:
    from . import auto_ideas
    word = {"pass": "candidate", "fail": "dropped", "unfinished": "unfinished"}
    for r in auto_ideas.ideas():
        judged = r.get("judged") if isinstance(r.get("judged"), dict) else None
        yield {"strategy": r.get("name") if r.get("result") != "unfinished" else None, "idea": r["id"], "source": "auto", "at": r["at"],
               "state": r.get("state") if r.get("state") in STATES else word.get(str(r.get("result"))), "cause": r.get("cause"), "judged": judged,
               "sealed": r.get("sealed"), "direction": r.get("direction"), "cards": r.get("cards"), "version": r.get("version")}


def _src_backtests(ctx: _Ctx) -> Iterable[Dict]:
    from . import markets
    runs = ctx.runs()
    fronts = {n: ideas.front_matter(n) for n in {r["strategy"] for r in runs if isinstance(r.get("strategy"), str)}}
    chosen, _left = ideas.pick(runs, fronts)
    for name, ch in chosen.items():
        run = ch["shown"]["run"]
        tested, cause = _run_section(run)
        tested["passed"] = bool(ch["passed"])
        kinds = {_CLASS.get(markets.asset_class(str(s))) for s in run.get("symbols") or []}
        yield {"strategy": name, "at": run.get("started_at"), "weak": True, "version": run.get("fingerprint"), "tested": tested,
               "cause": None if ch["passed"] else cause,
               "direction": {"family": _family(name, fronts.get(name)), "kind": kinds.pop() if len(kinds) == 1 else None,
                             "hold": _hold(run.get("trades") or []), "timeframe": run.get("timeframe")}}


def _src_sceptic(ctx: _Ctx) -> Iterable[Dict]:
    from . import sceptic
    newest: Dict[str, Dict] = {}
    for r in sceptic.read():
        said = r.get("verdict") if r["kind"] == "review" else r.get("choice")
        if said in sceptic.VERDICTS and isinstance(r.get("strategy"), str):
            newest[r["strategy"]] = {"verdict": said, "at": r.get("at"), "by": "user" if r["kind"] == "answer" else "agent"}
    for name, s in newest.items():
        yield {"strategy": name, "sceptic": s, "at": s["at"]}


def _src_trials(ctx: _Ctx) -> Iterable[Dict]:
    from . import idea_trial
    for t in idea_trial.listing():
        yield {"strategy": t["strategy"], "at": t["ended_at"] or t["started_at"], "version": t["version"],
               "trial": {k: t[k] for k in ("state", "trades", "need", "ends_at", "avg_r", "started_at", "ended_at", "ended_by", "attempt")}}


def _paper_track(name: str, market: str) -> Dict:
    from . import idea_trial
    return idea_trial._track(name, market)


def _src_paper(ctx: _Ctx) -> Iterable[Dict]:
    """Each strategy on paper, the one read longest ago first, until the time is up. A replay each, so one
    strategy is read again only after ``PAPER_AGE``."""
    from . import deployments
    ages = ctx.seen.setdefault("paper_read", {})
    rows: Dict[str, List[str]] = {}
    for d in deployments.load():
        if d.get("mode") == "paper":
            rows.setdefault(d["strategy"], []).append(str(d["symbol"]).upper())
    for gone in set(ages) - set(rows):
        ages.pop(gone)
    failed = 0
    for name in sorted(rows, key=lambda n: ages.get(n) or 0):
        if ctx.now - (ages.get(name) or 0) < PAPER_AGE or time.time() > ctx.stop_at:
            continue
        trades, version, tf = [], None, None
        try:
            for m in rows[name]:
                t = _paper_track(name, m)
                version, tf = version or t.get("fingerprint"), t.get("timeframe")
                trades += [(m, x["entry_ts"] / 1000, x["exit_ts"] / 1000, float(x["r"])) for x in t.get("closed") or []
                           if x.get("exit_reason") != "end" and all(_num(x.get(k)) for k in ("entry_ts", "exit_ts", "r"))]
        except Exception:  # noqa: BLE001 - no prices for one market: this strategy keeps its last reading
            failed += 1
            continue
        ages[name] = int(ctx.now)
        if trades:
            yield {"strategy": name, "paper": _spread(trades, tf, ctx.now), "at": ctx.now}
    if failed and failed == len(rows):
        raise ValueError("no paper account could be read")


def _src_live(ctx: _Ctx) -> Iterable[Dict]:
    from . import costs, live_check, review
    practice = {n for n, c in costs._connections().items() if isinstance(c, dict) and (c.get("testnet") or c.get("kind") == "fake")}
    by: Dict[str, List] = {}
    for t in review.build_trips(review._trade_log(state.home())):
        r = live_check.live_r(t.entry, t.initial_stop, t.qty, t.pnl)
        if t.strategy and t.symbol and t.connection not in practice and _num(r) and _num(t.closed_at):
            by.setdefault(t.strategy, []).append((t.symbol.upper(), float(t.opened_at or t.closed_at), float(t.closed_at), float(r), t.timeframe))
    for name, ts in by.items():
        yield {"strategy": name, "live": _spread([t[:4] for t in ts], ts[-1][4], ctx.now), "at": max(t[2] for t in ts)}


def _src_live_check(ctx: _Ctx) -> Iterable[Dict]:
    from . import live_check
    rep = live_check.report(state.load_config())
    good = [p for p in rep.get("pairs") or [] if "error" not in p]
    if not good and rep.get("pairs"):
        raise ValueError("no strategy could be replayed")
    by: Dict[str, List[float]] = {}
    for p in good:
        by.setdefault(p["strategy"], []).extend(m["r_gap"] for m in p.get("matched") or [] if _num(m.get("r_gap")) and not m.get("backtest_open"))
    for name, gaps in by.items():
        if gaps:
            yield {"strategy": name, "live_check": {"trades": len(gaps), "gap_r": sum(gaps) / len(gaps)}, "at": ctx.now}
    o = rep.get("overall") or {}
    if good:
        yield {"fact": "live_check", "value": {k: o.get(k) for k in ("taken", "total", "both", "mean_live_r", "mean_backtest_r", "mean_gap", "enough", "within_luck",
                                                                     "fees_decide")}}


def _src_whatif(ctx: _Ctx) -> Iterable[Dict]:
    from . import whatif
    rep = whatif.build()
    yield {"fact": "whatif", "value": [{k: r.get(k) for k in ("rule", "count", "finished", "net_r", "verdict", "days")} for r in rep.get("by_rule") or []]}
    by: Dict[str, List] = {}
    for s in rep.get("signals") or []:
        by.setdefault(s["strategy"], []).append(s)
    for name, ss in by.items():
        done = [s["r"] for s in ss if s["ended"] in whatif._FINISHED and _num(s["r"])]
        rules = [s["rule"] for s in ss if s.get("rule")]
        yield {"strategy": name, "refused": {"signals": len(ss), "finished": len(done), "sum_r": sum(done),
                                             "rule": max(sorted(set(rules)), key=rules.count) if rules else None}, "at": max((s.get("at") or 0) for s in ss) or ctx.now}


def _src_parked(ctx: _Ctx) -> Iterable[Dict]:
    from . import idea_park
    for p in idea_park.parked():
        if isinstance(p, dict):
            yield {"strategy": p.get("strategy") or p.get("name"), "idea": p.get("id") or p.get("idea"), "state": "parked", "cause": p.get("cause"),
                   "direction": p.get("direction"), "parked": {"why": p.get("why"), "change": p.get("change")}, "at": p.get("at")}


def _src_screener(ctx: _Ctx) -> Iterable[Dict]:
    from . import screen
    res = screen.last()
    if isinstance(res, dict):
        rows = [r for r in res.get("rows") or res.get("markets") or [] if isinstance(r, dict)]
        yield {"fact": "screener", "value": {"at": res.get("as_of"), "venue": res.get("venue"), "round_trip_pct": res.get("round_trip_cost_pct"),
                                             "screened": len(rows), "in": [r["symbol"] for r in rows if r.get("in") and isinstance(r.get("symbol"), str)][:24]}}


def _src_events(ctx: _Ctx) -> Iterable[Dict]:
    from . import events
    held = events.held_recently(10 ** 6)
    yield {"fact": "events", "value": {"held": len(held), "pause_on": bool(events.load_rule()["rule"].get("on")),
                                       "last_held": held[-1].get("at") if held else None}}


_READ: Dict[str, Callable[[_Ctx], Iterable[Dict]]] = {n: globals()[f"_src_{n}"] for n in SOURCES}
#: The files a source reads: while none of them changed it is not read again, except once a day.
_FILES = {"ideas": ("auto_ideas.jsonl",), "backtests": ("runs.jsonl",), "sceptic": ("sceptic_reviews.jsonl",), "trials": ("idea_trial.json",),
          "live": ("trades.jsonl",), "live_check": ("trades.jsonl",), "parked": ("parked.json",),
          "whatif": ("trades.jsonl", "signals.jsonl", "whatif_cache.json"), "screener": ("screen-last.json",), "events": ("trades.jsonl", "event_pause.json")}


def _digest(e: Dict) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(e, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _went_wrong(e: BaseException) -> str:
    """What to show: never a path or an address, those can hold a name or a key."""
    if isinstance(e, ImportError):
        return "this part is not installed"
    if isinstance(e, (json.JSONDecodeError, UnicodeError)):
        return "its file cannot be read"
    return "it could not be read this time"


def gather(learn_from: Optional[Dict] = None, force: bool = False, now: Optional[float] = None, only: Optional[Sequence[str]] = None,
           max_seconds: float = MAX_SECONDS) -> Dict:
    """Read the other parts of the dashboard and bring the records up to date. Slow when much is on paper, so
    call it from a thread (``gather_soon``). One at a time; a second call says ``busy``. What a source said
    before and says again is not written again, so an older source never undoes a newer fact."""
    clock = time.time()
    now = clock if now is None else now
    with state.exclusive(SEEN, wait=False) as mine:
        if not mine:
            return {"busy": True, "updated": 0, "sources": {}, "says": "It is already being read."}
        try:
            seen = state.read_json(SEEN, {})
            seen = seen if isinstance(seen, dict) else {}
        except (ValueError, OSError):
            seen = {}           # only what was read before: everything is read once more
        for k in ("files", "said", "parts", "paper_read"):
            if not isinstance(seen.get(k), dict):
                seen[k] = {}
        ctx, updated = _Ctx(now, seen, clock + max_seconds), 0
        from . import example
        no_lesson = example.names()        # the strategy that came with the app teaches nothing about the person's ideas
        for name, switch in SOURCES.items():
            if only is not None and name not in only:
                continue
            part = dict(seen["parts"].get(name) or {})
            part["on"] = _on(learn_from, switch)
            seen["parts"][name] = part
            if not part["on"] or time.time() > ctx.stop_at:
                continue
            files = [list(_stamp(state.home() / f)) for f in _FILES.get(name, ())]
            old = seen["files"].get(name) or {}
            age = now - (old.get("at") or 0)
            if not force and files and (0 <= age < DAY and old.get("files") == files or name == "live_check" and 0 <= age < CHECK_AGE):
                continue
            said = seen["said"].setdefault(name, {})
            rows: Dict[str, Tuple[str, Dict]] = {}
            error = None
            try:
                for e in _READ[name](ctx):
                    if e.get("strategy") in no_lesson:
                        continue
                    key = str(e.get("strategy") or e.get("idea") or e.get("fact"))
                    dig = _digest({k: v for k, v in e.items() if k != "at"})
                    if said.get(key) != dig:
                        rows[key] = dig, e
            except Exception as e:  # noqa: BLE001 - one source that cannot be read never stops the others
                error = _went_wrong(e)
            try:
                updated += _put([e for _, e in rows.values()], now)
                said.update({k: dig for k, (dig, _) in rows.items()})
            except Exception:  # noqa: BLE001 - a full disk: read again next time
                error = "what it said could not be written"
            part.update(error=error, count=len(said))
            if error is None:
                part["at"] = int(now)
                seen["files"][name] = {"files": files, "at": int(now)}
        seen["at"] = int(now)
        try:
            state.write_json(SEEN, seen)
        except OSError:
            pass
        bad = [n for n, p in seen["parts"].items() if p.get("on") and p.get("error")]
        return {"busy": False, "updated": updated, "sources": seen["parts"], "took_s": round(time.time() - clock, 1),
                "says": f"{_s(updated, 'record')} brought up to date." + (f" Not read: {', '.join(bad)}." if bad else "")}


def parts() -> Dict[str, Dict]:
    """For each source: is it on, how many entries it has given, when it was last read and what went wrong."""
    try:
        seen = state.read_json(SEEN, {})
        got = seen.get("parts") if isinstance(seen, dict) else None
    except (ValueError, OSError):
        got = None
    got = got if isinstance(got, dict) else {}
    return {n: {"on": True, "count": 0, "at": None, "error": None, **(got.get(n) if isinstance(got.get(n), dict) else {})} for n in SOURCES}


_thread: Optional[threading.Thread] = None


def gather_soon(learn_from: Optional[Dict] = None, every: float = EVERY) -> bool:
    """Start a gathering in the background unless one runs or the last is younger than ``every`` seconds."""
    global _thread
    try:
        at = (state.read_json(SEEN, {}) or {}).get("at") or 0
    except (ValueError, OSError, AttributeError):
        at = 0
    with _cache_lock:
        if (_thread and _thread.is_alive()) or 0 <= time.time() - at < every:
            return False
        _thread = threading.Thread(target=_quietly, args=(learn_from,), name="idea-memory", daemon=True)
        _thread.start()
    return True


def _quietly(learn_from: Optional[Dict]) -> None:
    try:
        gather(learn_from)
        _current()
    except Exception:  # noqa: BLE001 - what is learned is a help: a fault here must never reach the dashboard
        pass
