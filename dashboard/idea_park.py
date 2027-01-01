"""Parked ideas: what does not fit now is kept, with why and what would change it.

* ``park`` keeps an idea or a direction. The same one parked again is one entry, counted.
* ``recheck`` runs the fit again on a new brief (another goal, risk, venue, data, or more history) and says
  what came back and why. An idea comes back only when what stopped it is known to be gone: a fact that is
  merely missing now brings nothing back.
* ``replay`` runs parked ideas that have code forward on the prices since they were parked, with all costs,
  so What if can show how they would have done (``forward``). It decides nothing and is no test: it opens no
  trade, locks no plan and counts as no try.

**Cheap and out of the way.** At most ``REPLAYS_A_DAY`` ideas a day, one after another, each in a process of
its own at low priority with a time limit, never around the close of a candle of a live strategy. The code
runs as everywhere: through ``spec._load_generate``, so code nobody has read runs in its locked process. It
reads only price sources that need no key. Nothing here is called from a page: ``parked`` and ``forward``
read the file.

**Stored** in ``parked.json`` in the app home, one writer at a time.
"""
import hashlib
import json
import math
import sys
import time
from typing import Any, Dict, List, Optional

from . import agent_program, auto_draft, idea_brief, ideas, state
from .plain_words import times_risk

FILE = "parked.json"
STATES = ("parked", "back", "taken")
REPLAYS_A_DAY = 3
REPLAY_SECONDS = 300
REPLAY_EVERY = 86_400           # one idea is not replayed more often than this
MAX_BARS = 5000
MAX_TRIPS = 500
FEW = 20                        # fewer finished trades than this tell nothing yet

#: The facts a parked idea is compared on, and how each reads when it changed.
FACTS = ("goal", "make_usd", "risk_usd", "left_to_lose", "venue", "source", "fee_bps", "slippage_bps", "min_order_usd",
         "max_order_usd", "data", "markets")
_DIRECTION = ("family", "kind", "hold", "reason", "timeframe", "side", "needs", "markets")
_JUDGED = ("state", "cause", "avg_r", "avg_r_low", "cost_r", "gross_r", "drop_r", "drop_usd", "trades", "independent_trades", "markets")


# ------------------------------------------------------------------ the file

def _read() -> Dict:
    """The file, or an empty one. A file that cannot be read is an error to the writer (``_edit``), not here."""
    try:
        d = state.read_json(FILE, {})
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    rows = [i for i in d.get("items") or [] if isinstance(i, dict) and i.get("id") and i.get("state") in STATES]
    return {"version": 1, "items": rows, "replays": d["replays"] if isinstance(d.get("replays"), dict) else {}}


def _edit(fn) -> Any:
    with state.exclusive(FILE):
        p = state.home() / FILE
        if p.exists():
            try:
                if not isinstance(json.loads(p.read_text()), dict):
                    raise ValueError
            except ValueError:           # nothing is thrown away, a broken file neither
                p.replace(p.with_name(f"{FILE}.broken-{int(time.time())}"))
        d = _read()
        before = json.dumps(d, sort_keys=True)
        out = fn(d)
        if json.dumps(d, sort_keys=True) != before:
            state.write_json(FILE, d)
        return out


def _text(v: Any, limit: int = 300) -> str:
    return auto_draft.plain(v, limit) if v else ""


def _facts(brief: Dict) -> Dict:
    g, v = brief.get("goal") or {}, brief.get("venue") or {}
    kinds: Dict[str, int] = {}
    for m in brief.get("markets") or []:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    return {"goal": g.get("kind"), "make_usd": g.get("make_usd"), "risk_usd": g.get("risk_usd"), "left_to_lose": g.get("left_to_lose"),
            "venue": v.get("name"), "source": v.get("source"), "fee_bps": v.get("fee_bps"), "slippage_bps": v.get("slippage_bps"),
            "min_order_usd": v.get("min_order_usd"), "max_order_usd": v.get("max_order_usd"),
            "data": list(brief.get("data") or []), "markets": kinds}


def _changed(old: Optional[Dict], new: Dict) -> List[str]:
    """What is different now, in words."""
    if not isinstance(old, dict):
        return []
    usd = lambda v: "none" if v is None else f"${v:,.2f}"     # noqa: E731
    words = {"make_usd": "the goal", "risk_usd": "the risk of a trade", "left_to_lose": "what may still be lost",
             "min_order_usd": "the smallest order", "max_order_usd": "your largest order"}
    out = [f"{w} went from {usd(old.get(k))} to {usd(new.get(k))}" for k, w in words.items() if old.get(k) != new.get(k)]
    if old.get("venue") != new.get("venue"):
        out.append(f"the venue is {new.get('venue') or 'not known'} now")
    elif (old.get("fee_bps"), old.get("slippage_bps")) != (new.get("fee_bps"), new.get("slippage_bps")):
        out.append("the costs of a trade changed")
    more = [n for n in new["data"] if n not in (old.get("data") or [])]
    if more:
        out.append(f"there is new data ({', '.join(n.replace('_', ' ') for n in more)})")
    if old.get("markets") != new.get("markets"):
        out.append("other markets are offered")
    return out


# ------------------------------------------------------------------ park, read, take

def _id(name: Optional[str], direction: Dict) -> str:
    key = f"name:{name}" if name else json.dumps([direction.get(k) for k in _DIRECTION], sort_keys=True)
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def _title(d: Dict) -> str:
    """A direction without a strategy, in words: Trend, crypto, held for days."""
    parts = [ideas.word(d["family"]) if d.get("family") else "any kind", str(d.get("kind") or "any market"),
             *([f"held for {d['hold']}"] if d.get("hold") else [])]
    return _text(", ".join(parts)[:1].upper() + ", ".join(parts)[1:], 80)


def park(item: Dict, brief: Optional[Dict] = None, now: Optional[float] = None) -> Dict:
    """Keep one idea. ``item``: ``direction``, ``why``, ``change``, ``cause``, and when it has code ``name``,
    ``markets``, ``source`` (the prices it was tested on) and ``judged``. Returns the entry as it is kept. Without a
    ``cause`` of the fit, the fit is asked for it, so that the right change brings it back."""
    now = int(time.time() if now is None else now)
    direction = {k: item["direction"][k] for k in _DIRECTION if (item.get("direction") or {}).get(k) is not None}
    name = item.get("name") or None
    if not name and not direction:
        raise ValueError("a parked idea needs a name or a direction")
    judged = {k: item["judged"][k] for k in _JUDGED if k in item["judged"]} if isinstance(item.get("judged"), dict) else None
    cause = item.get("cause") or "does_not_fit"
    if brief and cause == "does_not_fit":
        got = _fit_now({"direction": direction, "judged": judged}, brief)
        cause = got["cause"] or cause
    new = {"id": _id(name, direction), "name": name, "title": name or _title(direction), "idea": item.get("id"), "direction": direction,
           "text": _text(item.get("text"), 400), "why": _text(item.get("why")) or "It does not fit now.",
           "change": _text(item.get("change")) or None, "cause": cause,
           "markets": [str(m).upper() for m in item.get("markets") or []], "source": item.get("source") or None,
           "judged": judged, "facts": _facts(brief) if brief else None, "state": "parked",
           "files": auto_draft.digest_of(name) if name else None}

    def fn(d: Dict) -> Dict:
        old = next((i for i in d["items"] if i["id"] == new["id"]), None)
        if old is None:
            row = {**new, "parked_at": now, "seen_at": now, "times": 1, "back": None, "replay": None}
            d["items"].append(row)
            return row
        again = old["state"] != "parked" or old.get("files") != new["files"]     # a new stay, or new code: counted from now
        keep = {k: old.get(k) for k in ("text", "markets", "source", "judged", "facts", "idea") if not new[k]}
        old.update({**new, **keep, "seen_at": now, "times": int(old.get("times") or 0) + 1})
        if again:
            old.update(parked_at=now, back=None, replay=None)
        return old
    return _edit(fn)


def parked(state_: Optional[str] = "parked") -> List[Dict]:
    """The kept ideas, newest first. ``None``: also those that came back or were taken."""
    rows = [i for i in _read()["items"] if state_ is None or i["state"] == state_]
    return sorted(rows, key=lambda i: (-(i.get("parked_at") or 0), i["id"]))


def take(id_: str) -> bool:
    """One that came back is being worked on: it stays on record and is not offered again."""
    def fn(d: Dict) -> bool:
        row = next((i for i in d["items"] if i["id"] == id_), None)
        if row:
            row["state"] = "taken"
        return bool(row)
    return _edit(fn)


# ------------------------------------------------------------------ does it fit now?

def _fit_now(item: Dict, brief: Dict) -> Dict:
    got = idea_brief.fit(item["direction"], brief) if item["direction"].get("kind") else {"ok": True, "unknown": [], "cause": None}
    if got["ok"] and item.get("judged"):
        after = idea_brief.fit_after(item["judged"], brief)
        got = {**after, "unknown": sorted({*got["unknown"], *after["unknown"]})}
    return got


#: Under which name ``unknown`` lists the fact behind a cause.
_FACT_OF = {"costs": "costs", "risk": "order_size", "order_limit": "order_size", "market": "market", "min_markets": "market",
            "allowed": "market", "room": "room", "history": "history", "timeframe": "history", "short": "short"}


def recheck(brief: Dict, now: Optional[float] = None) -> List[Dict]:
    """Ask again for every parked idea. Returns those that came back, each with ``back`` = ``{"at", "why"}``.
    The others keep today's reason and change."""
    now = int(time.time() if now is None else now)
    facts = _facts(brief)

    def fn(d: Dict) -> List[Dict]:
        out = []
        for i in d["items"]:
            if i["state"] != "parked":
                continue
            got = _fit_now(i, brief)
            news = _changed(i.get("facts"), facts)
            if not got["ok"]:
                i.update(why=got["why"], change=got["change"], cause=got["cause"])
                if i.get("facts") is None:
                    i["facts"] = facts
                continue
            ours = i.get("cause") in idea_brief.CHANGE_COST
            if ours and (_FACT_OF.get(i["cause"]) in got["unknown"] or (i["cause"] == "risk" and "risk" in got["unknown"])):
                continue                     # what stopped it is not known now, so it is not known to be gone
            if not ours:                     # what may still be lost moves with every trade: that alone is no change
                news = [n for n in news if not n.startswith("what may still be lost")]
            if not ours and not news:        # parked for a reason the fit does not look at: only a change can end it
                if i.get("facts") is None:
                    i["facts"] = facts
                continue
            why = f"It fits now: {'; '.join(news[:3])}." if news else "It fits now: there is more history to test it on." \
                if i["cause"] in ("history", "timeframe") else "It fits now."
            i.update(state="back", back={"at": now, "why": _text(why)})
            out.append(dict(i))
        return out
    return _edit(fn)


# ------------------------------------------------------------------ forward, on prices nobody had seen

def _open(source: Optional[str]) -> bool:
    return source in auto_draft.OPEN_SOURCES or source in idea_brief._own_sources()


def _forward(item: Dict, symbol: str, venue: Optional[str]) -> Dict:
    """One market of one idea since it was parked, in the child: the same engine and costs as a backtest."""
    from . import backtest, costs, data, events, exits, funding, inputs, sessions, spec  # only the child needs them all
    cfg = state.load_config()
    s = spec.get(item["name"])
    source = item.get("source") or s.data or ""
    if not _open(source):
        raise ValueError(f"its prices come from {source or 'no known source'}, which is not read here")
    if s.is_universe:
        raise ValueError("it ranks markets against each other, which is not replayed")
    tf, start = data.timeframe_ms(s.timeframe), int(item["parked_at"] * 1000)
    if start + 2 * tf > time.time() * 1000:
        return {"trades": 0, "r": 0.0, "open": False, "trips": [], "to": None, "costs": ""}
    warm = max(s.lookback, 50)
    bars = min(MAX_BARS, warm + math.ceil((time.time() * 1000 - start) / tf) + 2)
    candles = data.load(source, symbol, s.timeframe, bars)
    if not candles or candles[-1]["ts"] < start:
        return {"trades": 0, "r": 0.0, "open": False, "trips": [], "to": None, "costs": ""}
    inputs.require(s, source)
    candles, _ = inputs.attach(s, source, symbol, candles)
    c = costs.charge(cfg, item["name"], symbol, venue=venue, measured=True, source=source)
    fund = funding.events_for(c["funding"], symbol, candles[0]["ts"], candles[-1]["ts"] + tf)
    res = backtest.run(s, candles, fee_bps=c["fee_bps"], slippage_bps=c["slippage_bps"], oos_fraction=0.0,
                       stop_slippage_bps=c["stop_slippage_bps"], funding_events=fund["events"],
                       trade_from_ts=start, exits=exits.effective(s, cfg), open_stop=sessions.open_stop(cfg, source, symbol, s.timeframe),
                       entry_gate=events.gate_for(s, symbol), wf_blocks=0)
    done = [t for t in res["trades"] if t.get("exit_reason") != "end" and idea_brief._num(t.get("r")) is not None]
    return {"trades": len(done), "r": round(sum(t["r"] for t in done), 3), "open": len(done) < len(res["trades"]),
            "trips": [{"at": int(t["exit_ts"] / 1000), "r": round(t["r"], 4)} for t in done], "to": int(candles[-1]["ts"] / 1000),
            "costs": c["says"]}


_CHILD = ("import sys; sys.path[0:1] = [%r]\n"
          "from dashboard import idea_park as m\nm.child()\n" % auto_draft.ROOT)


def child() -> None:
    """The other side of ``replay``: one idea in, its markets out. Writes nothing of the person's."""
    d = json.loads(sys.stdin.read())
    real, sys.stdout = sys.stdout, sys.stderr        # nothing a strategy prints can pass for the answer
    out = {}
    for m in d["item"]["markets"]:
        try:
            out[m] = _forward(d["item"], m, d["venue"])
        except Exception as e:  # noqa: BLE001 - one market without prices does not hide the others
            out[m] = {"error": auto_draft.plain(e, 200)}
    real.write(json.dumps({"markets": out}))
    real.flush()


def _in_child(item: Dict, venue: Optional[str], stop=None) -> Dict:
    home = str(state.home())
    got = agent_program.run([sys.executable, "-c", _CHILD], json.dumps({"item": item, "venue": venue}).encode(), cwd=home,
                            seconds=REPLAY_SECONDS, stop=stop, env=agent_program.clean_env(None, {"OPENTRADINGAGENTS_HOME": home}))
    try:
        if got["ended"] or got["rc"] != 0:
            raise ValueError({"timeout": f"it took longer than {REPLAY_SECONDS // 60} minutes", "stopped": "it was stopped"}.get(
                got["ended"] or "", "it did not finish"))
        out = json.loads(got["out"])["markets"]
        return out if isinstance(out, dict) else {}
    except (ValueError, KeyError, TypeError) as e:
        return {"": {"error": auto_draft.plain(e, 120)}}


def _sum(item: Dict, rows: Dict[str, Dict], now: int) -> Dict:
    good = {m: r for m, r in rows.items() if "error" not in r}
    trips = sorted(({**t, "market": m} for m, r in good.items() for t in r["trips"]), key=lambda t: t["at"])
    n, total = len(trips), round(sum(t["r"] for t in trips), 2)
    days = max(0, (now - item["parked_at"]) / 86_400)
    since = "today" if days < 1 else f"{days:.0f} day{'' if round(days) == 1 else 's'} ago"
    if not good:
        says = f"It could not be followed: {next(iter(rows.values()))['error'] if rows else 'no market is on record'}."
    elif not n:
        says = f"Parked {since}. No finished trade since."
    else:
        says = f"Parked {since}. Since then {n} trade{'' if n == 1 else 's'}, {'made' if total >= 0 else 'lost'} {times_risk(total)} after costs." + (
            " Too few to tell." if n < FEW else "")
    return {"at": now, "from": item["parked_at"], "to": max((r["to"] or 0 for r in good.values()), default=0) or None,
            "trades": n if good else None, "r": total if good else None, "avg_r": round(total / n, 3) if n else None,
            "open": any(r["open"] for r in good.values()), "trips": trips[-MAX_TRIPS:],
            "markets": {m: {k: r[k] for k in ("trades", "r", "open", "error") if k in r} for m, r in rows.items() if m},
            "costs": next((r["costs"] for r in good.values() if r.get("costs")), ""), "says": says}


def _quiet(now: float) -> bool:
    try:
        from . import auto_ideas  # lazy: it uses this module
        return bool(auto_ideas.quiet_until(now))
    except Exception:  # noqa: BLE001 - not known whether a candle closes: then not now
        return True


def replay(limit: int = 1, venue: Optional[str] = None, now: Optional[float] = None, stop=None) -> List[Dict]:
    """Follow up to ``limit`` parked ideas that have code, the one that waited longest first. Waits for
    each, so it is for a thread of the engine, never for a page. Returns the ideas it followed; an empty list
    when the day's share is used, a live candle is about to close, or nothing is due. ``venue``: whose costs
    are charged (a connection or a venue); without it those the app would pick."""
    t = time.time() if now is None else now
    out: List[Dict] = []
    for _ in range(max(0, limit)):
        if _quiet(t) or (stop is not None and stop.is_set()):
            break

        def claim(d: Dict) -> Optional[Dict]:
            """Counted before it runs, so a crash in the middle never makes it run again and again."""
            day = time.strftime("%Y-%m-%d", time.gmtime(t))
            used = d["replays"].get("n", 0) if d["replays"].get("day") == day else 0
            due = [i for i in d["items"] if i["state"] == "parked" and i.get("name") and i.get("markets")
                   and t - (i.get("tried_at") or i["parked_at"]) >= REPLAY_EVERY]
            if used >= REPLAYS_A_DAY or not due:
                return None
            row = min(due, key=lambda i: (i.get("tried_at") or 0, i["parked_at"]))
            row["tried_at"] = int(t)
            d["replays"] = {"day": day, "n": used + 1}
            return dict(row)
        item = _edit(claim)
        if item is None:
            break
        files = auto_draft.digest_of(item["name"])
        if files is None or files != item.get("files"):
            rows = {"": {"error": "its files are gone" if files is None else "its code was changed since it was parked"}}
        else:
            rows = _in_child({k: item[k] for k in ("name", "markets", "source", "parked_at")}, venue, stop)
        got = _sum(item, rows, int(t))

        def keep(d: Dict) -> Optional[Dict]:
            row = next((i for i in d["items"] if i["id"] == item["id"]), None)
            if row is None or row["parked_at"] != item["parked_at"]:
                return None
            old = row.get("replay")
            if got["trades"] is None and old and old.get("trades") is not None:    # what was found stays, with why it stands still
                got.update({**old, "problem": got["says"], "at": got["at"]})
            row["replay"] = got
            return dict(row)
        row = _edit(keep)
        if row:
            out.append(row)
    return out


def forward() -> Dict:
    """For What if: how the parked ideas would have done since they were parked. From the file only."""
    rows = [{"id": i["id"], "name": i["name"], "markets": i["markets"], "why": i["why"], "change": i["change"], "state": i["state"],
             "parked_at": i["parked_at"], **{k: (i.get("replay") or {}).get(k) for k in
                                            ("trades", "r", "avg_r", "open", "at", "says", "problem", "trips")}}
            for i in parked(None) if i.get("name")]
    seen = [r for r in rows if r["trades"]]
    n = len(seen)
    says = ("No parked idea has code to follow." if not rows else "No parked idea has a finished trade yet." if not n else
            f"{n} parked idea{'' if n == 1 else 's'} would have {'made' if sum(r['r'] for r in seen) >= 0 else 'lost'} {times_risk(sum(r['r'] for r in seen))} in "
            f"{sum(r['trades'] for r in seen)} trades after costs.")
    return {"rows": rows, "waiting": sum(r["trades"] is None for r in rows), "says": says,
            "note": "Followed on new prices only, one account's costs, no limits. It could not all have been traded, and it decides nothing."}
