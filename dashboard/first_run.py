"""The first run of Auto ideas: after the person's yes, Auto ideas is switched on and 5 ideas run one after the other,
so a new Desk fills up. "5 more" is the same thing again.

It starts nothing by itself: it is only on record here, in the state of ``auto_ideas.json``, and the engine of Auto ideas
(``auto_ideas.Engine``) does the ideas by its own steps, under its own lock and against the same bar. Every change is made by
the one writer of that file (``auto_ideas._update``), so two starts, a stop or a second program can never meet halfway.

**The rules.** It counts toward the daily limit; only "5 more" may go over it, after a yes that holds for that run and never
changes the setting. While it is going no scheduled idea and no "run one now" comes in between. An idea without a result counts as
unfinished and the next one starts, but the same technical trouble twice in a row holds it up (``WAITS``: it goes on by itself, once)
or ends it. Turning Auto ideas off or pausing it ends it. It goes on after a reload or a restart, never from the start, and
not by itself when the app was off for over a day.

**The offer** (``offer``) is for somebody who never used Auto ideas. After "Not now" it comes once more, when a goal or a
venue is newly set, and never again.
"""
import threading
import time
from typing import Any, Dict, List, Optional

from . import agent_program, costs, example, locked_code, state

COUNT = 5
ACTIVE, ENDED = ("running", "waiting"), ("stopped", "done")
DAY = 86_400                    # off for longer: it waits for a yes
BEAT = 600                      # how often it is written down that the app is there
WAIT, AGAIN, LOOK_AGAIN = 1800, 60, 30      # held up by a busy agent or price source, signed out once, no agent program
#: Technical troubles that end by themselves. After ``WAIT`` one more idea is tried; every other one needs the person.
WAITS = ("limit", "prices", "timeout", "failed")

NO_AGENT = "No agent program was found on this computer: install Claude Code and sign in to it first."
SIGNED_OUT = "Your agent program is signed out: open Claude Code in a terminal and sign in first."
NO_SANDBOX = "Auto ideas needs the system's own sandbox, and none works on this computer (on Linux, install bubblewrap)."

#: Why it is held up, and why it ended. ``{at}``, ``{done}``, ``{left}``, ``{limit}`` and ``{text}`` are filled in when it is read.
_WAITING = {"limit": "Your AI plan has no room left right now, so the next idea is tried at {at}.",
            "prices": "The price source is busy, so the next idea is tried at {at}.",
            "timeout": "Your agent took too long twice, so the next idea is tried at {at}.",
            "failed": "Your agent gave no answer twice, so the next idea is tried at {at}.",
            "no_agent": "Your agent program is not on this computer now, and the next idea starts when it is back.",
            "crowded": "Your computer is very busy now, so the next idea waits until it is calmer.",
            "quiet": "A candle of a live strategy is about to close, so the next idea starts at {at}."}
_STOPPED = {"you": "You stopped it after {done}.", "off": "You turned Auto ideas off after {done}.", "paused": "You paused Auto ideas after {done}.",
            "day": "The app was off for over a day, so it waits for you: start again to try the other {left}.",
            "cap": "Today's limit of {limit} ideas is reached after {done}.",
            "nothing": "Nothing fits this account now. {text}",
            "sandbox": "The system's sandbox did not work just now, and the code of an idea never runs without it: start again later.",
            "signed_out": "Your agent program is signed out: sign in to it, then start again.",
            "limit": "Your AI plan still has no room left: start again later.",
            "prices": "The price source is still busy: start again later.",
            "timeout": "Your agent still takes too long: start again later.",
            "failed": "Your agent still gives no answer: start again later.",
            "model": "Your agent does not know the model in the settings: pick another one, then start again.",
            "old": "Your agent program is too old for Auto ideas: update it, then start again."}


def _ai():
    from . import auto_ideas        # lazy: it uses this module
    return auto_ideas


def _ideas(n: int) -> str:
    return f"{n} idea{'' if n == 1 else 's'}"


# ------------------------------------------------------------------ what is on record

def active(st: Dict) -> bool:
    return (st.get("first") or {}).get("state") in ACTIVE


def check(st: Dict) -> None:
    """What ``auto_ideas.json`` holds of it, or ValueError."""
    f, o = st.get("first"), st.get("offer")
    num = _ai()._num
    if f is not None and not (isinstance(f, dict) and f.get("state") in (*ACTIVE, *ENDED) and isinstance(f.get("ids"), list)
                              and all(isinstance(x, str) for x in f["ids"]) and isinstance(f.get("wanted"), int) and f["wanted"] > 0
                              and num(f.get("started_at")) and num(f.get("seen"))
                              and all(f.get(k) is None or num(f[k]) for k in ("until", "ended_at"))
                              and isinstance(f.get("same") or {}, dict) and (f.get("few") is None or isinstance(f["few"], list) and len(f["few"]) == 2)):
        raise ValueError("its first run is not readable")
    if o is not None and not (isinstance(o, dict) and num(o.get("times")) and isinstance(o.get("venues"), list)):
        raise ValueError("its answer to the offer is not readable")


def _end(f: Dict, word: str, why: Optional[str], now: float, text: Optional[str] = None) -> None:
    f.update(state=word, why=why, text=text, until=None, same=None, ended_at=int(now))


def _hold(f: Dict, why: str, until: float) -> None:
    f.update(state="waiting", why=why, until=until)


def switched(d: Dict, now: float) -> None:
    """Auto ideas was turned off or paused: that ends it too."""
    s = d["settings"]
    if active(d["state"]) and (s["paused"] or not s["on"]):
        _end(d["state"]["first"], "stopped", "paused" if s["on"] else "off", now)


def begun(st: Dict, run_id: str, now: float) -> bool:
    """The engine puts its next idea on record. False when there is none to start any more."""
    f = st.get("first") or {}
    if f.get("state") not in ACTIVE or len(f["ids"]) >= f["wanted"]:
        return False
    f.update(ids=[*f["ids"], run_id], state="running", why=None, until=None, seen=now)
    return True


def ended(d: Dict, run_id: str, kind: Optional[str], listed: bool = True, text: Optional[str] = None, now: Optional[float] = None) -> None:
    """An idea ended. ``kind``: the technical trouble that ended it, if one did. ``listed`` False: nothing was asked, so there is no
    idea and it does not count."""
    f, now = d["state"].get("first"), time.time() if now is None else now
    if not f or run_id not in f["ids"]:
        return
    if not listed:
        f["ids"] = [x for x in f["ids"] if x != run_id]
    if f["state"] not in ACTIVE:
        return                  # it was ended while the idea ran
    n = (f.get("same") or {}).get("n", 0) + 1 if kind and (f.get("same") or {}).get("kind") == kind else 1
    f["same"] = {"kind": kind, "n": n} if kind else None
    if kind == "nothing":
        _end(f, "stopped", kind, now, text)
    elif len(f["ids"]) >= f["wanted"]:
        _end(f, "done", None, now)
    elif kind and n == 2 and kind in WAITS:
        _hold(f, kind, now + WAIT)
    elif kind and n >= 2:
        _end(f, "stopped", kind if kind in _STOPPED else "same", now, text)
    elif not listed:
        f["until"] = now + AGAIN


def beat(now: float) -> None:
    """Called by the engine on every look: that the app is there. When it was not for over a day, the run is held for a yes."""
    ai = _ai()
    f = ai._read()["state"].get("first") or {}
    if f.get("state") not in ACTIVE or abs(now - f["seen"]) < BEAT:
        return

    def fn(d: Dict) -> None:
        g = d["state"].get("first") or {}
        if g.get("state") in ACTIVE:
            if now - g["seen"] > DAY:
                _end(g, "stopped", "day", now)
            g["seen"] = now
    ai._update(fn)


def next_one(now: float) -> bool:
    """Whether the engine may start the next idea now. If not, why is on record. Only while ``active`` and nothing runs."""
    ai = _ai()
    d = ai._read()
    s, f = d["settings"], d["state"]["first"]

    def put(change, *a: Any) -> bool:
        def fn(x: Dict) -> None:
            g = x["state"].get("first") or {}
            if g.get("state") in ACTIVE and g["started_at"] == f["started_at"]:
                change(g, *a)
        ai._update(fn)
        return False
    if len(f["ids"]) >= f["wanted"]:
        return put(_end, "done", None, now)
    if f.get("until") and now < f["until"]:
        return False
    if not f.get("over") and len(ai._today(ai.ideas(), now)) >= s["max_per_day"]:
        return put(_end, "stopped", "cap", now)
    quiet = ai.quiet_until(now)
    if quiet:
        return put(_hold, "quiet", quiet)
    if ai.crowded():
        return put(_hold, "crowded", now + ai.WAIT_CROWDED)
    if not agent_program.find():
        return put(_hold, "no_agent", now + LOOK_AGAIN)
    if not locked_code.can_lock():
        return put(_end, "stopped", "sandbox", now)
    return True


# ------------------------------------------------------------------ is this computer ready

_looked: Dict[str, Any] = {}
#: Set when a page asked and nobody looked yet, or a trouble was found a while ago: the engine then looks again.
asked = threading.Event()


def look() -> Optional[str]:
    """Why no idea can run here, or None. It starts the sandbox and asks the agent program whether it is signed in, which uses nothing
    of the plan. A second or two: for a start and the engine, never for a page that only reads."""
    program = agent_program.find()
    said = (NO_AGENT if not program else NO_SANDBOX if not locked_code.can_lock(fresh=True) else
            SIGNED_OUT if agent_program.signed_out(program) else None)
    _looked.update(path=(program or {}).get("path"), said=said, at=time.monotonic())
    return said


def _problem() -> Optional[str]:
    """The same from what is known already."""
    program = agent_program.find()
    if not program:
        return NO_AGENT
    here = _looked.get("path") == program["path"]
    if not here or _looked["said"] and time.monotonic() - _looked["at"] > AGAIN:
        asked.set()
    return _looked["said"] if here else None


# ------------------------------------------------------------------ the offer

def cost(count: int = COUNT) -> str:
    second = " One or two more for each idea that passes, to check it with a second build." if _ai()._read()["settings"]["second_build"] else ""
    return f"Uses your own AI plan: usually {count} to {2 * count} questions.{second} An idea that passes starts on paper, never with real money."


def _set_now() -> Dict[str, Any]:
    """Whether there is a goal, and the venues that are picked or connected."""
    p = state.profile()
    picked = p.get("venues") or []
    names = {costs._key(v) for v in ([picked] if isinstance(picked, str) else picked)}
    try:
        names |= {costs.venue_of(c) for c in costs._connections().values() if isinstance(c, dict)}
    except (OSError, ValueError):
        pass
    return {"goal": bool(p.get("goal_kind") or p.get("goal")), "venues": sorted(str(n) for n in names - {"later", "", "none"})}


def _for_whom(d: Dict, rows: List[Dict]) -> bool:
    """Only somebody who never used Auto ideas: never switched it, no idea on the list, no earlier count."""
    st = d["state"]
    return not (d["problem"] or d["settings"]["on"] or "next_at" in st or st.get("run") or st.get("first") or d["before"] or rows)


def _newly(o: Optional[Dict]) -> Optional[str]:
    """What was set since the one "Not now", or None."""
    if not o or o["times"] != 1:
        return None
    now = _set_now()
    return "venue" if set(now["venues"]) - set(o["venues"]) else "goal" if now["goal"] and not o.get("goal") else None


def offer(d: Dict, rows: List[Dict]) -> Optional[Dict]:
    if not _for_whom(d, rows):
        return None
    because, said, n = _newly(d["state"].get("offer")), _problem(), min(COUNT, d["settings"]["max_per_day"])
    return {"show": bool(because), "because": because, "ready": not said, "problem": said, "cost": cost(n), "count": n}


def not_now(source: str) -> None:
    """The person said Not now. The later prompt comes once; a Not now to that one is the last word."""
    ai = _ai()

    def fn(d: Dict) -> None:
        o = d["state"].get("offer")
        d["state"]["offer"] = {"at": int(time.time()), "times": 2 if o and (o["times"] > 1 or _newly(o)) else 1, **_set_now()}
        state.journal("auto_ideas_set", source=source, changed={"first_run": "not_now"}, old={})
    if _for_whom(ai._read(), ai.ideas()):       # nothing is written for somebody it is not for
        ai._update(fn)


def for_next() -> Optional[Dict]:
    """For ``next``: the run that is going on, or the offer nobody has answered. Only reads. ``{"says", "command", "ask"}``."""
    ai = _ai()
    d, rows = ai._read(), ai.ideas()
    st = d["state"]
    if active(st):
        return {"ask": False, "says": view(d, rows)["says"], "command": "opentradingagents auto-ideas first-run"}
    if _for_whom(d, rows) and not st.get("offer"):
        return {"ask": True, "says": "Want your agent to find ideas for you? It writes 5 and the app tests each one. Say yes in the chat or on the Desk.",
                "command": "opentradingagents auto-ideas first-run start"}
    return None


# ------------------------------------------------------------------ what the page shows

def _room(d: Dict, rows: List[Dict], now: float) -> int:
    ai = _ai()
    return max(0, d["settings"]["max_per_day"] - len(ai._today(rows, now)) - (1 if ai._running(d["state"]) else 0))


def view(d: Dict, rows: List[Dict], now: Optional[float] = None) -> Optional[Dict]:
    """The run for the page, or None when there never was one."""
    ai, f, now = _ai(), d["state"].get("first"), time.time() if now is None else now
    if not f:
        return None
    ends = [r["result"] for r in rows if r["id"] in f["ids"]]
    n = {"pass": ends.count("pass"), "fail": ends.count("fail"), "unfinished": ends.count("unfinished")}
    run = ai._running(d["state"])
    mine = run["id"] if run and run["id"] in f["ids"] else None
    more = None
    if f["state"] in ENDED:
        over = max(0, COUNT - _room(d, rows, now))
        more = {"count": COUNT, "over_limit": over, "asks": _asks(over, d["settings"]["max_per_day"]) if over else None}
    return {"state": f["state"], "wanted": f["wanted"], "done": len(ends), "passed": n["pass"], "failed": n["fail"], "unfinished": n["unfinished"],
            "ids": list(f["ids"]), "now": mine, "started_at": int(f["started_at"]), "ended_at": f.get("ended_at"),
            "left": max(0, f["wanted"] - len(ends)) if f["state"] == "stopped" else 0,
            "says": _says(f, n, len(ends), bool(mine), bool(run), d["settings"]["max_per_day"]), "more": more}


def would_run() -> int:
    """How many ideas a start would try now: those left of a stopped run, else 5, and never more than fit today."""
    ai = _ai()
    d, rows = ai._read(), ai.ideas()
    f = view(d, rows)
    return min(f["left"] if f and f["left"] else COUNT, _room(d, rows, time.time()))


def _asks(over: int, limit: int) -> str:
    return (f"{COUNT} more go {over} over today's limit of {limit} ideas: allow that for this run only? "
            f"Your setting stays at {limit}.")


def _says(f: Dict, n: Dict, done: int, mine: bool, busy: bool, limit: int) -> str:
    few = f" Today's limit of {f['few'][0]} ideas leaves room for {f['few'][1]}." if f.get("few") else ""
    if f["state"] == "done":
        none = f", {n['unfinished']} had no result" if n["unfinished"] else ""
        return (f"{_ideas(done)} tried: {n['pass']} passed, {n['fail']} did not{none}."
                + (" Most ideas fail, so this is normal." if not n["pass"] else "") + few.replace("leaves", "left"))
    if f["state"] == "running" and mine:
        return f"Idea {done + 1} of {f['wanted']} is being tried.{few}"
    if f["state"] == "running":
        return f"Idea {done + 1} of {f['wanted']} starts {'when the one that runs now is done' if busy else 'in a moment'}.{few}"
    words = {"at": _ai()._clock(f["until"]) if f.get("until") else "", "done": _ideas(done), "left": max(0, f["wanted"] - done), "limit": limit,
             "text": f.get("text") or ""}
    if f["state"] == "waiting":
        return _WAITING.get(str(f.get("why")), "The next idea waits a moment.").format(**words)
    return _STOPPED.get(str(f.get("why")), "The same trouble came twice, so it stopped: {text}").format(**words).strip()


# ------------------------------------------------------------------ what the person does

def _new(d: Dict, ids: List[str], wanted: int, now: float, **more: Any) -> None:
    d["state"]["first"] = {"state": "running", "wanted": wanted, "ids": ids, "started_at": int(now), "ended_at": None, "why": None, "text": None,
                           "until": None, "seen": now, "same": None, "over": False, "few": None, **more}


def start(source: str, now: Optional[float] = None) -> None:
    """After the person's yes: Auto ideas on, a pass goes on paper by itself (what the offer says, never further), and the first
    ideas one after the other, as many as still fit today. One that was
    stopped goes on with the ideas that are left. Raises :class:`auto_ideas.Busy`."""
    ai, now = _ai(), time.time() if now is None else now
    said = look()
    if said:
        raise ai.Busy(said)
    none_yet = example.none_yet()

    def fn(d: Dict) -> None:
        s, st = d["settings"], d["state"]
        f = st.get("first")
        if active(st):
            raise ai.Busy("The first ideas are being tried already.")
        rows = ai.ideas()
        before = [x for x in f["ids"] if x in {r["id"] for r in rows}] if f else []
        run = ai._running(st)
        if f and run and run["id"] in f["ids"]:
            raise ai.Busy("The idea you stopped is still ending. Try again in a moment.")
        left = f["wanted"] - len(before) if f else COUNT
        if f and (f["state"] == "done" or left <= 0):
            raise ai.Busy("The first ideas were tried already. Ask for 5 more instead.")
        room = _room(d, rows, now)
        if not room:
            raise ai.Busy(f"Today's limit of {s['max_per_day']} ideas is reached. Start again tomorrow.")
        old = {k: s[k] for k in ("on", "paused", "to_paper")}
        if _for_whom(d, rows):      # the yes was to ideas that go on paper: somebody who chose that setting before keeps it
            s["to_paper"] = True
            if none_yet:
                st["example"] = {"state": "wanted"}      # the engine puts it on paper, once (example.py)
        s.update(on=True, paused=False)
        ai._switched(d, now)
        st.pop("seed", None)
        _new(d, before, len(before) + min(left, room), now, few=[s["max_per_day"], room] if room < left else None,
             **({"started_at": f["started_at"]} if f else {}))
        changed = {k: s[k] for k in old if s[k] != old[k]}
        state.journal("auto_ideas_set", source=source, changed={**changed, "first_run": "start"}, old={k: old[k] for k in changed})
    ai._update(fn)


def more(over_limit_ok: Any, source: str, now: Optional[float] = None) -> None:
    """5 further ideas. Over the daily limit only with a yes, for this run alone."""
    ai, now = _ai(), time.time() if now is None else now
    if over_limit_ok is not None and not isinstance(over_limit_ok, bool):
        raise ValueError("over_limit_ok must be true or false")
    said = look()
    if said:
        raise ai.Busy(said)

    def fn(d: Dict) -> None:
        s, st = d["settings"], d["state"]
        if not st.get("first"):
            raise ai.Busy("There was no first run yet. Start that one first.")
        if active(st):
            raise ai.Busy("The first ideas are still being tried.")
        if not s["on"]:
            raise ai.Busy("Auto ideas is off. Turn it on first.")
        if s["paused"]:
            raise ai.Busy("Auto ideas is paused. Resume it first.")
        over = max(0, COUNT - _room(d, ai.ideas(), now))
        if over and not over_limit_ok:
            raise ai.Busy(_asks(over, s["max_per_day"]))
        for k in ("asked", "seed", "fails", "note", "block"):
            st.pop(k, None)
        _new(d, [], COUNT, now, over=bool(over))
        state.journal("auto_ideas_set", source=source, changed={"first_run": "more", **({"over_limit": over} if over else {})}, old={})
    ai._update(fn)


def stop(source: str, now: Optional[float] = None) -> None:
    """End it, with the idea in progress. Auto ideas itself stays on."""
    ai, now = _ai(), time.time() if now is None else now

    def fn(d: Dict) -> None:
        st = d["state"]
        if not active(st):
            raise ai.Busy("The first ideas are not being tried now, so there is nothing to stop.")
        run = st.get("run")
        if run and run["id"] in st["first"]["ids"]:
            st["halt"] = run["id"]          # the engine ends it on its next look
        _end(st["first"], "stopped", "you", now)
        state.journal("auto_ideas_set", source=source, changed={"first_run": "stop"}, old={})
    ai._update(fn)


def act(action: Any, source: str, over_limit_ok: Any = None) -> None:
    """One of the four things a page or the command line can ask for."""
    if action == "start":
        start(source)
    elif action == "stop":
        stop(source)
    elif action == "more":
        more(over_limit_ok, source)
    elif action == "not_now":
        not_now(source)
    else:
        raise ValueError("say what to do: start, stop, more or not_now")
