"""Auto ideas: while the dashboard runs, the person's own agent writes one new idea on a schedule, and
this app tests it. Off until the person turns it on.

One run, always the same steps, one at a time:

1. **idea**: the agent program is asked for one idea (``agent_program.ask``). It only writes text: it has
   no tools, no files, no network and no key. The answer is checked by the app (``auto_draft``), with one
   repair round. A draft that is not clean is thrown away.
2. **plan**: the app writes the two files and locks the test plan before any result (``testplan.lock``).
3. **testing**: the app backtests the planned markets with the person's costs, in a process of its own at
   low priority with a time limit. Nothing is tuned and nothing is tried again.
4. **result**: the app's own pass rules decide, and the bar in the settings, which can only be stricter.
   A pass starts on paper when the person switched that on, by the same function as "Try it on paper".

**The code nobody has read** never runs in this process, nor in any that can reach a file, a key or the
network: ``locked_code``. Without a sandbox that works on this system Auto ideas cannot be turned on.

**What it can never do.** It places no order and knows no way to one: this module imports no adapter and
no trader, and it goes no further than paper. It changes no limit, no connection and no trade setting.
A news check and every other hold before paper hold here too.

**What it never slows.** The waiting is done on a thread of its own, the work in other processes, and it
holds no lock while it waits. No run starts in the ten minutes before a candle of a live strategy closes.

**Stored** in the app home: ``auto_ideas.json`` (settings and state, one writer at a time) and
``auto_ideas.jsonl`` (one line per idea, written once). A run is on record before it starts and its result
before paper starts, so one that is cut off ends as unfinished, never runs twice and never starts paper
twice. A settings file that cannot be read means off, and says so. ``before`` adds an earlier count to
the tally, for somebody who tried ideas another way first.

A run the computer slept through is not made up. After ``FAILS`` runs in a row that did not finish it
pauses itself and says why.
"""
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import agent_models, agent_program, auto_draft, costs, data, deployments, kept, locked_code, newsgate, spec, state, versions

try:
    import fcntl
except ImportError:  # Windows: nothing stops a second dashboard on the same home there
    fcntl = None  # type: ignore

FILE, LOG, LEASE = "auto_ideas.json", "auto_ideas.jsonl", "auto_ideas.running"
HOURS, PER_DAY = (2, 4, 8, 24), (4, 8, 12)
MARKETS = tuple(auto_draft.ASSETS)
FAILS = 3
GRACE = 900                     # a run this late was slept through, not delayed
QUIET_BEFORE, QUIET_AFTER = 600, 60   # around a candle close of a live strategy
ASKED_FOR = 900                 # how long "run one now" from the command line waits for its moment
TEST_SECONDS = 1200             # one backtest
CLI_SECONDS = 180               # every other command of ours
CONFIRM_BARS = 400
ETA = {"idea": 150, "plan": 15, "testing": 60, "result": 5}

#: The bar: its key here, and the app's pass rule it may only tighten. The newest part has no such rule: it
#: must be above ``OOS_MIN`` unless the person asks for more.
BAR = {"trades_min": "trades_min", "sharpe_min": "sharpe_min", "profit_factor_min": "profit_factor_min",
       "max_drawdown_pct": "max_drawdown_pct", "oos_min": None}
OOS_MIN = 0.0
_RANGE = {"trades_min": (1, 10_000), "sharpe_min": (0, 20), "profit_factor_min": (0, 50), "max_drawdown_pct": (0.1, 100),
          "oos_min": (0, 1000)}
DEFAULTS: Dict[str, Any] = {"on": False, "paused": False, "every_hours": 4, "markets": ["crypto", "stocks"],
                            "max_per_day": 8, "model": "", "to_paper": False, "bar": {}}
PAGE_ONLY = "that is your own choice: make it on the dashboard page"

HOW = {
    "steps": [
        {"title": "You turn it on", "says": "Pick how often, which markets and a daily limit. It is off until you do."},
        {"title": "Your agent writes one idea", "says": "It is sent the markets to choose from, the name and first line of "
                                                        "each of your strategies, your goal and the last ideas. No keys, "
                                                        "no balances, no trades. It has no tools and sees no files."},
        {"title": "The plan is locked", "says": "The market, the history, the costs and the pass bar are fixed before any "
                                                "result is seen."},
        {"title": "The app tests it", "says": "It runs the rules once over years of prices, with the fees, slippage and "
                                              "funding you would pay."},
        {"title": "You see one clear result", "says": "A fail shows the one reason. A pass starts on paper, if you "
                                                      "switched that on."},
        {"title": "Never live without you", "says": "Real money is always your own step. Auto ideas cannot trade and cannot "
                                                    "change a limit."}],
    "notes": ["It uses your own AI plan.", "It runs only while the dashboard is open.", "It stops at your daily limit.",
              "Most ideas fail. The more you try, the more can pass by luck."]}


class PageOnly(ValueError):
    """A change only the person makes, on the dashboard page."""


class Busy(ValueError):
    """Not now: one runs, the daily limit is reached, or it is off."""


# ================================================================== the settings

def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _clean(key: str, v: Any) -> Any:
    """One setting, checked, or ValueError in plain words."""
    if key in ("on", "paused", "to_paper"):
        if not isinstance(v, bool):
            raise ValueError(f"{key} must be true or false")
        return v
    if key in ("every_hours", "max_per_day"):
        allowed = HOURS if key == "every_hours" else PER_DAY
        if isinstance(v, bool) or v not in allowed:
            raise ValueError(f"{key} must be one of {', '.join(map(str, allowed))}")
        return int(v)
    if key == "markets":
        if not isinstance(v, list) or not v or any(m not in MARKETS for m in v):
            raise ValueError(f"markets must be one or more of {', '.join(MARKETS)}")
        return [m for m in MARKETS if m in v]
    if key == "model":
        v = agent_models.clean_label(v)
        if v and not agent_program.is_model_id(v):
            raise ValueError("the model must be a model's own id, without spaces, or empty for your default model")
        return v
    if key == "bar":
        if not isinstance(v, dict) or set(v) - set(BAR):
            raise ValueError(f"the bar holds {', '.join(BAR)}")
        for k, x in v.items():
            lo, hi = _RANGE[k]
            if not _num(x) or not lo <= x <= hi or (k == "trades_min" and x != int(x)):
                raise ValueError(f"{k} must be a {'whole ' if k == 'trades_min' else ''}number from {lo:g} to {hi:g}")
        return {k: int(x) if k == "trades_min" else float(x) for k, x in v.items()}
    raise ValueError(f"unknown setting {auto_draft.plain(key, 40)!r}")


def _before(v: Any) -> Dict:
    if not isinstance(v, dict) or any(isinstance(v.get(k), bool) or not isinstance(v.get(k), int) or v[k] < 0
                                      for k in ("tried", "passed")) or v["passed"] > v["tried"] or v["tried"] > 1_000_000:
        raise ValueError("the earlier count is TRIED:PASSED, two whole numbers, e.g. 120:6")
    return {"tried": v["tried"], "passed": v["passed"], "says": auto_draft.plain(v.get("says"), 160)}


def _read() -> Dict:
    """The file as stored, checked: ``{"settings", "state", "before", "problem"}``. Never raises."""
    out = {"settings": json.loads(json.dumps(DEFAULTS)), "state": {}, "before": None, "problem": None}
    try:
        raw = state.read_json(FILE, None)
        if raw is None:
            return out
        if not isinstance(raw, dict) or not isinstance(raw.get("settings"), dict) or not isinstance(raw.get("state"), dict):
            raise ValueError("not the settings of Auto ideas")
        out["settings"].update({k: _clean(k, v) for k, v in raw["settings"].items()})
        out["before"] = _before(raw["before"]) if raw.get("before") is not None else None
        st = raw["state"]
        if any(st.get(k) is not None and not _num(st[k]) for k in ("next_at", "last_start", "asked", "fails")) or \
                any(st.get(k) is not None and not isinstance(st[k], dict) for k in ("run", "note", "block", "stopped")):
            raise ValueError("its state is not readable")
        out["state"] = st
    except Exception as e:  # noqa: BLE001 - whatever is wrong with it: off, and said
        # the strict side of everything, so writing it again from a command loosens nothing
        return {"settings": {**json.loads(json.dumps(DEFAULTS)), "to_paper": False}, "state": {}, "before": None,
                "problem": f"{FILE} could not be read ({auto_draft.plain(e, 100)}), so Auto ideas is off. "
                           f"Check the settings and turn it on again."}
    return out


def _update(fn: Callable[[Dict], Any]) -> Any:
    """Read, change and write the file with one writer at a time."""
    with state.exclusive(FILE):
        d = _read()
        out = fn(d)
        if d["problem"]:   # keep what could not be read, for whoever wants to look
            try:
                (state.home() / FILE).replace(state.home() / (FILE + ".damaged"))
            except OSError:
                pass
        state.write_json(FILE, {k: d[k] for k in ("settings", "state", "before") if d[k] is not None})
        return out


def _stricter(key: str, a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None:
        return b if a is None else a
    return min(a, b) if key.startswith("max_") else max(a, b)


def bar_of(stored: Dict, rules: Dict) -> Dict:
    """The bar in force: the app's own pass rules, and what is stored here where that is stricter. A rule
    the person switched off falls back to the app's default, so there is always a bar."""
    out = {}
    for k, rule in BAR.items():
        if rule is None:
            out[k] = stored.get(k, OOS_MIN)
            continue
        now = rules.get(rule)
        out[k] = _stricter(k, stored.get(k), state.DEFAULT_CONFIG["rules"][rule] if now is None and k not in stored else now)
    return out


def _rules() -> Dict:
    try:
        return state.load_config()["rules"]
    except Exception:  # noqa: BLE001 - an unreadable config judges by the app's defaults
        return dict(state.DEFAULT_CONFIG["rules"])


def set_settings(changes: Any, source: str, page: bool = False) -> None:
    """Change any of the settings. Paper by itself and a looser bar are the person's own (``page``)."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("say which setting to change")
    new = {k: _clean(k, v) for k, v in changes.items()}
    if new.get("on"):
        new.setdefault("paused", False)      # turning it on means it runs
        if not locked_code.can_lock(fresh=True):
            raise ValueError(locked_code.NO_WALL)

    def fn(d: Dict) -> None:
        old, rules = d["settings"], _rules()
        if new.get("to_paper") and not old["to_paper"] and not page:
            raise PageOnly(f"putting a pass on paper by itself: {PAGE_ONLY}")
        if "bar" in new:
            now = bar_of(old["bar"], rules)
            for k, v in new["bar"].items():
                rule = rules.get(BAR[k]) if BAR[k] else None
                if rule is not None and _stricter(k, v, rule) != v:
                    raise ValueError(f"{k} {v:g} is looser than your own pass rule ({rule:g}). The bar can only be stricter; "
                                     f"the pass rule itself is under Pass rules")
                if _stricter(k, v, now[k]) != v and not page:
                    raise PageOnly(f"changing {k} from {now[k]:g} to {v:g} lets a weaker idea pass: {PAGE_ONLY}")
            new["bar"] = {**old["bar"], **new["bar"]}
        was = {k: old[k] for k in new}
        old.update(new)
        if "on" in new and new["on"] != was["on"] or "paused" in new and new["paused"] != was["paused"]:
            _switched(d, time.time())
        elif "every_hours" in new and d["state"].get("last_start"):
            d["state"]["next_at"] = max(time.time(), d["state"]["last_start"] + new["every_hours"] * 3600)
        changed = {k: new[k] for k in new if new[k] != was[k]}
        if changed:
            state.journal("auto_ideas_set", source=source, changed=changed, old={k: was[k] for k in changed})
    _update(fn)


def _switched(d: Dict, now: float) -> None:
    """Turned on, off, paused or resumed: when the next run is, and a clean slate for the counts."""
    st = d["state"]
    for k in ("fails", "stopped", "note", "asked", "block"):
        st.pop(k, None)
    st["next_at"] = max(now, (st.get("last_start") or 0) + d["settings"]["every_hours"] * 3600) \
        if d["settings"]["on"] and not d["settings"]["paused"] else None


def set_before(text: str, source: str) -> None:
    """An earlier count (``120:6``), only while there is no idea on the list."""
    m = re.fullmatch(r"\s*(\d{1,7})\s*:\s*(\d{1,7})\s*", text or "")
    b = _before({"tried": int(m.group(1)), "passed": int(m.group(2)), "says": "tried before Auto ideas"} if m else None)

    def fn(d: Dict) -> None:
        if ideas() or d["state"].get("run"):
            raise ValueError("an earlier count can only be added while the list is empty")
        d["before"] = b
        state.journal("auto_ideas_set", source=source, changed={"before": b}, old={})
    _update(fn)


# ================================================================== the list

def ideas() -> List[Dict]:
    """Every idea, oldest first. A line that cannot be read is skipped."""
    p = state.home() / LOG
    if not p.exists():
        return []
    rows, seen = [], set()
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] not in seen and \
                r.get("result") in ("pass", "fail", "unfinished") and isinstance(r.get("number"), int) and _num(r.get("at")):
            seen.add(r["id"])
            rows.append(r)
    return rows


def _shown(rows: List[Dict]) -> List[Dict]:
    """Rows for the page: whether each is on paper now, and a link while its strategy is there."""
    try:
        now = versions.in_play()
        paper = {(d.get("strategy"), d.get("symbol")) for d in now["items"] if d.get("mode") == "paper"}
    except Exception:  # noqa: BLE001 - an unreadable file says nothing about paper, nor about what runs
        now, paper = {"items": [], "cfg": {}, "held": None}, set()
    names, base = {p[0] for p in paper}, spec.user_dir()
    out = []
    for r in rows:
        name = r.get("name")
        here = bool(name) and r["result"] != "unfinished" and (base / str(name) / "strategy.md").is_file()
        out.append({**{k: r.get(k) for k in ("id", "number", "name", "asset", "market", "text", "at", "result", "reason", "why",
                                             "model", "markets", "confirm", "paper_note", "used")},
                    "code": deployments.auto_code(str(name), now=now).get("auto_code") if here else None,
                    "on_paper": name in names, "plan_locked": bool(r.get("plan_locked")), "measures": r.get("measures") or [],
                    "strategy_href": f"#strategy/{name}" if here else None})
    return out


def listing(before: Optional[int] = None, limit: int = 50) -> Dict:
    rows = [r for r in reversed(ideas()) if before is None or r["number"] < before]
    limit = max(1, min(int(limit), 200))
    return {"ideas": _shown(rows[:limit]), "more": len(rows) > limit}


def dashboard_runs() -> bool:
    """Whether a dashboard is open on this home, which does the runs: it holds the lease. For a command."""
    if not fcntl:
        return False
    try:
        with open(state.home() / LEASE, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True


def _day(at: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(at))


def _tomorrow(now: float) -> float:
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, 0, 0, 0, 0, 0, -1))


def _today(rows: List[Dict], now: float) -> List[Dict]:
    return [r for r in rows if _day(r.get("started_at") or r["at"]) == _day(now)]


# ================================================================== what the page shows

def _clock(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


def _in(seconds: float) -> str:
    m = max(1, round(seconds / 60))
    return f"{m} minute{'' if m == 1 else 's'}" if m < 90 else f"{round(m / 60)} hours"


def next_asset(markets: List[str], last: Optional[str]) -> str:
    """The market after the last one, in the fixed order."""
    i = MARKETS.index(last) if last in MARKETS else -1
    return next(m for m in [*MARKETS[i + 1:], *MARKETS] if m in markets)


def _running(st: Dict) -> Optional[Dict]:
    r = st.get("run")
    return r if r and state._pid_alive(r.get("pid")) else None


def _eta(run: Dict, rows: List[Dict], now: float) -> Optional[int]:
    """Seconds left, from how long the steps of the last runs took."""
    usual = dict(ETA)
    for k in usual:
        took = sorted(r["took"][k] for r in rows[-7:] if isinstance(r.get("took"), dict) and _num(r["took"].get(k)))
        if took:
            usual[k] = took[len(took) // 2]
    steps = list(ETA)
    step = run.get("step") if run.get("step") in steps else "idea"
    left = usual[step] - (now - (run.get("step_at") or now)) + sum(usual[s] for s in steps[steps.index(step) + 1:])
    return int(left) if left > 0 else None


def status(now: Optional[float] = None) -> Dict:
    """The whole body the page reads. Local files only."""
    now = time.time() if now is None else now
    d = _read()
    s, st, rows = d["settings"], d["state"], ideas()
    program, run, today = agent_program.find(), _running(st), _today(rows, now)
    left = max(0, s["max_per_day"] - len(today) - (1 if run else 0))
    block, note, stopped = st.get("block"), st.get("note"), st.get("stopped")
    word = ("off" if not s["on"] else "running" if run else "failed" if s["paused"] and stopped else
            "paused" if s["paused"] else "cap" if not left else "no_agent" if not program else
            "signed_out" if block else "waiting")
    problem = ({"says": d["problem"], "at": int(now)} if d["problem"] else stopped if word == "failed" else
               {"says": agent_program.NOT_FOUND, "at": int(now)} if s["on"] and not program else
               block if s["on"] and block else note if s["on"] else None)
    next_at = st.get("next_at") if s["on"] and not s["paused"] else None
    if next_at and word == "cap":
        next_at = max(next_at, _tomorrow(now))
    if next_at:
        next_at = max(next_at, now)
        next_at = quiet_until(next_at) or next_at
    says = {"off": "Off. Your agent writes nothing until you turn it on.",
            "running": {"idea": "Your agent is writing one idea.", "plan": "The test plan is being locked.",
                        "testing": "The app is testing the idea.", "result": "The result is being saved."}.get(
                            (run or {}).get("step"), "One idea is being tested."),
            "paused": "Paused. Nothing runs until you resume it.",
            "cap": f"Today's limit of {s['max_per_day']} ideas is reached. The next one is tomorrow.",
            "waiting": f"The next idea is in {_in((next_at or now) - now)}."}.get(word, (problem or {}).get("says"))
    b = d["before"] or {"tried": 0, "passed": 0}
    asset = next_asset(s["markets"], st.get("last_asset"))
    return {
        "settings": {**{k: s[k] for k in DEFAULTS if k != "bar"}, "bar": bar_of(s["bar"], _rules())},
        "state": word, "agent": {"name": program["label"] if program else None, "found": bool(program)},
        "now": {**{k: run.get(k) for k in ("id", "number", "step", "asset", "name", "market", "text", "started_at")},
                "eta_s": _eta(run, rows, now)} if run else None,
        "next_at": int(next_at) if next_at else None, "next_asset": asset if s["on"] else None,
        "tally": {"tried": b["tried"] + sum(r["result"] != "unfinished" for r in rows),
                  "passed": b["passed"] + sum(r["result"] == "pass" for r in rows),
                  "listed": len(rows), "before": d["before"]},
        "today": [{"id": r["id"], "result": r["result"]} for r in today], "today_left": left,
        "recent": _shown(rows[-5:][::-1]), "last": (_shown(rows[-1:]) or [None])[0],
        "problem": {"says": problem["says"], "at": int(problem.get("at") or now)} if problem else None, "says": says}


# ================================================================== when a run may start

def _live_timeframes() -> List[int]:
    """Milliseconds of each candle a live strategy decides on, an hour or longer. One that cannot be read
    counts as an hour, the strictest."""
    out = set()
    try:
        rows = [r for r in deployments.load() if r.get("mode") == "live"]
    except Exception:  # noqa: BLE001
        return [3_600_000]
    for name in {r.get("strategy") for r in rows}:
        try:
            out.add(data.timeframe_ms(spec.get(name).timeframe))
        except Exception:  # noqa: BLE001
            out.add(3_600_000)
    return sorted(t for t in out if t >= 3_600_000)


def quiet_until(now: float) -> Optional[float]:
    """When a run may start again, if now is just before (or just after) a live candle closes."""
    until = None
    for tf in _live_timeframes():
        size = tf / 1000
        for close in ((now // size) * size, (now // size + 1) * size):
            if close - QUIET_BEFORE <= now < close + QUIET_AFTER:
                until = max(until or 0, close + QUIET_AFTER)
    return until


def ask_now(source: str, now: Optional[float] = None) -> None:
    """Run one now: checked here, started by the dashboard's own loop. Raises :class:`Busy`."""
    now = time.time() if now is None else now

    def fn(d: Dict) -> None:
        s, st = d["settings"], d["state"]
        if not s["on"]:
            raise Busy("Auto ideas is off. Turn it on first.")
        if _running(st):
            raise Busy("One is already running. Wait for it.")
        if s["paused"]:
            raise Busy("Auto ideas is paused. Resume it first.")
        if len(_today(ideas(), now)) >= s["max_per_day"]:
            raise Busy(f"Today's limit of {s['max_per_day']} ideas is reached.")
        q = quiet_until(now)
        if q:
            raise Busy(f"A candle of a live strategy is about to close. Try again in {_in(q - now)}.")
        if not agent_program.find():
            raise Busy(agent_program.NOT_FOUND)
        st["asked"] = now
        state.journal("auto_ideas_set", source=source, changed={"run": "now"}, old={})
    _update(fn)


# ================================================================== the engine

class Unfinished(Exception):
    """A run that has no result, with the one plain reason."""


class Engine:
    """The part of a running dashboard that does the runs: ``loop`` on a thread of its own, one run at a
    time on another. Only one dashboard per home does them (``_lease``)."""

    def __init__(self, publish: Optional[Callable[[str, Any], None]] = None):
        self.publish = publish or (lambda event, body: None)
        self.stop = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self._held: Any = None
        self._seen: Any = None
        self._lock = threading.Lock()

    # ---- the loop
    def loop(self) -> None:
        while True:
            wait = 2
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - never ends, and never reaches another thread
                traceback.print_exc()
                wait = 60          # a full disk says it once a minute, not every two seconds
            time.sleep(wait)

    def tick(self, now: Optional[float] = None) -> None:
        """One look: tell the page of a change, end a run that was turned off, start one that is due."""
        with self._lock:
            now = time.time() if now is None else now
            if self._lease():
                if self.busy():
                    if not _read()["settings"]["on"]:
                        self.stop.set()
                else:
                    self._start_due(now)
            self._tell()

    def busy(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def _lease(self) -> bool:
        """This process does the runs for this home. The first time, what an ended one left is closed."""
        home = str(state.home())
        if self._held and self._held[0] == home:
            return True
        f = open(state.home() / LEASE, "a")
        if fcntl:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                f.close()
                return False
        self._held = (home, f)
        self._recover()
        return True

    def _tell(self) -> None:
        """A change from the command line, or of a run, reaches an open page."""
        sig = []
        for n in (FILE, LOG):
            try:
                st = (state.home() / n).stat()
                sig.append((st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append(None)
        if sig != self._seen:
            first, self._seen = self._seen is None, sig
            if not first:
                self.publish("auto_ideas", status())

    def _recover(self) -> None:
        run = _read()["state"].get("run")
        if not run:
            return
        if isinstance(run.get("idea"), dict):   # the result was known: it stands, and paper is never started again
            idea = run["idea"]
            if idea.get("result") == "pass" and not idea.get("paper_note"):
                idea["paper_note"] = "The dashboard was closed at that moment, so look on the Desk whether it is on paper."
            self._save(run, idea)
        else:
            self._undo(run)
            self._save(run, self._line(run, "unfinished", "The dashboard was closed while it ran."))

    def _start_due(self, now: float) -> None:
        if _read()["state"].get("run"):     # on record with nobody doing it: its end could not be written
            self._recover()
        d = _read()
        s, st = d["settings"], d["state"]
        asked = st.get("asked")
        if not s["on"] or s["paused"]:
            return
        if asked and now - asked > ASKED_FOR:
            asked = None
            _update(lambda x: x["state"].pop("asked", None))
        due = st.get("next_at")
        if due is None:
            _update(lambda x: x["state"].update(next_at=now))
            return
        if not asked and now < due:
            return
        step = s["every_hours"] * 3600
        if not asked and now - due > GRACE:
            nxt = due + math.ceil((now - due) / step) * step
            says = (f"The run at {_clock(due)} was missed: the computer was asleep or the dashboard was closed. "
                    f"Missed runs are not made up.")
            _update(lambda x: x["state"].update(next_at=nxt, note={"says": says, "at": int(now)}))
            return
        rows = ideas()
        if len(_today(rows, now)) >= s["max_per_day"]:
            _update(lambda x: (x["state"].pop("asked", None), x["state"].update(
                next_at=due + max(1, math.ceil((_tomorrow(now) - due) / step)) * step)))
            return
        quiet = quiet_until(now)
        if quiet:
            if not asked:     # waiting for a close is not a missed run
                _update(lambda x: x["state"].update(next_at=quiet))
            return
        program = agent_program.find()
        if not program:
            _update(lambda x: (x["state"].pop("asked", None), x["state"].update(next_at=now + step)))
            return
        run = self._begin(now, rows, program)
        if run:
            self.stop = threading.Event()
            self.thread = threading.Thread(target=self._work, args=(run, program, self.stop), daemon=True, name="auto-ideas")
            self.thread.start()

    def _begin(self, now: float, rows: List[Dict], program: Dict) -> Optional[Dict]:
        """Put the run on record, before anything of it happens."""
        def fn(d: Dict) -> Optional[Dict]:
            s, st = d["settings"], d["state"]
            if not s["on"] or s["paused"] or st.get("run"):
                return None
            asset = next_asset(s["markets"], st.get("last_asset"))
            number = max([(d["before"] or {}).get("tried", 0), *(r["number"] for r in rows)]) + 1
            run = {"id": os.urandom(5).hex(), "number": number, "asset": asset, "step": "idea", "started_at": int(now),
                   "step_at": now, "pid": os.getpid(), "agent": program["key"], "took": {}}
            st.update(run=run, last_asset=asset, last_start=now, next_at=now + s["every_hours"] * 3600)
            for k in ("asked", "note"):
                st.pop(k, None)
            return run
        return _update(fn)

    # ---- one run
    def _put(self, run: Dict, **fields: Any) -> None:
        """Keep where the run is, on disk first: what a restart finds is never ahead of the facts."""
        now = time.time()
        if "step" in fields and fields["step"] != run["step"]:
            run["took"][run["step"]] = round(now - run["step_at"], 1)
            run["step_at"] = now
        run.update(fields)

        def fn(d: Dict) -> None:
            if (d["state"].get("run") or {}).get("id") == run["id"]:
                d["state"]["run"] = run
        _update(fn)
        self._tell()

    def _line(self, run: Dict, result: str, reason: str, **more: Any) -> Dict:
        return {**{k: run.get(k) for k in ("id", "number", "asset", "name", "market", "text", "why", "started_at", "model", "used")},
                "at": int(time.time()), "result": result, "reason": auto_draft.plain(reason, 240),
                "plan_locked": bool(run.get("plan")), "measures": [], "agent": run.get("agent"), "took": run.get("took"), **more}

    def _save(self, run: Dict, idea: Dict, failed: bool = False) -> None:
        """Write the one line of this idea, then take the run off the record."""
        if run["id"] not in {r["id"] for r in ideas()}:
            kept.append(state.home() / LOG, idea)
            state.journal("auto_idea", **self._tags(run), id=run["id"], number=run["number"], strategy=idea.get("name"),
                          symbol=idea.get("market"), asset=run["asset"], result=idea["result"], says=idea["reason"])

        def fn(d: Dict) -> None:
            st = d["state"]
            st.pop("run", None)
            if idea["result"] != "unfinished":
                st.pop("fails", None)
                st.pop("block", None)
            elif failed:
                st["fails"] = int(st.get("fails") or 0) + 1
                if st["fails"] >= FAILS and d["settings"]["on"] and not d["settings"]["paused"]:
                    d["settings"]["paused"] = True
                    st.update(next_at=None, stopped={"at": int(time.time()), "says":
                                                     f"{FAILS} runs in a row did not finish, so Auto ideas paused itself. "
                                                     f"The last reason: {idea['reason']}"})
                    state.journal("auto_ideas_set", source="auto-ideas", changed={"paused": True}, old={"paused": False},
                                  says=st["stopped"]["says"])
        _update(fn)

    @staticmethod
    def _tags(run: Dict) -> Dict[str, str]:
        return {"source": run["agent"], **({"model": run["model"]} if run.get("model") else {})}

    def _undo(self, run: Dict) -> None:
        """A strategy with no result on record does not stay in the person's folder."""
        name = run.get("placed")
        try:
            if name and not state.read_runs(name):
                auto_draft.remove(name, run.get("files"))
        except Exception:  # noqa: BLE001 - a leftover is only untidy
            traceback.print_exc()

    def _work(self, run: Dict, program: Dict, stop: threading.Event) -> None:
        try:
            idea = self._one(run, program, stop)
        except agent_program.NoAnswer as e:
            if e.kind == "signed_out":      # nothing was asked and nothing was used: no idea to list
                self._undo(run)

                def fn(d: Dict) -> None:
                    d["state"].pop("run", None)
                    d["state"]["block"] = {"says": str(e), "at": int(time.time())}
                _update(fn)
                self._tell()
                return
            idea = self._none(run, stop, str(e))
        except (Unfinished, auto_draft.DraftError) as e:
            idea = self._none(run, stop, str(e))
        except Exception as e:  # noqa: BLE001 - a fault of ours ends this run, nothing else
            traceback.print_exc()
            idea = self._none(run, stop, f"Something went wrong in the app ({type(e).__name__}).")
        self._save(run, idea, failed=not stop.is_set())
        self._tell()

    def _none(self, run: Dict, stop: threading.Event, reason: str) -> Dict:
        self._undo(run)
        return self._line(run, "unfinished", "You turned Auto ideas off while it ran." if stop.is_set() else reason)

    def _one(self, run: Dict, program: Dict, stop: threading.Event) -> Dict:
        if not locked_code.can_lock():
            raise Unfinished("The system's sandbox did not work just now, and the code of an idea never runs without it.")
        asset = auto_draft.ASSETS[run["asset"]]
        s = _read()["settings"]
        bar = bar_of(s["bar"], _rules())
        draft, md = self._draft(run, program, stop, s, bar)
        name, markets = draft["name"], draft["markets"]
        why = {k: draft[k] for k in ("idea", "why", "wrong_if")}
        # on record first: a stop in the middle of writing it must know what to take away
        self._put(run, step="plan", name=name, market=markets[0], text=draft["idea"], why=draft["why"], placed=name,
                  files=auto_draft.digest(md.encode(), draft["signal_py"].encode()))
        auto_draft.place(name, md, draft["signal_py"])
        got = self._cli(run, stop, ["validate", name])
        row = next((r for r in got["json"] or [] if r.get("name") == name), {}) if isinstance(got["json"], list) else {}
        checks = row.get("checks") or {}
        if got["rc"] != 0 or checks.get("errors") != [] or str(checks.get("says", "not")).startswith("not"):
            raise Unfinished("The code did not pass the app's own check.")
        got = self._cli(run, stop, ["test-plan", "lock", name, *(x for m in markets for x in ("--symbol", m)),
                                    "--bars", str(asset["bars"]), "--data", asset["source"],
                                    *(f"--{k.replace('_', '-')}={v}" for k, v in why.items())])
        plan = (got["json"].get("plan") or {}).get("id") if isinstance(got["json"], dict) else None
        if "already locked" in got["error"]:
            raise Unfinished("It has the same code as an earlier strategy, so it was not tested again.")
        if got["rc"] != 0 or not plan:
            raise Unfinished(f"The test plan could not be locked: {got['error']}")
        self._put(run, step="testing", plan=plan)

        results, files = [], {}
        for m in markets:
            got = self._cli(run, stop, ["backtest", name, "--plan", "--symbol", m, "--write"], TEST_SECONDS)
            # the saved run is what counts, not what was printed: the strategy's code runs in that process too
            rows = [r for r in state.read_runs(name) if r.get("symbols") == [m]]
            if got["rc"] != 0 or not rows:
                if results:
                    break       # the first market has its result; the second stays planned and counted
                raise Unfinished(_no_result(got["error"], asset["source"]))
            results.append(judge(m, rows[-1], bar))
            try:
                files[m] = (spec.user_dir() / name / "backtest.json").read_bytes()
            except OSError:
                pass
        best = next((r for r in results if r["result"] == "pass"), results[0])
        if best is not results[-1] and best["market"] in files:   # the page reads the last one written
            (spec.user_dir() / name / "backtest.json").write_bytes(files[best["market"]])
        confirm = self._confirm(run, stop, name, best["market"], asset["source"])
        self._put(run, step="result", market=best["market"])
        idea = self._line(run, best["result"], best["reason"], measures=best["measures"], confirm=confirm,
                          markets=[{k: r[k] for k in ("market", "result", "reason")} for r in results],
                          plan_locked=best["planned"])
        self._put(run, idea=idea)          # the result is on disk before anything else happens with it
        if best["result"] == "pass":
            passed = [r["market"] for r in results if r["result"] == "pass"]
            idea["paper_note"] = self._paper(run, name, passed, stop)
        return idea

    def _draft(self, run: Dict, program: Dict, stop: threading.Event, s: Dict, bar: Dict):
        """One idea from the agent, checked, with one repair round."""
        rows = ideas()
        known = auto_draft.known()
        q = auto_draft.question(run["asset"], bar, known, rows, state.profile().get("goal") or "")
        model = s["model"] or (agent_models.load()["prefs"].get("build") or {}).get("model", "")
        model = model if agent_program.is_model_id(model) else ""     # a free label is no model id: the agent's own
        taken = {k["name"] for k in known} | {r.get("name") for r in rows} | {r.get("strategy") for r in deployments.load()}
        taken |= {r.get("strategy") for r in _plans()}
        prompt, problems = q, []
        for round_ in range(2):
            a = agent_program.ask(auto_draft.SYSTEM, prompt, model, stop, program)
            used = run.get("used") or {"tokens_in": 0, "tokens_out": 0, "seconds": 0, "answers": 0}
            self._put(run, model=a["model"], used={"answers": used["answers"] + 1, **{
                k: round(used[k] + a[k], 1) for k in ("tokens_in", "tokens_out", "seconds")}})
            try:
                draft = auto_draft.parse(a["text"], run["asset"])
                draft["name"] = auto_draft.free_name(draft["name"], taken)
                got = auto_draft.check(draft, self._source(draft, stop), stop)
                if not got.get("errors") and isinstance(got.get("strategy_md"), str):
                    return draft, got["strategy_md"]
                problems = got.get("errors") or ["The draft could not be checked."]
            except auto_draft.DraftError as e:
                problems = e.problems
            prompt = auto_draft.repair(q, a["text"], problems)
        raise Unfinished(f"The draft was not clean after one repair: {problems[0]}")

    def _source(self, draft: Dict, stop: threading.Event) -> str:
        """The price source paper will run on: the person's venue when its prices are open to all and it has
        the market, else the usual one for this asset, else the tested one."""
        a = auto_draft.ASSETS[draft["asset"]]
        if not a["watch"]:
            return a["source"]
        try:
            venue = costs.pick_venue(state.load_config())[0]
        except Exception:  # noqa: BLE001
            venue = None
        for src in dict.fromkeys([venue, *a["watch"]]):
            if src in auto_draft.OPEN_SOURCES and src != a["source"] and \
                    all(auto_draft.bars_of(src, m, a["timeframe"], CONFIRM_BARS, stop) >= data.MIN_BARS for m in draft["markets"]):
                return src
        return a["source"]

    def _cli(self, run: Dict, stop: threading.Event, args: List[str], seconds: float = CLI_SECONDS) -> Dict:
        """One of the app's own commands in a process of its own: low priority, a time limit, no lock held
        here. ``{"rc", "json", "error"}``."""
        env = {"OPENTRADINGAGENTS_HOME": str(state.home()), "OPENTRADINGAGENTS_AGENT": run["agent"]}
        if run.get("model"):
            env["OPENTRADINGAGENTS_MODEL"] = run["model"]
        code = f"import sys; sys.path[0:1] = [{auto_draft.ROOT!r}]\nfrom dashboard import cli\ncli.main(sys.argv[1:])\n"
        with tempfile.TemporaryDirectory(prefix="opentradingagents-test-") as cwd:
            got = agent_program.run([sys.executable, "-c", code, *args], env=agent_program.clean_env(None, env), cwd=cwd,
                                    seconds=seconds, stop=stop, max_output=16 * 1024 * 1024)
        if got["ended"] == "stopped":
            raise agent_program.NoAnswer("stopped", "It was stopped.")
        try:
            out = json.loads(got["out"])
        except (ValueError, RecursionError):
            out = None
        error = {"timeout": f"it took longer than {seconds / 60:.0f} minutes", "too_big": "it printed too much"}.get(got["ended"] or "")
        if not error and isinstance(out, dict) and out.get("error"):
            error = str(out["error"])
        return {"rc": 1 if got["ended"] else got["rc"], "json": out,
                "error": auto_draft.plain(error or (got["err"].strip().splitlines() or ["no reason given"])[-1], 200)}

    def _confirm(self, run: Dict, stop: threading.Event, name: str, market: str, tested: str) -> Optional[Dict]:
        """The same rules on the prices paper will use: shown, never deciding, and no new try."""
        src = spec.get(name).data
        if not src or src == tested:
            return None
        got = self._cli(run, stop, ["backtest", name, "--symbol", market, "--data", src, "--bars", str(CONFIRM_BARS), "--no-record"],
                        TEST_SECONDS)
        m = (got["json"] or {}).get("all") if isinstance(got["json"], dict) else None
        if got["rc"] != 0 or not isinstance(m, dict) or not _num(m.get("return_pct")):
            return {"source": src, "return_pct": None, "trades": None, "says": f"It could not be tried on {src} prices this time."}
        n = m.get("trades") if isinstance(m.get("trades"), int) else 0
        on = f"the last {got['json'].get('bars') or CONFIRM_BARS} candles of {src}"
        return {"source": src, "return_pct": m["return_pct"], "trades": n,
                "says": (f"On {on}: {m['return_pct']:+g}% in {n} trade{'' if n == 1 else 's'}." if n else
                         f"No trade on {on}, too few to tell.") + " This does not decide."}

    def _paper(self, run: Dict, name: str, markets: List[str], stop: threading.Event) -> Optional[str]:
        """Start the markets that passed on paper, by the function of "Try it on paper". Returns why not, if not."""
        s = _read()["settings"]        # as it is now, not as it was when the run began
        if not s["to_paper"]:
            return "It passed. Start it on paper yourself, or switch that on in the settings of Auto ideas."
        if not s["on"] or stop.is_set():
            return "It passed. Auto ideas was turned off meanwhile, so it was not started on paper."
        if auto_draft.digest_of(name) != run.get("files"):
            return "It passed. Its files were changed since the test, so it was not started on paper."
        said = None
        for m in markets:
            try:
                deployments.send_to_paper(name, m, tags=self._tags(run))
            except newsgate.Hold as e:
                said = f"It passed and waits before paper: {auto_draft.plain(e, 200)}"
            except Exception as e:  # noqa: BLE001 - the pass stands, paper can be started by hand
                said = f"It passed, but paper did not start: {auto_draft.plain(e, 160)}"
        return said


def _plans() -> List[Dict]:
    from . import testplan
    return testplan.read()


def _no_result(error: str, source: str) -> str:
    """Why there is no result, in plain words."""
    e = error.lower()
    if re.search(r"rate.?limit|\b429\b|too many requests", e):
        return f"The price source ({source}) is busy and asked to wait. The next run writes a new idea."
    if re.search(r"candle|urlopen|http error|timed out|no data|connection|not known|symbol", e):
        return f"No usable prices from {source}: {error}"
    return f"The test did not finish: {error}"


# ================================================================== the verdict

#: What is shown and judged, in this order: the reason of a fail is the first one missed.
_MEASURES = (("trades", "Trades", "trades_min"), ("return_pct", "Return", None), ("profit_factor", "Profit factor", "profit_factor_min"),
             ("sharpe", "Sharpe", "sharpe_min"), ("max_drawdown_pct", "Worst drop", "max_drawdown_pct"),
             ("oos_return_pct", "Newest part of the test", "oos_min"))
_ORDER = ("return_pct", "max_drawdown_pct", "sharpe", "profit_factor", "trades", "oos_return_pct")


def judge(market: str, run: Dict, bar: Dict) -> Dict:
    """One saved run against the app's own verdict and the bar. Both must pass, and the run must be the
    planned one."""
    m = {**(run.get("metrics") or {}), "oos_return_pct": (run.get("out_of_sample") or {}).get("return_pct")}
    out, reason = {}, None
    for key, label, rule in _MEASURES:
        got, want = m.get(key) if _num(m.get(key)) else None, bar[rule] if rule else 0
        pct = "%" if key.endswith("_pct") else ""
        if key in ("return_pct", "oos_return_pct"):
            ok, needed = got is not None and got > want, f"above {want:g}%"
        elif key == "max_drawdown_pct":
            ok, needed = got is not None and got <= want, f"{want:g}% or less"
        elif key == "profit_factor" and got is None:      # not one losing trade: nothing to divide by
            ok, needed = bool(m.get("trades")), f"{want:g} or more"
        else:
            ok, needed = got is not None and got >= want, f"{want:g} or more"
        out[key] = {"key": key, "label": label, "got": got, "needed": needed, "ok": ok}
        if not ok and reason is None:
            shown = "nothing to measure" if got is None else f"{got:g}{pct}"
            reason = {"trades": f"Only {got or 0:g} trades, {want:g} needed",
                      "return_pct": f"It lost money after costs: {shown}" if (got or 0) < 0 else "It made nothing after costs",
                      "oos_return_pct": f"The newest part of the test made {shown}, it must be above {want:g}%",
                      "max_drawdown_pct": f"Worst drop {shown}, the most allowed is {want:g}%"}.get(
                          key, f"{label} {shown}, {want:g} needed")
    planned = (run.get("test_plan") or {}).get("state") == "planned"
    if reason is None and run.get("verdict") != "pass":
        reason = "It missed another of your own pass rules: " + (next(iter(run.get("says") or []), "") or "see the backtest")
    if reason is None and not planned:
        reason = "The test did not match its locked plan, so it does not count as a pass"
    return {"market": market, "result": "fail" if reason else "pass", "reason": auto_draft.plain(reason or "Met every rule", 240),
            "measures": [out[k] for k in _ORDER], "planned": planned}
