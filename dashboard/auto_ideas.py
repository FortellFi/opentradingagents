"""Auto ideas: while the dashboard runs, the person's own agent writes one new idea on a schedule, and
this app tests it. Off until the person turns it on.

One run, always the same steps, one at a time (``PARTS``):

1. **brief**: the goal and loss limit of the whole account, the venue's costs and markets, the data that is on (``idea_brief``).
2. **direction**: which kind of idea, why and how it was picked (``idea_pick``): by the agent's odds, at random
   among what fits, or within what the person chose. Nothing fits: nothing is asked, and it says what would help.
3. **cards**: about a dozen building blocks, and the lessons that apply (``idea_memory``).
4. **idea**: the agent program is asked for one idea (``agent_program.ask``). It only writes text: it has
   no tools, no files, no network and no key. The answer is checked by the app (``auto_draft``), with one
   repair round. A draft that is not clean is thrown away.
5. **checks**: enough prices, and not a bet that is there already: the daily results are compared, how good they
   are is not told. One more idea is asked for when it is the same bet, then it is dropped.
6. **plan**: the app writes the two files and locks the test plan before any result (``testplan.lock``).
7. **test**: the app tests the planned markets together with the person's costs, in a process of its own at
   low priority with a time limit, on prices that stop before the newest six months. Nothing is tuned and
   nothing is tried again. Two things must both say yes: the app's own pass rules with the bar in the settings,
   which can only be stricter, on the pooled result, and the judge (``idea_judge``), who asks whether it brings the goal closer.
8. **sealed**: only what passed opens the newest six months, once, on record.
9. **result**: a pass starts on paper when the person switched that on, by the same function as "Try it on
   paper", and on a trial whose rule is fixed at that moment (``idea_trial``). One that is good but does not
   fit the account is parked with what would change it (``idea_park``).
10. **learn**: how it ended goes to the memory (``idea_memory``), whatever the result.

What the sealed months or a trial show never reaches a later question, but as a lesson of the memory with its proof.

**The parts** are other modules, loaded when a step needs them (``_part``). One that is missing or broken ends
its step with a plain sentence. Without the judge nothing can pass, so then nothing is asked at all. None of their work is
done in the process of the dashboard: ``prepare``, the tests, ``after_run``, ``house_work`` and ``make_view`` run in a child
(``auto_draft.part``).

**A page never makes it work.** Every GET answers from what is stored: the settings, the list of ideas (kept in memory,
only new lines are read) and one view file (``VIEW``) with the goals, the counts, the trials, the lessons and the building blocks,
which a child writes after each run, once an hour, after a change, and when a page asks and it is old. A page that asks first is told
that it is being worked out. No request takes a lock that trading uses.

**The code nobody has read** never runs in this process, nor in any that can reach a file, a key or the
network: ``locked_code``. Without a sandbox that works on this system Auto ideas cannot be turned on.

**What it can never do.** It places no order and knows no way to one: this module imports no adapter and
no trader, and it goes no further than paper. It changes no limit, no connection and no trade setting.
A news check and every other hold before paper hold here too.

**What it never slows.** The waiting is done on a thread of its own, the work in other processes, and it
holds no lock of the app while it waits. No run starts in the ten minutes before a candle of a live strategy closes. Once
there are ideas, the housekeeping (trials, parked ideas, memory) runs once an hour the same way.

**What it never does to the computer.** Every test, replay and reading runs last in line (the lowest priority) and
one after another: a run and the housekeeping never overlap, and ``idea-test`` waits its turn too (``_turn``). While the
computer is overloaded (``crowded``) nothing starts, and it says so.

**Stored** in the app home: ``auto_ideas.json`` (settings and state, one writer at a time) and
``auto_ideas.jsonl`` (one line per idea, written once). A run is on record before it starts and its result
before paper starts, so one that is cut off ends as unfinished, never runs twice and never starts paper
twice. A settings file that cannot be read means off, and says so. ``before`` adds an earlier count to
the tally, for somebody who tried ideas another way first. ``auto_ideas_prompts`` keeps the last questions word for word.

**The second build** (``second_build.py``): a pass is built once more from its words only, when nothing else runs, and the two are compared.
It informs and decides nothing.

**The first run** (``first_run.py``): after one yes, 5 ideas one after the other by the same steps, lock and bar. The schedule waits
for its end.

A run the computer slept through is not made up. After ``FAILS`` runs in a row that did not finish it
pauses itself and says why.
"""
import inspect
import json
import math
import os
import random
import re
import sys
import tempfile
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import (agent_models, agent_program, auto_draft, costs, data, deployments, example, first_run, kept, locked_code, newsgate, second_build,
               spec, state, versions)

try:
    import fcntl
except ImportError:  # Windows: nothing stops a second dashboard on the same home there
    fcntl = None  # type: ignore

FILE, LOG, LEASE, PROMPTS = "auto_ideas.json", "auto_ideas.jsonl", "auto_ideas.running", "auto_ideas_prompts"
VIEW, BLOCKS = "auto_ideas_view.json", "auto_ideas_blocks.json"
VIEW_OLD, VIEW_FIRST, VIEW_EVERY, VIEW_SECONDS = 900, 20, 60, 120    # seconds: when a view is old, and how often one is made
HOURS, PER_DAY = (2, 4, 8, 24), (4, 8, 12)
MARKETS = tuple(auto_draft.ASSETS)
FAILS = 3
GRACE = 900                     # a run this late was slept through, not delayed
QUIET_BEFORE, QUIET_AFTER = 600, 60   # around a candle close of a live strategy
ASKED_FOR = 900                 # how long "run one now" from the command line waits for its moment
TEST_SECONDS = 1200             # one backtest
CLI_SECONDS = 180               # every other command of ours
CONFIRM_BARS = 400
PART_SECONDS = 1200             # the judge's test of one idea
CHECK_SECONDS = 300             # comparing it with what is there
HOUSE_SECONDS, HOUSE_EVERY, HOUSE_FIRST = 900, 3600, 300
KEEP_PROMPTS = 50
#: Ideas on a paper trial at once. Each is replayed on every market it was tested on, for months; the others wait in line.
TRIALS_AT_ONCE = 3
CROWDED, WAIT_CROWDED = 1.25, 300   # more work waiting than this many times the processors: look again in so many seconds
ETA = {"idea": 150, "plan": 15, "testing": 150, "result": 5}

#: The steps of a run in fine: its key, the step of the page it belongs to, and what is said while it lasts.
PARTS = (("brief", "idea", "Reading your goal, your limits and what fits."),
         ("direction", "idea", "Picking the kind of idea."),
         ("cards", "idea", "Laying out the building blocks and the lessons that apply."),
         ("idea", "idea", "Your agent is writing one idea."),
         ("checks", "idea", "Checking it against what is there already."),
         ("plan", "plan", "The test plan is being locked."),
         ("test", "testing", "The app is testing the idea."),
         ("sealed", "testing", "It passed. The newest six months are being opened, once."),
         ("result", "result", "The result is being saved."),
         ("learn", "result", "What it taught is being kept."))
STATES = ("dropped", "candidate", "trial", "proven", "retired", "parked", "unfinished")

#: What an idea may learn from, in the order it is shown: key, group, title and what it teaches.
SOURCES = (("goal", "Your goal", "Goal and limits", "What to aim for, and how much can be lost."),
           ("library", "Knowledge", "Library and Data", "Which tools and information fit."),
           ("strategies", "Knowledge", "Open strategies", "What already runs, so a new idea adds something."),
           ("screener", "Knowledge", "Screener", "Which markets are worth testing."),
           ("events", "Knowledge", "Events", "When a kind of idea tends to fail."),
           ("backtests", "Tests", "Backtests and sceptic check", "Why ideas fail: costs, luck, one lucky stretch."),
           ("paper", "Real results", "Paper, 7 and 30 day", "What works now."),
           ("live", "Real results", "Live trades", "Real costs, and where live differs from the test."),
           ("whatif", "Real results", "What if", "Whether limits block good trades, and how parked ideas would do."),
           ("lessons", "Lessons", "Lessons", "All of this becomes a short lesson with its proof. Your next idea reads the ones "
                                            "that apply."))

WHO, MIX, TEST_MARKETS = ("agent", "random", "mine"), ("new", "mix", "improve"), (4, 6, 8)
HOLDS = ("hours", "days", "weeks")
FAMILIES = ("trend", "momentum", "breakout", "pullback", "mean_reversion", "volume", "volatility", "seasonality",
            "funding_positioning", "other")      # ideas.FAMILIES, which a test holds this to
MINE: Dict[str, Any] = {"families": [], "reasons": [], "tools": [], "data": [], "markets": [], "hold": None, "text": ""}
MAX_WORDS = 600
IMPROVE_SHARE = 1 / 3           # of the runs of "a mix" make something better that is there

#: The bar: its key here, and the app's pass rule it may only tighten. The newest part has no such rule: it
#: must be above ``OOS_MIN`` unless the person asks for more.
BAR = {"trades_min": "trades_min", "sharpe_min": "sharpe_min", "profit_factor_min": "profit_factor_min",
       "max_drawdown_pct": "max_drawdown_pct", "oos_min": None}
OOS_MIN = 0.0
_RANGE = {"trades_min": (1, 10_000), "sharpe_min": (0, 20), "profit_factor_min": (0, 50), "max_drawdown_pct": (0.1, 100),
          "oos_min": (0, 1000)}
DEFAULTS: Dict[str, Any] = {"on": False, "paused": False, "every_hours": 4, "markets": ["crypto", "stocks"],
                            "max_per_day": 8, "model": "", "to_paper": False, "bar": {},
                            "who": "agent", "mine": MINE, "account": None, "mix": "new", "blocks_max": 3, "side": "both",
                            "test_markets": 6, "learn_from": {k: True for k, *_ in SOURCES}, "second_build": True}
PAGE_ONLY = "that is your own choice: make it on the dashboard page"

WORKING = "It is being worked out. Look again in a minute."

HOW = {
    "steps": [
        {"title": "You turn it on", "says": "Pick who chooses, how often and a daily limit. It is off until you do."},
        {"title": "Your agent picks and writes", "says": "It is sent your goal and your room as a number of trades, a kind of idea "
                                                        "with building blocks from the library, the lessons that apply, and the name "
                                                        "and first line of your strategies. No keys, no balances, no trades. It has "
                                                        "no tools and sees no files."},
        {"title": "The plan is locked", "says": "The markets, the history, the costs and the pass bar are fixed before any result."},
        {"title": "The app tests it", "says": "Years of prices on several markets, with the fees, slippage and funding you would pay. "
                                              "The newest six months stay sealed. Only an idea that passes opens them, once."},
        {"title": "One honest result", "says": "Passed, parked, or dropped with one clear cause. A pass can start on paper, for a "
                                               "trial with a fixed end, and is built again from its words to check the code."},
        {"title": "Never live without you", "says": "Real money is always your step. Auto ideas cannot trade or change a limit."}],
    "parts": [{"key": k, "group": g, "title": t, "says": w} for k, g, t, w in SOURCES],
    "notes": ["It uses your own AI plan.", "It runs only while the dashboard is open.", "It stops at your daily limit.",
              "Most ideas fail. The more you try, the more can pass by luck."]}


class PageOnly(ValueError):
    """A change only the person makes, on the dashboard page."""


class Busy(ValueError):
    """Not now: one runs, the daily limit is reached, or it is off."""


def crowded() -> bool:
    """This computer has more to do than it can: no moment to start a test. Unknown (Windows) is no."""
    try:
        return os.getloadavg()[0] > CROWDED * (os.cpu_count() or 1)
    except (AttributeError, OSError):
        return False


TURN = "auto_ideas.work"


def _turn(wait: bool = True):
    """Only one of a run, the housekeeping and a test from the command line works at a time, over all processes of this
    home. A lock of its own that nothing else in the app takes, so nobody but these waits for it."""
    return state.exclusive(TURN, wait=wait)


class NoPart(Exception):
    """Another part of the app that is not there or does not work, with one plain sentence."""


#: What a part does, for the sentence when it does not work.
_DOES = {"goals": "reads your goal", "idea_brief": "checks what fits your account", "idea_pick": "picks the kind of idea",
         "idea_memory": "keeps the lessons", "idea_park": "keeps parked ideas", "idea_trial": "follows paper trials",
         "idea_judge": "judges an idea", "blocks": "holds the building blocks"}


def _part(name: str) -> Any:
    """One of the other modules of Auto ideas, loaded when it is needed. Raises :class:`NoPart`."""
    try:                    # each by its own name: nothing else can ever be loaded this way
        if name == "goals":
            from . import goals as m
        elif name == "idea_brief":
            from . import idea_brief as m
        elif name == "idea_pick":
            from . import idea_pick as m
        elif name == "blocks":
            from . import blocks as m
        elif name == "idea_memory":
            from . import idea_memory as m
        elif name == "idea_park":
            from . import idea_park as m
        elif name == "idea_trial":
            from . import idea_trial as m
        else:
            from . import idea_judge as m
        return m
    except Exception as e:  # noqa: BLE001 - whatever is wrong with it stays in that part
        raise NoPart(f"The part that {_DOES.get(name, name)} could not be loaded ({type(e).__name__}).") from None


def _try(name: str, call: Callable[[Any], Any], default: Any = None, notes: Optional[List[str]] = None) -> Any:
    """``call(module)``, or ``default`` with a sentence in ``notes`` when the part is missing or fails."""
    try:
        return call(_part(name))
    except NoPart as e:
        said = str(e)
    except Exception as e:  # noqa: BLE001 - a fault of one part ends its step, nothing else
        said = f"The part that {_DOES.get(name, name)} did not work: {auto_draft.plain(e, 120) or type(e).__name__}"
    if notes is not None and said not in notes:
        notes.append(said)
    return default


def _call(fn: Callable, *args: Any, **more: Any) -> Any:
    """``fn(*args)`` with those of ``more`` that it takes."""
    takes = inspect.signature(fn).parameters
    return fn(*args, **{k: v for k, v in more.items() if k in takes})


# ================================================================== the settings

def _names(key: str, v: Any, allowed: Optional[tuple] = None) -> List[str]:
    if not isinstance(v, list) or len(v) > 40 or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._:/-]{0,79}", x) for x in v):
        raise ValueError(f"{key} must be a list of at most 40 names")
    if allowed and set(v) - set(allowed):
        raise ValueError(f"{key} may hold {', '.join(allowed)}")
    return list(dict.fromkeys(v))


def _clean_mine(v: Any) -> Dict:
    """What the person chose for "I choose": any part may stay empty."""
    if not isinstance(v, dict) or set(v) - set(MINE):
        raise ValueError(f"mine holds {', '.join(MINE)}")
    out = dict(MINE)
    for k, x in v.items():
        if k == "hold":
            if x not in (None, "", *HOLDS):
                raise ValueError(f"the holding time must be one of {', '.join(HOLDS)}, or empty")
            out[k] = x or None
        elif k == "text":
            if not isinstance(x, str) or len(x) > MAX_WORDS:
                raise ValueError(f"your own words must be text of at most {MAX_WORDS} characters")
            if x.strip():
                from . import lessons
                lessons._check_secret(x)      # it goes to the agent: never a key
            out[k] = auto_draft.plain(x, MAX_WORDS)
        else:
            out[k] = _names(k, x, FAMILIES if k == "families" else None)
            if k == "markets" and any(m not in MARKETS and not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,19}", m) for m in out[k]):
                raise ValueError(f"markets may hold {', '.join(MARKETS)}, or the names of markets such as BTCUSDT")
    return out


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _clean(key: str, v: Any) -> Any:
    """One setting, checked, or ValueError in plain words."""
    if key in ("on", "paused", "to_paper", "second_build"):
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
    for k, allowed in (("who", WHO), ("mix", MIX), ("side", auto_draft.SIDES), ("blocks_max", (1, 2, 3)), ("test_markets", TEST_MARKETS)):
        if key == k:
            if isinstance(v, bool) or v not in allowed:
                raise ValueError(f"{key} must be one of {', '.join(map(str, allowed))}")
            return int(v) if isinstance(v, float) else v
    if key == "mine":
        return _clean_mine(v)
    if key == "account":
        if v is not None and (not isinstance(v, str) or not 1 <= len(v.strip()) <= 80 or not v.isprintable()):
            raise ValueError("the account must be the name of one of your connections, or empty for the one that trades")
        return v.strip() if v else None
    if key == "learn_from":
        known = DEFAULTS["learn_from"]
        if not isinstance(v, dict) or set(v) - set(known) or any(not isinstance(x, bool) for x in v.values()):
            raise ValueError(f"learn_from holds {', '.join(known)}, each true or false")
        if v.get("goal") is False:
            raise ValueError("an idea always reads your goal and your limits")
        return {k: v[k] for k in known if k in v}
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
        got = {k: _clean(k, v) for k, v in raw["settings"].items()}
        out["settings"].update({**got, "learn_from": {**DEFAULTS["learn_from"], **got.get("learn_from", {})}})
        out["before"] = _before(raw["before"]) if raw.get("before") is not None else None
        st = raw["state"]
        if any(st.get(k) is not None and not _num(st[k]) for k in ("next_at", "last_start", "asked", "fails", "seed")) or \
                any(st.get(k) is not None and not isinstance(st[k], dict) for k in ("run", "note", "block", "stopped", "nothing_fits", "example")):
            raise ValueError("its state is not readable")
        if not isinstance(st.get("line") or [], list) or not isinstance(st.get("started") or {}, dict) or \
                any(not isinstance(x, dict) or not all(isinstance(x.get(k), str) for k in ("id", "name")) or not isinstance(x.get("markets"), list)
                    for x in st.get("line") or []):
            raise ValueError("its line of waiting ideas is not readable")
        first_run.check(st)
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
        if new.get("test_markets", 99) < old["test_markets"] and not page:
            raise PageOnly(f"testing each idea on fewer markets makes a lucky pass easier: {PAGE_ONLY}")
        if "learn_from" in new:
            new["learn_from"] = {**old["learn_from"], **new["learn_from"]}
        if "mine" in new:       # only what was named changes
            new["mine"] = {**old["mine"], **{k: v for k, v in new["mine"].items() if k in changes["mine"]}}
        if new.get("account") and new["account"] != old["account"]:
            _known_account(new["account"])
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


def _known_account(name: str) -> None:
    try:
        there = state.read_json("connections.json", {})
    except (OSError, ValueError):
        there = {}
    if name not in there:
        raise ValueError(f"there is no connection called {auto_draft.plain(name, 60)!r}")


def _switched(d: Dict, now: float) -> None:
    """Turned on, off, paused or resumed: when the next run is, and a clean slate for the counts."""
    st = d["state"]
    for k in ("fails", "stopped", "note", "asked", "block"):
        st.pop(k, None)
    st["next_at"] = max(now, (st.get("last_start") or 0) + d["settings"]["every_hours"] * 3600) \
        if d["settings"]["on"] and not d["settings"]["paused"] else None
    first_run.switched(d, now)
    if st["next_at"] is None:
        second_build.halt("paused" if d["settings"]["on"] else "off")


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

_list: Dict[str, Any] = {"key": None}
_list_lock = threading.Lock()


def ideas() -> List[Dict]:
    """Every idea, oldest first. A line that cannot be read is skipped. Kept in memory: the file only grows, so only its
    new lines are read."""
    p = state.home() / LOG
    with _list_lock:
        try:
            st = p.stat()
        except OSError:
            _list["key"] = None
            return []
        key = (str(p), st.st_ino)
        same = _list["key"] == key and (st.st_size, st.st_mtime_ns) == _list["mark"]
        if not same:
            if _list["key"] != key or st.st_size <= _list["mark"][0]:       # another file, or written anew: from the start
                _list.update(key=key, rows=[], seen=set(), end=0)
            with open(p, "rb") as f:
                f.seek(_list["end"])
                new = f.read()
            whole = new.rfind(b"\n") + 1          # a line without its end may still be being written: read again next time
            _list["rows"] = _list["rows"] + _lines_of(new[:whole], _list["seen"])
            _list["end"] += whole
            _list["mark"] = (st.st_size, st.st_mtime_ns)
            _list["tail"] = _lines_of(new[whole:], set(_list["seen"]))
        return [*_list["rows"], *_list["tail"]]


def _lines_of(text: bytes, seen: set) -> List[Dict]:
    rows = []
    for line in text.decode("utf-8", "replace").splitlines():
        try:
            r = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r["id"] not in seen and \
                r.get("result") in ("pass", "fail", "unfinished") and isinstance(r.get("number"), int) and _num(r.get("at")):
            seen.add(r["id"])
            rows.append(r)
    return rows


def _state_of(row: Dict) -> str:
    """How an idea ended. One from before there were states has its result only."""
    st = row.get("state")
    return st if st in STATES else {"pass": "candidate", "fail": "dropped"}.get(row["result"], "unfinished")


_kept: Dict[str, Any] = {}


def _stored(name: str) -> Dict:
    """One of the files a child wrote for the pages, read again only when it changed."""
    p = state.home() / name
    try:
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
        if (_kept.get(name) or (None,))[0] != key:
            got = json.loads(p.read_text(encoding="utf-8"))
            _kept[name] = (key, got if isinstance(got, dict) else {})
        return _kept[name][1]
    except (OSError, ValueError, RecursionError):
        return {}


#: Set when a page asked and what is stored is old or missing: the engine then has a child make a new view.
_asked_for_view = threading.Event()


def view() -> Dict:
    """What the parts said last, for the pages: ``{"at", "goal", "accounts", "parts", "trials", "learned", "picks"}``. Only reads.
    Old or missing, it is asked for and arrives a little later."""
    got = _stored(VIEW)
    if not got or time.time() - (got.get("at") or 0) > VIEW_OLD:
        _asked_for_view.set()
    return got


def ask_view() -> None:
    """What the pages show of the goal changed: the engine has a new view made at its next look."""
    _asked_for_view.set()


def make_view() -> Dict:
    """Ask every part and store what the pages show. For a child or the command line, never for a request."""
    account = _read()["settings"]["account"]
    trials = {}
    for r in ideas():
        name = r.get("name")
        if name and _state_of(r) in ("candidate", "trial"):
            got = _try("idea_trial", lambda m: m.status(name))
            if isinstance(got, dict) and got.get("state"):
                trials[name] = got
    out = auto_draft.finite({"at": int(time.time()), "goal": _goal(account), "accounts": accounts_goals(), "parts": count_parts(), "trials": trials,
                             "learned": what_is_known(), "picks": _try("idea_pick", lambda m: True, False)})
    state.write_json(VIEW, out)
    rows = _try("blocks", lambda m: m.load())
    if rows is not None:
        keep = ("id", "kind", "name", "line", "detail", "families", "kinds", "hold", "needs", "proof_for", "proof_against", "stops_when", "links",
                "helpers", "strength")
        blocks = auto_draft.finite({"blocks": [{k: b[k] for k in keep if k in b} for b in rows if b.get("buildable", True)]})
        if blocks != _stored(BLOCKS):
            state.write_json(BLOCKS, blocks)
    return out


def _trial_of(row: Dict) -> Optional[Dict]:
    """The paper trial of an idea that passed, as the last view has it, or None."""
    if not row.get("name") or _state_of(row) not in ("candidate", "trial"):
        return None
    return (_stored(VIEW).get("trials") or {}).get(row["name"])


def on_trial(rows: List[Dict]) -> List[str]:
    """The ideas on paper whose trial has not ended, by name."""
    try:
        paper = {d.get("strategy") for d in deployments.load() if d.get("mode") == "paper"}
    except Exception:  # noqa: BLE001 - an unreadable file: nobody is let in on a guess
        return ["?"] * TRIALS_AT_ONCE
    ended = {n for n, t in (_stored(VIEW).get("trials") or {}).items() if t.get("state") != "trial"}
    return sorted({r["name"] for r in rows if r["result"] == "pass" and r.get("name") in paper} - ended)


def in_line(st: Dict) -> List[Dict]:
    """Those that passed and wait for a paper trial, the one that adds most to the goal first."""
    return sorted(st.get("line") or [], key=lambda x: (-(x.get("adds") or 0.0), x.get("at") or 0))


def adds_to_goal(judged: Optional[Dict]) -> float:
    """How much an idea adds to the chance of the goal, against what runs already or no edge."""
    g = (judged or {}).get("goal") or {}
    base = g.get("now") if _num(g.get("now")) else g.get("no_edge")
    return round(g["with_idea"] - base, 4) if _num(g.get("with_idea")) and _num(base) else 0.0


def _now_state(row: Dict) -> str:
    """The state of today: a trial goes on after the line of its idea was written. One that ended without an
    answer is a candidate again."""
    st, trial = _state_of(row), _trial_of(row)
    if trial:
        return trial["state"] if trial["state"] in ("trial", "proven", "retired") else "candidate"
    return st


#: What only a new idea has: one from before these existed shows them empty.
_NEW = ("direction", "why_direction", "from", "cards", "lessons_used", "checks", "judged", "sealed", "cause", "learned", "change", "seed", "notes")


def _shown(rows: List[Dict]) -> List[Dict]:
    """Rows for the page: whether each is on paper now, and a link while its strategy is there."""
    try:
        now = versions.in_play()
        paper = {(d.get("strategy"), d.get("symbol")) for d in now["items"] if d.get("mode") == "paper"}
    except Exception:  # noqa: BLE001 - an unreadable file says nothing about paper, nor about what runs
        now, paper = {"items": [], "cfg": {}, "held": None}, set()
    names, base = {p[0] for p in paper}, spec.user_dir()
    st, out = _read()["state"], []
    waits, later = {x["id"]: i for i, x in enumerate(in_line(st), 1)}, st.get("started") or {}
    for r in rows:
        if r["id"] in waits:
            r = {**r, "paper_note": f"It passed and waits for its paper trial, number {waits[r['id']]} in line. At most {TRIALS_AT_ONCE} ideas are on "
                                    "trial at once, and the one that adds most to your goal goes next."}
        elif r["id"] in later:
            r = {**r, "paper_note": later[r["id"]]}
        name = r.get("name")
        here = bool(name) and r["result"] != "unfinished" and (base / str(name) / "strategy.md").is_file()
        out.append({**{k: r.get(k) for k in ("id", "number", "name", "asset", "market", "text", "at", "result", "reason", "why",
                                             "model", "markets", "confirm", "paper_note", "used")},
                    "code": deployments.auto_code(str(name), now=now).get("auto_code") if here else None,
                    "on_paper": name in names, "plan_locked": bool(r.get("plan_locked")), "measures": r.get("measures") or [],
                    "strategy_href": f"#strategy/{name}" if here else None,
                    **{k: r.get(k) if r.get(k) is not None else [] if k in ("cards", "lessons_used", "checks", "notes") else None
                       for k in _NEW}, "state": _now_state(r), "trial": _trial_of(r), "waits": waits.get(r["id"]), "second_build": second_build.for_idea(r)})
    return out


def one(number: int, prompt: bool = False) -> Dict:
    """One idea in full, and with ``prompt`` the last question it was asked with, word for word."""
    row = next((r for r in ideas() if r["number"] == number), None)
    if not row:
        raise ValueError(f"there is no idea {number}")
    out = {**_shown([row])[0], "says": f"Idea {number}: {_state_of(row)}. {row['reason']}"}
    if prompt:
        try:
            out["prompt"] = (state.home() / PROMPTS / f"{row['id']}.txt").read_text(encoding="utf-8")
        except OSError:
            out["prompt"] = None
            out["says"] += f" Its question is not kept any more, only the last {KEEP_PROMPTS} are."
    return out


def _picked_names(mine: Dict) -> Dict[str, str]:
    """The names of the building blocks chosen under "I choose", from the stored list, for the page."""
    ids = {x for k in ("reasons", "tools", "data") for x in mine.get(k) or []}
    return {b["id"]: b["name"] for b in (_stored(BLOCKS).get("blocks") or []) if b.get("id") in ids} if ids else {}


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


def what_is_known() -> Dict:
    """What Auto ideas knows, from its parts: ``{"lessons", "parked", "progress", "says", "notes"}``. For a child."""
    notes: List[str] = []
    lessons = _try("idea_memory", lambda m: list(m.lessons()), [], notes)
    parked = _try("idea_park", lambda m: list(m.parked()), [], notes)
    parked = [{**p, "name": p.get("name") or p.get("title") or "An idea", "whatif_href": "#whatif" if p.get("replay") else None}
              for p in parked if isinstance(p, dict)]
    progress = _try("idea_memory", lambda m: m.progress(), None, notes)
    if isinstance(progress, dict):
        progress = {**progress, "measures": _measures(progress)}
    n, k = len(lessons), len(parked)
    return {"lessons": lessons, "parked": parked, "progress": progress, "notes": notes, "forward": _try("idea_park", lambda m: m.forward()),
            "says": f"{n} lesson{'' if n == 1 else 's'}, {k} parked idea{'' if k == 1 else 's'}." + "".join(f" {x}" for x in notes)}


def _measures(p: Dict) -> List[Dict]:
    """The three measures as short rows: ``{"key", "label", "value", "early", "note"}``. No value while it is too early to tell."""
    def pct(x: Any) -> str:
        return f"{x:.0%}" if _num(x) else "?"
    a, b, c = (p.get(k) if isinstance(p.get(k), dict) else {} for k in ("avoidable", "paper_vs_test", "goal"))
    months = [m for m in c.get("months") or [] if isinstance(m, dict) and _num(m.get("now"))]
    rows = (("avoidable", "Avoidable failures", a, f"{pct(a.get('now'))} now, {pct(a.get('before'))} before"),
            ("paper_vs_test", "Paper against its own test", b, f"{'-' if b['gap'] < 0 else '+'}${abs(b['gap']):.2f} for each $1 risked" if _num(b.get("gap")) else None),
            ("goal", "Chance of the goal, month by month", c, f"{pct(months[0]['now'])} to {pct(months[-1]['now'])}" if months else None))
    return [{"key": k, "label": w, "value": None if x.get("state") in (None, "too_early") else v, "early": x.get("state") in (None, "too_early"),
             "note": x.get("says") or "Too early to tell."} for k, w, x, v in rows]


def learned() -> Dict:
    """The same as it is stored, for the page."""
    return view().get("learned") or {"lessons": [], "parked": [], "progress": None, "notes": [], "says": WORKING}


def lesson(lesson_id: Any, act: Any, text: Any = None, source: str = "cli") -> Dict:
    """Change one lesson: ``edit``, ``mute``, ``unmute`` or ``delete``, and give all of them back. A lesson never changes a
    limit. For a child or the command line (``in_child``)."""
    if act not in ("edit", "mute", "unmute", "delete"):
        raise ValueError("a lesson can be changed with edit, mute, unmute or delete")
    if not isinstance(lesson_id, str) or not 1 <= len(lesson_id) <= 120:
        raise ValueError("say which lesson, by its id")
    if act == "edit" and (not isinstance(text, str) or not text.strip()):
        raise ValueError("a lesson needs some text")
    try:
        m = _part("idea_memory")
    except NoPart as e:
        raise ValueError(str(e)) from None
    if act == "edit":
        m.edit(lesson_id, text)
    elif act == "delete":
        m.delete(lesson_id)
    elif act == "mute":
        m.mute(lesson_id)
    else:
        m.mute(lesson_id, False)
    state.journal("auto_ideas_set", source=source, changed={"lesson": act}, old={}, lesson=lesson_id)
    return make_view()["learned"]


def find_blocks(q: Any = "", kind: Any = None, limit: Any = 40) -> Dict:
    """The building blocks an idea can be made of, from the stored list: those with every word, a name before a line.
    ``{"blocks", "kinds", "says"}``."""
    kinds = ["reason", "exit", "state", "tool", "data"]
    if kind and kind not in kinds:
        raise ValueError(f"kind must be one of {', '.join(kinds)}")
    try:
        limit = max(1, min(int(limit or 40), 200))
    except (TypeError, ValueError):
        raise ValueError("limit must be a whole number") from None
    view()                          # asks for a new one when there is none yet
    got, words = _stored(BLOCKS).get("blocks"), auto_draft.plain(q, 80).lower().split()
    first, then = [], []
    for b in got or []:
        if kind and b.get("kind") != kind:
            continue
        name = str(b.get("name")).lower()
        if all(w in name for w in words):
            first.append(b)
            if len(first) >= limit:
                break
        elif all(w in name or w in str(b.get("line")).lower() for w in words):
            then.append(b)
    rows = [*first, *then][:limit]
    return {"blocks": rows, "kinds": kinds,
            "says": WORKING if got is None else f"{len(rows)} building block{'' if len(rows) == 1 else 's'}."}


#: The dashboard's last cached read of each account, ``{connection: {"equity_usd", "loss_room_usd"}}``: set by the dashboard, asked
#: for when a child is started, and handed to it (``use_live``). No venue is ever asked for it here.
read_live: Callable[[], Dict] = dict
_live: Dict[str, Dict] = {}


def live_numbers() -> Dict[str, Dict]:
    try:
        return {str(n): {k: x.get(k) for k in ("equity_usd", "loss_room_usd")} for n, x in read_live().items() if isinstance(x, dict)}
    except Exception:  # noqa: BLE001 - without it the last stored balance counts
        return {}


def use_live(numbers: Any) -> None:
    """In the child: the numbers the dashboard handed over."""
    _live.clear()
    _live.update(numbers if isinstance(numbers, dict) else {})


def _for_account(m: Any, account: Optional[str]) -> Dict:
    """``goals.for_account`` with the cached read of that account."""
    name = account or (m.trading_connection() if hasattr(m, "trading_connection") else None)
    return _call(m.for_account, account, live=_live.get(name) if name else None)


def learn_market(connection: Any, symbol: Any, market: Any) -> None:
    """What an adapter said about a market while the app asked it for something else (its smallest order), kept for the brief.
    Nothing here asks one."""
    if connection and symbol and isinstance(market, dict):
        _try("idea_brief", lambda m: m.learn_venue(str(connection), {str(symbol): market}))


_NO_GOAL = {"connection": None, "account": None, "label": None, "make_usd": None, "lose_usd": None, "made_usd": None, "left_to_make": None,
            "left_to_lose": None, "risk_usd": None, "max_open": None, "says": "Your goal could not be read, so ideas are judged on growth against the drop."}


def _goal(account: Optional[str], notes: Optional[List[str]] = None) -> Dict:
    """The goal of the account Auto ideas aims at, worked out now. Without it: grow, with nothing known of the room."""
    got = _try("goals", lambda m: _for_account(m, account), None, notes)
    return {**_NO_GOAL, "connection": account, **(got if isinstance(got, dict) else {})}


def _judged_on(account: Optional[str], notes: Optional[List[str]] = None) -> Dict:
    """The goal a new idea is judged on: that of the account on its first day (``goals.from_the_start``)."""
    goal = _goal(account, notes)
    return _try("goals", lambda m: m.from_the_start(goal), goal)


def goal_of(connection: Optional[str] = None) -> Dict:
    """The goal of one account, or of the one Auto ideas aims at (its setting, else the one that trades), as stored."""
    v, name = view(), connection or _read()["settings"]["account"]
    if not name:
        got = v.get("goal")
    else:
        got = next((a for a in v.get("accounts") or [] if a.get("connection") == name), None)
        if connection and got is None and v:
            raise ValueError(f"there is no connection called {auto_draft.plain(connection, 60)!r}")
    return got or {**_NO_GOAL, "connection": name, "says": WORKING}


def goal_now(connection: Optional[str] = None) -> Dict:
    """The same worked out now. For a child or the command line."""
    try:
        return _for_account(_part("goals"), connection or _read()["settings"]["account"])
    except NoPart:
        return _goal(connection)


def in_child(what: str, body: Dict) -> Dict:
    """A change a request makes in another part (a lesson, the goal): done by a child, so the dashboard only waits for it, with
    no lock held. Raises ValueError with its sentence."""
    got = auto_draft.part(what, {**body, "live": live_numbers()}, None, VIEW_SECONDS)
    if got.get("error"):
        raise ValueError(got["error"])
    return got


def set_goal(connection: Any, make_usd: Any, source: str) -> Dict:
    """How much to make on an account, None to just grow. It changes no limit. For a child or the command line."""
    try:
        m = _part("goals")
    except NoPart as e:
        raise ValueError(str(e)) from None
    name = connection or m.for_account(_read()["settings"]["account"]).get("connection")
    if not isinstance(name, str) or not name:       # no account yet: it waits in the profile for the first one
        state.set_goal_amount(make_usd)
        make_view()
        return _for_account(m, None)
    if make_usd is not None and (not _num(make_usd) or make_usd <= 0):
        raise ValueError("how much to make must be an amount in dollars above 0, or empty to just grow")
    got = m.set_target(name, make_usd, source)
    make_view()
    return got


def _lines(name: str) -> int:
    try:
        with open(state.home() / name, "rb") as f:
            return sum(1 for x in f if x.strip())
    except OSError:
        return 0


def _closed() -> int:
    """How many trades with real orders ended, by the lines of the trade log."""
    try:
        with open(state.home() / "trades.jsonl", "rb") as f:
            return sum(b'"event": "closed"' in x or b'"event":"closed"' in x for x in f)
    except OSError:
        return 0


def count_parts() -> Dict[str, Any]:
    """What each part of the dashboard has to teach, as a count of today; ``events`` says whether a calendar is
    read, and None means it could not be counted. It reads whole logs, so it is for a child."""
    def library() -> int:
        from . import library as lib
        c = lib.summary()
        return int(c.get("indicators") or 0) + int(c.get("concepts") or 0)

    def screener() -> int:
        from . import screen
        got = screen.last() or {}
        return len(got.get("rows") or got.get("markets") or [])

    def events() -> bool:
        from . import events as cal
        return bool(cal.listing(upcoming=1).get("upcoming"))

    def lessons() -> int:
        rows = _try("idea_memory", lambda m: [x for x in m.lessons() if not x.get("muted")])
        if rows is None:
            from . import lessons as hand
            rows = hand.load().get("lessons") or []
        return len(rows)

    def refused() -> int:
        from . import whatif
        return sum(isinstance(x, dict) for x in whatif.read_cache(state.home()).values())

    def buildable() -> Dict[str, int]:
        from . import blocks
        kinds = [b["kind"] for b in blocks.load() if b.get("buildable", True)]
        return {word: kinds.count(k) for k, word in (("tool", "tools"), ("reason", "reasons"), ("exit", "exits"), ("state", "states"), ("data", "data"))}

    out: Dict[str, Any] = {}
    for k, fn in (("library", library), ("buildable", buildable), ("strategies", lambda: len({r.get("strategy") for r in deployments.load()} - example.names())),
                  ("screener", screener), ("events", events), ("tests", lambda: _lines(state.RUNS)),
                  ("paper", lambda: len({r.get("strategy") for r in deployments.load() if r.get("mode") == "paper"} - example.names())),
                  ("live", _closed), ("whatif", refused), ("lessons", lessons)):
        try:
            out[k] = fn()
        except Exception:  # noqa: BLE001 - one part that cannot be counted is only not counted
            out[k] = None
    return {**out, "backtests": out["tests"]}


def accounts_goals() -> List[Dict]:
    """The goal of every connected account, for the goal window: ``{"connection", "label", "make_usd", "lose_usd", ...}``."""
    try:
        names = sorted(state.read_json("connections.json", {}) or {})
    except (OSError, ValueError):
        return []
    rows = [r for r in (_try("goals", lambda m: _for_account(m, n)) for n in names[:50]) if isinstance(r, dict)]
    labels = [r.get("label") for r in rows]         # the first account of every connection is called the same
    return [{**r, "label": r["label"] if r.get("label") and labels.count(r["label"]) == 1 else r.get("connection")} for r in rows]


def status(now: Optional[float] = None) -> Dict:
    """The whole body the page reads. Stored results only: the parts are never asked here."""
    now = time.time() if now is None else now
    d, seen = _read(), view()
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
            "running": next((w for k, _, w in PARTS if k == (run or {}).get("part")), "One idea is being tested."),
            "paused": "Paused. Nothing runs until you resume it.",
            "cap": f"Today's limit of {s['max_per_day']} ideas is reached. The next one is tomorrow.",
            "waiting": f"The next idea is in {_in((next_at or now) - now)}."}.get(word, (problem or {}).get("says"))
    b = d["before"] or {"tried": 0, "passed": 0}
    asset = next_asset(s["markets"], st.get("last_asset"))
    if len(s["markets"]) > 1 and seen.get("picks"):
        asset = None        # the kind of market is picked with the idea then, so nobody knows it yet
    goal, nothing = goal_of(), st.get("nothing_fits") if s["on"] else None
    on_trial = [{"id": r["id"], "number": r["number"], **t} for r in rows for t in [_trial_of(r)] if t and t["state"] == "trial"]
    states = [_now_state(r) for r in rows]
    first = first_run.view(d, rows, now)
    if first and first["state"] in first_run.ACTIVE and not run and s["on"]:      # its next idea comes first, whatever the schedule or the limit say
        word, says = "waiting" if word == "cap" else word, first["says"]
        next_at = max(now, st["first"].get("until") or 0)
    # also kinds of ideas that did not fit, which were never written
    waiting = (seen.get("learned") or {}).get("parked")
    return {
        "settings": {**{k: s[k] for k in DEFAULTS if k != "bar"}, "bar": bar_of(s["bar"], _rules())},
        "state": word, "agent": {"name": program["label"] if program else None, "found": bool(program)},
        "now": {**{k: run.get(k) for k in ("id", "number", "step", "asset", "name", "market", "text", "started_at", "part",
                                           "direction", "why_direction")},
                "eta_s": _eta(run, rows, now)} if run else None,
        "next_at": int(next_at) if next_at else None, "next_asset": asset if s["on"] else None,
        "tally": {"tried": b["tried"] + sum(r["result"] != "unfinished" for r in rows),
                  "passed": b["passed"] + sum(r["result"] == "pass" for r in rows),
                  "listed": len(rows), "before": d["before"]},
        "today": [{"id": r["id"], "result": r["result"]} for r in today], "today_left": left,
        "recent": _shown(rows[-5:][::-1]), "last": (_shown(rows[-1:]) or [None])[0],
        "problem": {"says": problem["says"], "at": int(problem.get("at") or now)} if problem else None,
        "says": f"Nothing fits this account now. {nothing['says']}" if nothing and word == "waiting" else says,
        "first_run": first, "first_offer": first_run.offer(d, rows), "example": example.shown(first_run.active(st)),
        "goal": goal, "accounts": seen.get("accounts") or [], "parts": seen.get("parts") or {}, "trial": on_trial, "nothing_fits": nothing,
        "picked": _picked_names(s["mine"]), "second_build": second_build.status(s),
        "counts": {"tested": b["tried"] + sum(r["result"] != "unfinished" for r in rows),
                   "candidates": states.count("candidate"), "trial": states.count("trial"), "proven": states.count("proven"), "waiting": len(st.get("line") or []),
                   "parked": states.count("parked") if waiting is None else len(waiting)}}


# ================================================================== when a run may start

_frames: Dict[str, Any] = {}


def _live_timeframes() -> List[int]:
    """Milliseconds of each candle a live strategy decides on, an hour or longer. One that cannot be read
    counts as an hour, the strictest."""
    try:
        at = (state.home() / "deployments.json").stat()
        key = (str(state.home()), at.st_mtime_ns, at.st_size)
    except OSError:
        key = (str(state.home()), 0, 0)
    if _frames.get("key") == key and time.monotonic() - _frames["at"] < 60:      # reading a strategy is not free
        return _frames["got"]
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
    got = sorted(t for t in out if t >= 3_600_000)
    _frames.update(key=key, at=time.monotonic(), got=got)
    return got


def quiet_until(now: float) -> Optional[float]:
    """When a run may start again, if now is just before (or just after) a live candle closes."""
    until = None
    for tf in _live_timeframes():
        size = tf / 1000
        for close in ((now // size) * size, (now // size + 1) * size):
            if close - QUIET_BEFORE <= now < close + QUIET_AFTER:
                until = max(until or 0, close + QUIET_AFTER)
    return until


def ask_now(source: str, now: Optional[float] = None, seed: Any = None) -> None:
    """Run one now: checked here, started by the dashboard's own loop. Raises :class:`Busy`. ``seed``: the random
    number of an earlier idea, to draw the same way again."""
    now = time.time() if now is None else now
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2 ** 32):
        raise ValueError("the random number must be a whole number, as an idea shows it")

    def fn(d: Dict) -> None:
        s, st = d["settings"], d["state"]
        if not s["on"]:
            raise Busy("Auto ideas is off. Turn it on first.")
        if _running(st):
            raise Busy("One is already running. Wait for it.")
        if s["paused"]:
            raise Busy("Auto ideas is paused. Resume it first.")
        if first_run.active(st):
            raise Busy("The first ideas are being tried one after the other. The next one starts by itself.")
        if len(_today(ideas(), now)) >= s["max_per_day"]:
            raise Busy(f"Today's limit of {s['max_per_day']} ideas is reached.")
        if crowded():
            raise Busy("Your computer is very busy now. Try again when it is calmer.")
        q = quiet_until(now)
        if q:
            raise Busy(f"A candle of a live strategy is about to close. Try again in {_in(q - now)}.")
        if not agent_program.find():
            raise Busy(agent_program.NOT_FOUND)
        st["asked"] = now
        st.pop("seed", None)
        if seed is not None:
            st["seed"] = seed
        state.journal("auto_ideas_set", source=source, changed={"run": "now"}, old={})
    _update(fn)


# ================================================================== the engine

class Unfinished(Exception):
    """A run that has no result, with the one plain reason. ``kind``: the technical trouble behind it, when it was one
    (``first_run`` counts them)."""

    def __init__(self, says: str, kind: Optional[str] = None):
        super().__init__(says)
        self.kind = kind


class NothingFits(Exception):
    """No kind of idea fits the account now, so nothing was asked. ``told``: what would change it."""

    def __init__(self, told: Dict):
        self.told = told
        super().__init__(told["says"])


class Engine:
    """The part of a running dashboard that does the runs: ``loop`` on a thread of its own, one run at a
    time on another. Only one dashboard per home does them (``_lease``)."""

    def __init__(self, publish: Optional[Callable[[str, Any], None]] = None):
        self.publish = publish or (lambda event, body: None)
        self.stop = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self._held: Any = None
        self._seen: Any = None
        self.house: Optional[threading.Thread] = None
        self._house_at = time.monotonic() + HOUSE_FIRST
        self.viewing: Optional[threading.Thread] = None
        self._view_at = time.monotonic() + VIEW_FIRST
        self.second: Optional[threading.Thread] = None
        self._second_at = 0.0
        self._showing = threading.Lock()
        self.looking: Optional[threading.Thread] = None
        self.adding: Optional[threading.Thread] = None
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
                first_run.beat(now)
                self._add_example()
                if self.busy():
                    d = _read()
                    if not d["settings"]["on"] or d["state"].get("halt") and d["state"]["halt"] == (d["state"].get("run") or {}).get("id"):
                        self.stop.set()
                elif not any(t and t.is_alive() for t in (self.house, self.second)):
                    self._start_due(now)
                    self._keep_house(now)
                    self._keep_view()
                    self._keep_second(now)
                self._keep_ready()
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

    def _keep_house(self, now: float) -> None:
        """Once an hour, when there are ideas and nothing runs: look at the trials and the parked ideas and gather what the
        other parts learned, in a process of its own (``house_work``)."""
        if self.busy() or time.monotonic() < self._house_at or quiet_until(now) or not (state.home() / LOG).exists():
            return
        if crowded():
            self._house_at = time.monotonic() + WAIT_CROWDED
            return
        self._house_at = time.monotonic() + HOUSE_EVERY
        self.house = threading.Thread(target=self._house, daemon=True, name="auto-ideas-house")
        self.house.start()

    def _keep_view(self) -> None:
        """A page asked and what is stored is old: a child makes a new view. Not while anything else is at work, which makes one
        at its end, and not on an overloaded computer."""
        if not _asked_for_view.is_set() or self.busy() or time.monotonic() < self._view_at or any(
                t and t.is_alive() for t in (self.house, self.viewing)):
            return
        self._view_at = time.monotonic() + VIEW_EVERY
        if crowded():
            return
        _asked_for_view.clear()
        self.viewing = threading.Thread(target=self._child, args=("view", VIEW_SECONDS), daemon=True, name="auto-ideas-view")
        self.viewing.start()

    def _keep_second(self, now: float) -> None:
        """The second build of an idea that passed, or one the person asked for (``second_build``), when nothing else is at work."""
        if self.busy() or self.house and self.house.is_alive() or time.monotonic() < self._second_at:
            return
        job = second_build.due(now)
        if not job:
            return

        def work() -> None:
            try:
                second_build.make(job, self._tell)
            except Exception:  # noqa: BLE001 - it only informs: a fault in it (a full disk) stops nothing, and is not tried at every look
                traceback.print_exc()
                self._second_at = time.monotonic() + 60

            # an idea that came due meanwhile was held up, not slept through
            end, st = time.time(), _read()["state"]
            late = [k for k in ("next_at", "asked") if _num(st.get(k)) and now <= st[k] < end]
            if late:
                _update(lambda d: d["state"].update({k: end for k in late if d["state"].get(k) == st[k]}))
            self._tell()
        self.second = threading.Thread(target=work, daemon=True, name="auto-ideas-second-build")
        self.second.start()

    def _keep_ready(self) -> None:
        """A page shows the offer of a first run: look whether an idea can run here, which starts other programs, and tell the page."""
        if first_run.asked.is_set() and not (self.looking and self.looking.is_alive()):
            first_run.asked.clear()

            def work() -> None:
                if first_run.look():
                    self.publish("auto_ideas", status())
            self.looking = threading.Thread(target=work, daemon=True, name="auto-ideas-ready")
            self.looking.start()

    def _add_example(self) -> None:
        """The example strategy of a first run, on a thread of its own: no idea waits for it."""
        d = _read()
        if not example.wanted(d["state"]) or self.adding and self.adding.is_alive():
            return
        if not d["settings"]["on"]:       # turned off before it was there
            _update(lambda x: x["state"].update(example={"state": "none"}))
            return

        def work() -> None:
            if example.add(_update, threading.Event()):
                self.publish("auto_ideas", status())
        self.adding = threading.Thread(target=work, daemon=True, name="auto-ideas-example")
        self.adding.start()

    def _child(self, what: str, seconds: float, body: Optional[Dict] = None) -> Dict:
        """Work of the parts in a child. A fault is printed for whoever looks and stops nothing."""
        try:
            got = auto_draft.part(what, {**(body or {}), "live": live_numbers()}, None, seconds)
        except Exception as e:  # noqa: BLE001 - it is done again later
            got = {"error": auto_draft.plain(e, 200) or type(e).__name__}
        for said in [got.get("error"), *(got.get("problems") or [])]:
            if said:
                print(f"Auto ideas, {what}: {said}", file=sys.stderr)
        return got

    def _house(self) -> None:
        try:
            with _turn(wait=False) as mine:
                if mine:
                    self._child("house", HOUSE_SECONDS)
                    self._next_in_line()
        except Exception:  # noqa: BLE001 - housekeeping is tried again in an hour
            traceback.print_exc()
        self._tell()

    def _show(self) -> None:
        """Tell the pages how it stands now. One at a time, so an older step never arrives after a newer one."""
        with self._showing:
            self.publish("auto_ideas", status())

    def _tell(self) -> None:
        """A change from the command line, or of a run, reaches an open page."""
        sig = []
        for n in (FILE, LOG, VIEW, second_build.FILE, second_build.LOG):
            try:
                st = (state.home() / n).stat()
                sig.append((st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append(None)
        if sig != self._seen:
            first, self._seen = self._seen is None, sig
            if not first:
                self._show()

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
        if first_run.active(st):        # one after the other, and nothing scheduled in between
            if first_run.next_one(now):
                self._start(now, ideas(), agent_program.find(), first=True)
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
        if crowded():
            says = "Your computer is very busy now, so the next idea waits until it is calmer."
            _update(lambda x: (x["state"].pop("asked", None), x["state"].update(next_at=now + WAIT_CROWDED, note={"says": says, "at": int(now)})))
            return
        program = agent_program.find()
        if not program:
            _update(lambda x: (x["state"].pop("asked", None), x["state"].update(next_at=now + step)))
            return
        self._start(now, rows, program)

    def _start(self, now: float, rows: List[Dict], program: Optional[Dict], first: bool = False) -> None:
        run = self._begin(now, rows, program, first) if program else None
        if run:
            self.stop = threading.Event()
            self.thread = threading.Thread(target=self._work, args=(run, program, self.stop), daemon=True, name="auto-ideas")
            self.thread.start()

    def _begin(self, now: float, rows: List[Dict], program: Dict, first: bool = False) -> Optional[Dict]:
        """Put the run on record, before anything of it happens. ``first``: one of the first run, and only that while it is going."""
        def fn(d: Dict) -> Optional[Dict]:
            s, st = d["settings"], d["state"]
            if not s["on"] or s["paused"] or st.get("run") or first != first_run.active(st):
                return None
            asset = next_asset(s["markets"], st.get("last_asset"))
            number = max([(d["before"] or {}).get("tried", 0), *(r["number"] for r in rows)]) + 1
            run = {"id": os.urandom(5).hex(), "number": number, "asset": asset, "step": "idea", "started_at": int(now),
                   "part": "brief", "seed": int(st["seed"]) if st.get("seed") is not None else int.from_bytes(os.urandom(4), "big"),
                   "step_at": now, "pid": os.getpid(), "agent": program["key"], "took": {}}
            if first and not first_run.begun(st, run["id"], now):
                return None
            st.update(run=run, last_asset=asset, last_start=now, next_at=now + s["every_hours"] * 3600)
            for k in ("asked", "note", "seed", "halt"):
                st.pop(k, None)
            return run
        return _update(fn)

    # ---- one run
    def _put(self, run: Dict, **fields: Any) -> None:
        """Keep where the run is, on disk first: what a restart finds is never ahead of the facts."""
        now = time.time()
        if "step" in fields and fields["step"] != run["step"]:
            run["took"][run["step"]] = round(run["took"].get(run["step"], 0) + now - run["step_at"], 1)
            run["step_at"] = now
        run.update(fields)

        def fn(d: Dict) -> None:
            if (d["state"].get("run") or {}).get("id") == run["id"]:
                d["state"]["run"] = run
        _update(fn)
        self._tell()

    def _line(self, run: Dict, result: str, reason: str, **more: Any) -> Dict:
        out = {**{k: run.get(k) for k in ("id", "number", "asset", "name", "market", "text", "why", "started_at", "model", "used", "seed",
                                          "direction", "why_direction", "from", "cards", "lessons_used", "checks", "notes")},
               "at": int(time.time()), "result": result, "reason": auto_draft.plain(reason, 240),
               "state": {"pass": "candidate", "fail": "dropped"}.get(result, "unfinished"), "cause": None,
               "plan_locked": bool(run.get("plan")), "measures": [], "agent": run.get("agent"), "took": run.get("took"), **more}
        out["learned"] = what_it_taught(out)
        return out

    def _save(self, run: Dict, idea: Dict, failed: bool = False, learn: bool = False, kind: Optional[str] = None) -> None:
        """Write the one line of this idea, with ``learn`` hand it to the memory, then take the run off the record.
        ``kind``: the technical trouble that ended it, if one did."""
        if run["id"] not in {r["id"] for r in ideas()}:
            if idea["result"] == "pass" and _read()["settings"]["second_build"]:
                idea["second_build"] = True         # wanted: what makes it reads this list, so a restart loses none (second_build.py)
            kept.append(state.home() / LOG, idea)
            state.journal("auto_idea", **self._tags(run), id=run["id"], number=run["number"], strategy=idea.get("name"),
                          symbol=idea.get("market"), asset=run["asset"], result=idea["result"], says=idea["reason"],
                          **({"state": idea["state"]} if idea.get("state") else {}))
        if learn:        # its line is on disk, so whatever goes wrong here is done by the housekeeping later
            self._put(run, part="learn", idea=idea)
            self._child("learn", VIEW_SECONDS, {"id": run["id"]})

        def fn(d: Dict) -> None:
            st = d["state"]
            st.pop("run", None)
            st.pop("halt", None)
            first_run.ended(d, run["id"], kind, text=idea["reason"])
            if idea["result"] != "unfinished" or idea.get("state") in ("dropped", "parked"):
                st.pop("fails", None)
                st.pop("block", None)
            elif failed:
                st["fails"] = int(st.get("fails") or 0) + 1
                # the person said yes to all of a first run, so it is only looked at after its end
                if st["fails"] >= FAILS and d["settings"]["on"] and not d["settings"]["paused"] and not first_run.active(st):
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
        kind = None
        try:
            with _turn():
                idea = self._one(run, program, stop)
        except agent_program.NoAnswer as e:
            if e.kind == "signed_out":      # nothing was asked and nothing was used: no idea to list
                self._undo(run)

                def fn(d: Dict) -> None:
                    d["state"].pop("run", None)
                    first_run.ended(d, run["id"], e.kind, listed=False)
                    d["state"]["block"] = {"says": str(e), "at": int(time.time())}
                _update(fn)
                self._tell()
                return
            kind = e.kind
            idea = self._none(run, stop, str(e))
        except NothingFits as e:        # nothing was asked and nothing was used: no idea to list
            told = {**e.told, "at": int(time.time())}
            _update(lambda d: (d["state"].pop("run", None), first_run.ended(d, run["id"], "nothing", listed=False, text=told["says"]),
                               d["state"].update(nothing_fits=told)))
            self._child("view", VIEW_SECONDS)
            self._tell()
            return
        except (Unfinished, NoPart, auto_draft.DraftError) as e:
            kind = "part" if isinstance(e, NoPart) else getattr(e, "kind", None)
            idea = self._none(run, stop, str(e))
        except Exception as e:  # noqa: BLE001 - a fault of ours ends this run, nothing else
            traceback.print_exc()
            kind = "app"
            idea = self._none(run, stop, f"Something went wrong in the app ({type(e).__name__}).")
        self._save(run, idea, failed=not stop.is_set(), learn=not stop.is_set(), kind=None if stop.is_set() else kind)
        self._tell()

    def _none(self, run: Dict, stop: threading.Event, reason: str) -> Dict:
        self._undo(run)
        if stop.is_set():
            reason = "You stopped it while it ran." if _read()["settings"]["on"] else "You turned Auto ideas off while it ran."
        return self._line(run, "unfinished", reason)

    def _one(self, run: Dict, program: Dict, stop: threading.Event) -> Dict:
        if not locked_code.can_lock():
            raise Unfinished("The system's sandbox did not work just now, and the code of an idea never runs without it.", "sandbox")
        s = _read()["settings"]
        bar = bar_of(s["bar"], _rules())
        ctx = self._prepare(run, s, stop)
        cut = ctx["cut"]
        for round_ in range(2):
            draft, md, asked = self._draft(run, program, stop, s, bar, ctx)
            name = draft["name"]
            markets, source = draft["markets"], auto_draft.ASSETS[run["asset"]]["source"]
            bars = auto_draft.bars_for(run["asset"], draft["timeframe"])
            # on record first: a stop in the middle of writing it must know what to take away
            self._put(run, step="plan", part="checks", name=name, market=markets[0], text=draft["idea"], why=draft["why"], placed=name,
                      cards=draft["cards"], files=auto_draft.digest(md.encode(), draft["signal_py"].encode()))
            auto_draft.place(name, md, draft["signal_py"])
            got = self._cli(run, stop, ["validate", name])
            row = next((r for r in got["json"] or [] if r.get("name") == name), {}) if isinstance(got["json"], list) else {}
            checks = row.get("checks") or {}
            if got["rc"] != 0 or checks.get("errors") != [] or str(checks.get("says", "not")).startswith("not"):
                raise Unfinished("The code did not pass the app's own check.")
            body = {"name": name, "markets": markets, "source": source, "timeframe": draft["timeframe"],
                    "bars": bars + _sealed_bars(draft["timeframe"], cut), "goal": ctx["goal"], "running": ctx["running"], "cut": cut}
            twin = self._same_bet(run, stop, body, ctx, draft)
            if not twin:
                break
            if round_:
                self._undo(run)
                return self._line(run, "unfinished", f"It wins and loses on the same days as {twin['name']} ({twin['share']:.0%} alike), twice, so "
                                  f"it was not tested.", state="dropped", cause="duplicate")
            self._undo(run)
            self._put(run, step="idea", part="idea", placed=None, name=None, market=None, text=None)
            ctx["again"] = auto_draft.another(asked, name, draft["idea"], twin)
        why = {k: draft[k] for k in ("idea", "why", "wrong_if")}
        self._put(run, part="plan")
        many = ["--symbols", ",".join(markets)] if len(markets) > 1 else ["--symbol", markets[0]]
        got = self._cli(run, stop, ["test-plan", "lock", name, *many, "--bars", str(bars), "--data", source, "--until", _date(cut),
                                    *(["--venue", ctx["venue"]] if ctx.get("venue") else []),       # the costs of the account it is for
                                    *(f"--{k.replace('_', '-')}={v}" for k, v in why.items())])
        plan = (got["json"].get("plan") or {}).get("id") if isinstance(got["json"], dict) else None
        if "already locked" in got["error"]:
            self._undo(run)
            return self._line(run, "unfinished", "It has the same code as an earlier strategy, so it was not tested again.",
                              state="dropped", cause="duplicate")
        if got["rc"] != 0 or not plan:
            raise Unfinished(f"The test plan could not be locked: {got['error']}")
        self._put(run, step="testing", part="test", plan=plan)

        got = self._cli(run, stop, ["backtest", name, "--plan", "--write", *(["--symbol", markets[0]] if len(markets) == 1 else [])],
                        TEST_SECONDS)
        # the saved run is what counts, not what was printed: the strategy's code runs in that process too
        rows = [r for r in state.read_runs(name) if set(r.get("symbols") or []) <= set(markets)]
        if got["rc"] != 0 or not rows:
            raise Unfinished(_no_result(got["error"], source), _price_trouble(got["error"]))
        app = judge(markets[0], rows[-1], bar)
        got = self._judged(run, stop, {**body, "brief": ctx["brief"], "run": rows[-1].get("n")})
        judged, fits = got["judged"], got.get("fits")
        run["notes"] = [*run["notes"], *(got.get("notes") or [])]
        end = verdict(app, judged)
        opened, sealed = False, None
        if end["state"] == "candidate":
            if isinstance(fits, dict) and fits.get("ok") is False:
                end = {"state": "parked", "cause": "does_not_fit", "change": auto_draft.plain(fits.get("change"), 300) or None,
                       "reason": auto_draft.plain(fits.get("why"), 240) or "It does not fit your account now."}
            else:
                self._put(run, part="sealed")
                # opened on record and read by the same child, from the day the first test ended on
                sealed = last = self._judged(run, stop, {**body, "sealed": True, "plan": plan})["judged"]
                opened = True
                few = _sealed_word(last) == "too_few"
                judged = {**judged, "sealed": _sealed_word(last), "info": [*(judged.get("info") or []), *((last.get("info") or [])[:1] if few else [])],
                          "measures": [*(judged.get("measures") or []), {
                    "key": "sealed", "label": "Newest six months, unseen until now, for each $1 risked", "got": last.get("avg_r"),
                    "shown": _dollar(last.get("avg_r")), "needed": "above $0" + (", but too few trades to tell" if few else ""),
                    "ok": last["state"] == "candidate", "unit": "R"}]}
                if last["state"] != "candidate":
                    end = {"state": "dropped", "cause": "sealed_failed", "reason": because("sealed_failed", last)}
        confirm = self._confirm(run, stop, name, markets[0], source) if end["state"] == "candidate" else None
        self._put(run, step="result", part="result", market=markets[0])
        result = "pass" if end["state"] == "candidate" else "fail"
        idea = self._line(run, result, end["reason"], state=end["state"], cause=end.get("cause"), change=end.get("change"),
                          measures=app["measures"], judged=judged, sealed=sealed, confirm=confirm, markets=_by_market(rows[-1], app, judged),
                          plan_locked=app["planned"], sealed_opened=opened, timeframe=draft["timeframe"], source=source)
        self._put(run, idea=idea)          # the result is on disk before anything else happens with it
        if result == "pass":
            watch = self._watchable(run, stop, name, markets, source)
            idea["paper_note"] = self._wait_in_line(run, idea, watch, stop) or self._paper(run, name, watch, stop)
        return idea

    # ---- the steps before the question
    def _prepare(self, run: Dict, s: Dict, stop: threading.Event) -> Dict:
        """**brief**, **direction** and **cards**, worked out by a child (``prepare``). Raises :class:`NothingFits`."""
        self._put(run, part="brief", notes=[])
        got = auto_draft.part("prepare", {"settings": s, "seed": run["seed"], "asset": run["asset"], "live": live_numbers()}, stop,
                              CHECK_SECONDS)
        if got.get("error"):
            raise Unfinished(got["error"] if got.get("no_judge") else f"The kind of idea could not be picked: {got['error']}.", "part")
        run["notes"] = got["notes"]
        if got.get("nothing"):
            raise NothingFits(got["nothing"])
        self._put(run, part="direction", asset=got["direction"]["kind"], direction=got["direction"], why_direction=got["why"], **{"from": got["from"]})
        _update(lambda x: x["state"].pop("nothing_fits", None))
        self._put(run, part="cards", lessons_used=[{k: x.get(k) for k in ("id", "text", "state")} for x in got["more"]["lessons"]])
        return {**got, "again": None}

    def _draft(self, run: Dict, program: Dict, stop: threading.Event, s: Dict, bar: Dict, ctx: Dict):
        """One idea from the agent, checked, with one repair round: ``(draft, strategy.md, the question)``."""
        self._put(run, part="idea")
        more = ctx["more"]
        # one that failed in the sealed months is left out: the next idea is judged on nearly the same months
        recent = [r for r in ideas() if r.get("cause") != "sealed_failed"][-auto_draft.RECENT:] if s["learn_from"]["backtests"] else []
        q = ctx["again"] or auto_draft.question(run["asset"], bar, ctx["known"], recent, state.profile().get("goal") or "", more)
        model = model_of(s)
        names = spec.discover()
        taken = {example.NAME} | set(names) | {r.get("name") for r in ideas()} | {r.get("strategy") for r in deployments.load()}
        taken |= {r.get("strategy") for r in _plans()}
        prompt, problems = q, []
        for round_ in range(2):
            _keep_prompt(run["id"], prompt)
            a = agent_program.ask(auto_draft.SYSTEM, prompt, model, stop, program)
            used = run.get("used") or {"tokens_in": 0, "tokens_out": 0, "seconds": 0, "answers": 0}
            self._put(run, model=a["model"], used={"answers": used["answers"] + 1, **{
                k: round(used[k] + a[k], 1) for k in ("tokens_in", "tokens_out", "seconds")}})
            try:
                draft = auto_draft.parse(a["text"], run["asset"], more)
                draft["name"] = auto_draft.free_name(draft["name"], taken)
                source = self._source(draft, stop)
                draft["markets"] = self._test_on(run, draft, s, more, ctx["cut"], stop)
                got = auto_draft.check(draft, source, stop)
                if not got.get("errors") and isinstance(got.get("strategy_md"), str):
                    return draft, got["strategy_md"], q
                problems = got.get("errors") or ["The draft could not be checked."]
            except auto_draft.DraftError as e:
                problems = e.problems
            prompt = auto_draft.repair(q, a["text"], problems)
        raise Unfinished(f"The draft was not clean after one repair: {problems[0]}")

    def _test_on(self, run: Dict, draft: Dict, s: Dict, more: Dict, cut: int, stop: threading.Event) -> List[str]:
        """The markets of the test: the idea's own, then others of its kind that the account offers, drawn before
        anything is known of the result, each with enough prices before the sealed months."""
        own, tf, source = draft["markets"], draft["timeframe"], auto_draft.ASSETS[run["asset"]]["source"]
        others = [m for m in more.get("markets") or [] if m not in own]
        random.Random(run["seed"]).shuffle(others)
        if not others and len(own) == 1:
            return own          # nothing to choose from: the test itself says whether there are prices
        want = max(len(own), s["test_markets"] if others else 0)
        got = auto_draft.prices(source, [*own, *others[:want + 4]], tf, auto_draft.bars_for(run["asset"], tf) + _sealed_bars(tf, cut), cut,
                                data.MIN_BARS * 4, want, stop)
        if own[0] not in got["markets"]:
            why = _no_result(got["errors"].get(own[0]) or "no candles", source)
            if got["markets"] and why.startswith("No usable prices"):    # others have prices: the agent may choose one of them
                raise auto_draft.DraftError([f"{own[0]} has no usable prices to test on. Choose another market from the list, for example "
                                             f"{got['markets'][0]}, and write the rule for it."])
            raise Unfinished(why, _price_trouble(got["errors"].get(own[0]) or ""))
        n = len(got["markets"])
        self._check(run, "prices", "Enough prices", True, f"Tested on {n} market{'' if n == 1 else 's'} of {source}."
                    + (f" Left out for want of prices: {', '.join(list(got['errors'])[:4])}." if got["errors"] else ""))
        return got["markets"]

    def _check(self, run: Dict, key: str, label: str, ok: Optional[bool], says: str) -> None:
        rows = [c for c in run.get("checks") or [] if c["key"] != key]
        run["checks"] = [*rows, {"key": key, "label": label, "ok": ok, "says": auto_draft.plain(says, 240),
                                  "text": auto_draft.plain(f"{label}: {says}", 300)}]

    def _same_bet(self, run: Dict, stop: threading.Event, body: Dict, ctx: Dict, draft: Dict) -> Optional[Dict]:
        """The strategy this one wins and loses with, or None. On one market, before the plan: how alike is all
        that is read of it, never how good."""
        n = len(spec.get(body["name"]).params or {})
        self._check(run, "simple", "Simple", True, f"{len(draft['cards'])} building blocks, {n} number{'' if n == 1 else 's'}.")
        fit = ctx.get("fit")
        if isinstance(fit, dict):
            self._check(run, "fits", "Fits your account", bool(fit.get("ok")), fit.get("why") or "Nothing known speaks against it.")
        base = ctx.get("improve")
        got = auto_draft.part("alike", {**body, "markets": body["markets"][:1], "not": [base["name"]] if base else []}, stop, CHECK_SECONDS)
        twin = got.get("alike") if isinstance(got.get("alike"), dict) else None
        same = bool(twin and twin["share"] >= auto_draft.ALIKE)
        self._check(run, "different", "Moves differently from what is there", None if got.get("error") else not same,
                    f"It could not be compared: {got['error']}." if got.get("error") else
                    f"{max(0, twin['share']):.0%} like {twin['name']}, the closest." if twin else
                    "Nothing here has enough results to compare it with.")
        self._put(run)
        return twin if same else None

    def _judged(self, run: Dict, stop: threading.Event, body: Dict) -> Dict:
        """The judge's word on one test, in a process of its own: ``{"judged", "fits", "notes"}``. No word means no result."""
        got = auto_draft.part("test", body, stop, PART_SECONDS)
        j = got.get("judged")
        if not isinstance(j, dict) or j.get("state") not in STATES:
            why = auto_draft.plain(got.get("error") or "no result", 160)
            raise Unfinished(f"The judge did not finish: {why}." if not body.get("sealed") else
                             f"The sealed months were opened, but their test did not finish: {why}." if got.get("opened", True) else
                             f"The sealed months were not opened: {why}.")
        return got

    def _watchable(self, run: Dict, stop: threading.Event, name: str, markets: List[str], tested: str) -> List[str]:
        """The tested markets that the price source of paper has. All of them and not the best: picking those now
        would be choosing after the result."""
        if not _read()["settings"]["to_paper"]:
            return markets
        strategy = spec.get(name)
        if not strategy.data or strategy.data == tested:
            return markets
        return [m for m in markets if auto_draft.bars_of(strategy.data, m, strategy.timeframe, CONFIRM_BARS, stop) >= data.MIN_BARS] or markets[:1]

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
                    all(auto_draft.bars_of(src, m, draft["timeframe"], CONFIRM_BARS, stop) >= data.MIN_BARS for m in draft["markets"]):
                return src
        return a["source"]

    def _cli(self, run: Dict, stop: threading.Event, args: List[str], seconds: float = CLI_SECONDS) -> Dict:
        """One of the app's own commands in a process of its own: low priority, a time limit, no lock held
        here. ``{"rc", "json", "error"}``."""
        env = {"OPENTRADINGAGENTS_HOME": str(state.home()), "OPENTRADINGAGENTS_AGENT": run["agent"]}
        if run.get("model"):
            env["OPENTRADINGAGENTS_MODEL"] = run["model"]
        code = (f"import os, sys; sys.path[0:1] = [{auto_draft.ROOT!r}]\n"
                "from dashboard import auto_draft, cli\nauto_draft.last_in_line()\ncli.main(sys.argv[1:])\n")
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

    def _wait_in_line(self, run: Dict, idea: Dict, markets: List[str], stop: threading.Event) -> Optional[str]:
        """Why this pass does not go to paper yet, when as many ideas as may be are on trial. It keeps its place on record."""
        s = _read()["settings"]
        n = len(on_trial(ideas()))
        if not s["to_paper"] or not s["on"] or stop.is_set() or n < TRIALS_AT_ONCE:
            return None
        place = {"id": run["id"], "name": idea["name"], "markets": markets, "files": run["files"], "adds": adds_to_goal(idea.get("judged")),
                 "agent": run["agent"], "model": run.get("model"), "at": int(time.time())}
        _update(lambda d: d["state"].update(line=[*(d["state"].get("line") or []), place]))
        return f"It passed and waits for its paper trial: {n} ideas are on trial already."

    def _next_in_line(self) -> None:
        """A trial ended or was taken off paper: the idea that adds most to the goal goes next, by the same door as any other."""
        d = _read()
        if not d["settings"]["on"] or not d["settings"]["to_paper"] or not d["state"].get("line"):
            return
        for x in in_line(d["state"]):
            if len(on_trial(ideas())) >= TRIALS_AT_ONCE:
                return
            note = self._paper({"files": x.get("files"), "agent": x.get("agent") or "auto-ideas", "model": x.get("model")}, x["name"], x["markets"],
                               threading.Event()) if (spec.user_dir() / x["name"] / "strategy.md").is_file() else "It passed. Its strategy was removed meanwhile."

            def fn(d: Dict) -> None:
                st = d["state"]
                st["line"] = [y for y in st.get("line") or [] if y["id"] != x["id"]]
                st["started"] = dict([*(st.get("started") or {}).items(), (x["id"], note)][-100:])
            _update(fn)
            if not note:
                self._child("learn", VIEW_SECONDS, {"id": x["id"]})

    def _paper(self, run: Dict, name: str, markets: List[str], stop: threading.Event) -> Optional[str]:
        """Start the markets that passed on paper, by the function of "Try it on paper". Returns why not, if not."""
        s = _read()["settings"]        # as it is now, not as it was when the run began
        if not s["to_paper"]:
            return "It passed. Start it on paper yourself, or switch that on in the settings of Auto ideas."
        if not s["on"] or stop.is_set():
            return f"It passed. {'You stopped it' if s['on'] else 'Auto ideas was turned off'} meanwhile, so it was not started on paper."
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


def _sealed_bars(timeframe: str, cut: int) -> int:
    """How many candles the sealed months hold at most: asked for on top, so the test keeps its length."""
    return int((time.time() * 1000 - cut) // data.timeframe_ms(timeframe)) + 2


def _sealed_word(j: Dict) -> str:
    """What the sealed months said: held, failed or too_few trades to tell."""
    if isinstance(j.get("sealed"), str):
        return j["sealed"]
    return "held" if j["state"] == "candidate" else "failed"


def _date(ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))


def _in_trades(goal: Dict) -> Optional[Dict]:
    """The goal and the room as a number of trades: what the agent may know of the account. No dollars, no name."""
    risk, out = goal.get("risk_usd"), {}
    if not _num(risk) or risk <= 0:
        return None
    if _num(goal.get("left_to_lose")):
        out["trades_it_can_lose_in_a_row"] = round(goal["left_to_lose"] / risk, 1)
    if _num(goal.get("left_to_make")) and goal["left_to_make"] > 0:
        out["goal_in_wins_of_one_risk"] = round(goal["left_to_make"] / risk, 1)
    if isinstance(goal.get("max_open"), int):
        out["trades_open_at_once"] = goal["max_open"]
    return out or None


def model_of(s: Dict) -> str:
    """The model to ask: the one of these settings, else the person's for building, else ("") the agent's own."""
    model = s["model"] or (agent_models.load()["prefs"].get("build") or {}).get("model", "")
    return model if agent_program.is_model_id(model) else ""     # a free label is no model id


def _keep_prompt(run_id: str, prompt: str) -> None:
    """The question as it was sent, for whoever wants to read it. Only the last ones, and never worth a fault."""
    try:
        folder = state.home() / PROMPTS
        folder.mkdir(exist_ok=True)
        (folder / f"{run_id}.txt").write_text(prompt, encoding="utf-8")
        for old in sorted(folder.glob("*.txt"), key=lambda p: p.stat().st_mtime)[:-KEEP_PROMPTS]:
            old.unlink()
    except OSError:
        pass


# ------------------------------------------------------------------ work for a child: never in the dashboard's own process

def prepare(settings: Dict, seed: int, asset: str) -> Dict:
    """Everything before the question: the brief of the account, the kind of idea and how it was picked, the building blocks
    and the lessons. ``{"cut", "goal", "brief", "running", "direction", "why", "from", "fit", "more", "known", "notes"}``, or ``nothing``
    with what would help when nothing fits."""
    s, notes = settings, []     # type: Dict, List[str]
    try:
        cut = int(_part("idea_judge").sealed_from(time.time()))      # nobody to judge it: then nothing is asked either
    except NoPart as e:
        return {"error": str(e), "no_judge": True}
    learn, goal = s["learn_from"], _judged_on(s["account"], notes)
    brief = _try("idea_brief", lambda m: m.build(s["account"]), None, notes)
    if isinstance(brief, dict) and time.time() - (brief.get("markets_at") or 0) > 86_400:      # the venue's open market list, once a day
        brief = _try("idea_brief", lambda m: m.build(s["account"], fresh=True), brief, notes)
    brief = brief if isinstance(brief, dict) and isinstance(brief.get("markets"), list) else None
    # what the person allows, whoever picks
    only = [k for k in s["mine"]["markets"] if k in MARKETS] if s["who"] == "mine" else []
    kinds = [k for k in s["markets"] if not only or k in only] or only
    if brief:
        brief = {**brief, "goal": goal if goal.get("risk_usd") else brief.get("goal"),
                 "markets": [m for m in brief["markets"] if m.get("kind") in kinds], **({} if learn["library"] else {"data": []})}
    running = (brief or {}).get("running") or []
    records = _try("idea_memory", lambda m: m.records(), [], notes)
    records = records if isinstance(records, list) else []
    mine = s["mine"] if s["who"] == "mine" else dict(MINE)

    # the direction. Without the part that picks, it goes round the chosen markets as it always did
    usual = {"family": None, "kind": asset if asset in kinds else kinds[0], "hold": None, "reason": None}
    usual["timeframe"] = auto_draft.ASSETS[usual["kind"]]["timeframe"]
    base, got = _to_improve(s, running, seed), None
    fit = _try("idea_brief", lambda m: m.fit, None, notes) or (lambda direction, brief: {"ok": True, "why": "", "change": None})
    if brief and base and base["kind"] in kinds:
        got = {"direction": {**usual, "kind": base["kind"], "family": base.get("family"), "timeframe": auto_draft.ASSETS[base["kind"]]["timeframe"]},
               "why": f"To make {base['name']} better, which runs already.", "from": s["who"]}
    else:
        base = None
        if brief:
            got = _try("idea_pick", lambda m: m.choose(s["who"], mine, brief, records, fit, seed), None, notes)
    if isinstance(got, dict):
        for x in [x for x in got.get("parked") or [] if isinstance(x, dict) and x.get("direction")][:5]:
            _try("idea_park", lambda m: _call(m.park, x, brief=brief), None, notes)
        if not got.get("direction"):
            return {"notes": notes, "nothing": _nothing_fits(brief, got)}
    got = got if isinstance(got, dict) else {}
    d = got.get("direction") or usual
    if d.get("kind") not in kinds or d.get("timeframe") not in auto_draft.TIMEFRAMES.get(d.get("kind"), ()):
        d = {**usual, **{k: d.get(k) for k in ("family", "hold", "reason")}}
    d = {**{k: d.get(k) for k in ("family", "kind", "hold", "reason", "timeframe")}, **({"markets": d["markets"]} if d.get("markets") else {})}
    why = auto_draft.sentences(got.get("why"), 700) or "The next of the markets you chose."

    # the building blocks, the lessons and all else the question holds
    cards = lessons = []
    if learn["library"]:
        cards = _try("idea_pick", lambda m: _call(m.cards, d, mine, records, seed, brief=brief), [], notes)
    if learn["lessons"]:
        lessons = _try("idea_memory", lambda m: m.for_prompt(d, 8, learn_from=learn), [], notes)
    cards = _usable([c for c in cards or [] if isinstance(c, dict) and c.get("id")], d["timeframe"])[:16]
    lessons = [x if isinstance(x, dict) else {"text": x} for x in lessons or []][:8]
    names = set(d.get("markets") or [])
    here = [m for m in (brief or {}).get("markets") or [] if m.get("kind") == d["kind"] and d["timeframe"] in (m.get("timeframes") or [])
            and (not names or m.get("symbol") in names)]
    symbols = [str(m["symbol"]) for m in here if re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,19}", str(m.get("symbol")))]
    have = _data_here(brief or {}, auto_draft.ASSETS[d["kind"]]["source"])
    # only what the cards of this direction use: what its reason needs first, then the data beside it
    inputs = [n for kind in ("reason", "data") for c in cards if c.get("kind") == kind for n in [*(c.get("needs") or []), c.get("id")] if n in have]
    known = auto_draft.known() if learn["strategies"] else []
    more = {"timeframe": d["timeframe"], "side": s["side"], **({"blocks_max": s["blocks_max"]} if cards else {}),
            **({"markets": symbols[:60], "test_markets": min(s["test_markets"], len(symbols)),
                "costs": {m["symbol"]: m["cost_pct"] for m in here[:60] if _num(m.get("cost_pct"))}} if symbols else {}),
            "direction": d if d.get("family") else None, "why": why if d.get("family") else None, "cards": cards, "lessons": lessons,
            "account": _in_trades(goal), "running": running if learn["strategies"] else [], "words": mine["text"],
            "inputs": list(dict.fromkeys(inputs))[:3],
            "improve": {"name": base["name"], "says": next((k["says"] for k in known if k["name"] == base["name"]), "")} if base else None}
    venue = ((brief or {}).get("venue") or {}).get("name")
    return {"cut": cut, "venue": venue if venue in costs.venues() else None, "goal": goal, "brief": brief, "running": running, "direction": d, "why": why, "from": got.get("from") or s["who"],
            "fit": _try("idea_brief", lambda m: m.fit(d, brief), None, notes) if brief and d.get("family") else None,
            "more": more, "known": known, "improve": base, "notes": notes}


def _usable(cards: List[Dict], timeframe: str) -> List[Dict]:
    """Without the tools that work on other candle sizes only (``timeframes`` in library/facts.json)."""
    from . import library
    try:
        facts = json.loads((library.DIR / "facts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        facts = {}
    return [c for c in cards if c.get("kind") != "tool" or timeframe in ((facts.get(c["id"]) or {}).get("timeframes") or [timeframe])]


def _data_here(brief: Dict, source: str) -> set:
    """The data beside price a test on ``source`` really has: with history on that price source."""
    from . import inputs
    by = brief.get("data_by_source")
    there = set(by.get(source) or []) if isinstance(by, dict) else set(brief.get("data") or [])
    return {n for n in brief.get("data") or [] if n in inputs.NAMES and n in there}


def _to_improve(s: Dict, running: List[Dict], seed: int) -> Optional[Dict]:
    """The strategy to make better this time, or None for a new idea."""
    rng = random.Random(seed)
    if s["mix"] == "new" or s["mix"] == "mix" and rng.random() >= IMPROVE_SHARE:
        return None
    there = [r for r in running if isinstance(r, dict) and r.get("name") and r.get("kind") in MARKETS]
    return dict(rng.choice(sorted(there, key=lambda r: r["name"]))) if there else None


def _nothing_fits(brief: Optional[Dict], got: Dict) -> Dict:
    """What to say when no kind of idea fits: the cheapest change, in words. ``says`` goes on after "Nothing fits
    this account now", which the page and the command line say first."""
    no = [x for x in got.get("parked") or [] if isinstance(x, dict)]
    told = _try("idea_brief", lambda m: m.nothing_fits(brief, [x["direction"] for x in no if x.get("direction")] or None))
    text = auto_draft.plain(told or got.get("why") or "Change your goal, your size, the venue or the data.", 400)
    text = re.sub(r"^Nothing fits (?:this|your) account now[;,:.]?\s*", "", text) or text
    return {"says": text[:1].upper() + text[1:], "change": next((auto_draft.plain(x["change"], 300) for x in no if x.get("change")), None),
            "parked": len(no)}


def _remember(idea: Dict, state_: str, problems: List[str]) -> None:
    """How one idea ended, for the memory."""
    if not idea.get("direction"):
        return
    event = {"idea": idea["id"], "strategy": idea.get("name") if idea["result"] != "unfinished" else None, "source": "auto",
             "at": idea["at"], "state": state_, **{k: idea.get(k) for k in ("cause", "judged", "sealed", "direction")},
             "markets": [m.get("market") for m in idea.get("markets") or []], "cards": [c.get("id") for c in idea.get("cards") or []],
             **({"parked": {"why": idea["reason"], "change": idea.get("change")}} if state_ == "parked" else {})}
    _try("idea_memory", lambda m: m.record({k: v for k, v in event.items() if v is not None}), None, problems)


def _catch_up(rows: List[Dict], problems: List[str]) -> None:
    """What should follow from ideas on the list and does not yet: a trial for one that is on paper, and a place among the
    parked ones for one that did not fit. Twice changes nothing."""
    try:
        paper = {(d.get("strategy"), d.get("symbol")) for d in deployments.load() if d.get("mode") == "paper"}
    except Exception:  # noqa: BLE001
        paper = set()
    parked: Optional[set] = None
    for r in rows:
        name, st, markets = r.get("name"), _state_of(r), [m.get("market") for m in r.get("markets") or []]
        if st in ("candidate", "trial") and r.get("judged"):
            on = [m for m in markets if (name, m) in paper]
            if on and not (_try("idea_trial", lambda m: m.status(name)) or {}).get("state"):
                _try("idea_trial", lambda m: m.start(name, on, r["judged"]), None, problems)
        elif st == "parked":
            if parked is None:
                parked = {x.get("name") for x in _try("idea_park", lambda m: _call(m.parked, state_=None), []) or []}
            if name not in parked:
                item = {**{k: r.get(k) for k in ("id", "number", "name", "text", "direction", "cause", "change", "judged", "source", "timeframe")},
                        "why": r["reason"], "markets": markets}
                brief = _try("idea_brief", lambda b: b.build(_read()["settings"]["account"]))
                _try("idea_park", lambda m: _call(m.park, item, brief=brief), None, problems)


def after_run(idea_id: str) -> Dict:
    """**learn**: what follows from the idea that just ended, and a new view for the pages. ``{"problems"}``."""
    problems: List[str] = []
    row = next((r for r in reversed(ideas()) if r["id"] == idea_id), None)
    if row:
        _catch_up([row], problems)
        trial = (_try("idea_trial", lambda m: m.status(row["name"])) or {}).get("state") if row.get("name") and row["result"] == "pass" else None
        _remember(row, "trial" if trial == "trial" else _state_of(row), problems)
        d = row.get("direction") or {}
        brief = _try("idea_brief", lambda m: m.build(_read()["settings"]["account"]), None, problems) if row.get("source") else None
        if brief:       # its candles are on this computer now, so asking how far back they go costs little
            unknown = {m["symbol"] for m in brief.get("markets") or [] if m.get("history_days") is None}
            here = [m.get("market") for m in row.get("markets") or [] if m.get("market") in unknown][:8]
            _try("idea_brief", lambda m: here and m.measure_history(brief, here, row["timeframe"], d.get("hold") or "days"), None, problems)
    make_view()
    return {"problems": problems}


def test_one(name: str, markets: List[str], source: str, timeframe: str, bars: Optional[int] = None,
             connection: Optional[str] = None) -> Dict:
    """The judge's word on any strategy, for the command line: the first test only, the sealed months stay shut."""
    try:
        cut = int(_part("idea_judge").sealed_from(time.time()))
    except NoPart as e:
        raise ValueError(str(e)) from None
    notes: List[str] = []
    goal = _judged_on(connection or _read()["settings"]["account"], notes)
    brief = _try("idea_brief", lambda m: m.build(goal.get("connection")), {}, notes) or {}
    running = [r for r in brief.get("running") or [] if r.get("name") != name]
    bars = bars or {"1d": 2500}.get(timeframe, 5000)
    with _turn(wait=False) as mine:
        if not mine:
            raise Busy("Auto ideas is testing something now, and only one test runs at a time. Try again in a few minutes.")
        got = auto_draft.part("test", {"name": name, "markets": markets, "source": source, "timeframe": timeframe, "cut": cut, "goal": goal,
                                       "bars": bars + _sealed_bars(timeframe, cut), "running": running}, None, PART_SECONDS)
    j = got.get("judged")
    if not isinstance(j, dict):
        raise ValueError(f"The judge did not finish: {got.get('error') or 'no result'}.")
    good = j.get("state") == "candidate"
    return {"strategy": name, "markets": markets, "judged": j, "goal": goal, "sealed_from": _date(cut), "notes": notes,
            "says": ("It would pass the first test. That is no proof: the newest six months stay sealed, and only paper can show that "
                     "it works." if good else because(j.get("cause"), j)) + " This counts as a try."}


def house_work() -> Dict:
    """The hourly housekeeping: trials move on, ideas that went to paper later get their trial, parked ideas are looked at again,
    the memory reads the other parts, and the pages get a new view. ``{"trials", "back", "problems"}``. One after another. It starts and
    stops nothing that trades, and nothing on paper."""
    problems: List[str] = []
    s = _read()["settings"]
    _catch_up(ideas()[-200:], problems)
    moved = _try("idea_trial", lambda m: m.tick(), [], problems) or []
    for x in moved:
        state.journal("auto_idea_trial", source="auto-ideas", strategy=x.get("strategy"), state=x.get("to"),
                      says=auto_draft.plain(x.get("says"), 300))
    brief = _try("idea_brief", lambda m: m.build(s["account"]), None, problems)
    back = (_try("idea_park", lambda m: m.recheck(brief), [], problems) or []) if brief else []
    _try("idea_memory", lambda m: _call(m.gather, learn_from=s["learn_from"]), None, problems)
    _try("idea_park", lambda m: m.replay(), None, problems)
    make_view()
    return {"trials": moved, "back": [b.get("name") or b.get("id") for b in back if isinstance(b, dict)], "problems": problems}


def _plans() -> List[Dict]:
    from . import testplan
    return testplan.read()


_PRICES_BUSY = re.compile(r"rate.?limit|\b429\b|too many requests", re.I)


def _price_trouble(error: str) -> Optional[str]:
    """"prices" when the price source is busy or cannot be reached, so the next idea would end the same way."""
    return "prices" if _PRICES_BUSY.search(error) or re.search(r"urlopen|timed out|http error 5\d\d", error, re.I) else None


def _no_result(error: str, source: str) -> str:
    """Why there is no result, in plain words."""
    e = error.lower()
    if _PRICES_BUSY.search(e):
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


#: Which cause a missed rule of the app stands for, when the judge had nothing against the idea.
_CAUSE_OF = {"trades": "too_few_trades", "max_drawdown_pct": "drop_too_big"}


def _dollar(r: Any) -> str:
    """R in words a beginner reads: what comes back for each $1 risked."""
    return f"{'+' if r >= 0 else '-'}${abs(r):.2f}" if _num(r) else "nothing to measure"


def because(cause: Optional[str], j: Dict) -> str:
    """The main cause as one sentence, with its number."""
    gross, net, cost = j.get("gross_r"), j.get("avg_r"), j.get("cost_r")
    n = j.get("independent_trades") if _num(j.get("independent_trades")) else j.get("trades")
    return {
        "no_edge": f"It shows no edge beyond luck: {_dollar(net)} for each $1 risked after costs." if _num(net) and net > 0 else f"It has no edge: {_dollar(gross if _num(gross) else net)} for each $1 risked before costs"
                   + (f", {_dollar(net)} after." if _num(gross) and _num(net) else "."),
        "costs": f"Costs ate it: {_dollar(gross)} for each $1 risked before costs, {_dollar(net)} after."
                 + (f" They take ${cost:.2f} each time." if _num(cost) else ""),
        "too_few_trades": f"Too few trades to tell: {n:g} that count on their own." if _num(n) else "Too few trades to tell.",
        "one_market": "Only one market made the money. Without it nothing is left.",
        "drop_too_big": "It would lose your room too often"
                        + (f": its worst drop was ${j['drop_usd']:.2f} at your size." if _num(j.get("drop_usd")) else "."),
        "sealed_failed": f"It passed the first test but not the newest six months: {_dollar(net)} for each $1 risked.",
        "duplicate": "It is the same bet as one that is there.",
        "does_not_fit": "It does not bring your goal closer than what runs already.",
    }.get(str(cause), "It did not pass the judge.")


def verdict(app: Dict, judged: Dict) -> Dict:
    """Both must say yes: the app's own pass rules with the bar (``judge``), and the judge of Auto ideas. One main
    cause and one sentence: the judge's when it has one, since it knows why; else the first rule missed."""
    if judged["state"] == "parked":
        return {"state": "parked", "cause": judged.get("cause") or "does_not_fit", "change": judged.get("change"), "reason": because(judged.get("cause"), judged)}
    if judged["state"] != "candidate":
        cause = judged.get("cause") or "no_edge"
        return {"state": "dropped", "cause": cause, "reason": because(cause, judged)}
    if app["result"] == "pass":
        return {"state": "candidate", "cause": None, "reason": app["reason"]}
    missed = next((m["key"] for m in app["measures"] if not m["ok"]), None)
    return {"state": "dropped", "cause": _CAUSE_OF.get(str(missed), "no_edge"), "reason": app["reason"]}


def _by_market(run: Dict, app: Dict, judged: Dict) -> List[Dict]:
    """One row for each tested market. For the page only: no single market decides."""
    each = (run.get("pooled") or {}).get("per_symbol")
    if not each:
        return [{k: app[k] for k in ("market", "result", "reason")}]
    return [{"market": r["symbol"], "result": "pass" if (r.get("net_pnl") or 0) > 0 else "fail",
             "reason": f"{r.get('return_pct') or 0:+g}% in {r.get('trades') or 0} trades after costs"} for r in each]


def what_it_taught(idea: Dict) -> str:
    """What one idea added to what is known, in one or two sentences. A test never says what works."""
    j, cause = idea.get("judged") or {}, idea.get("cause")
    if idea["state"] == "unfinished":
        return "Nothing about the market: it had no result."
    if cause == "duplicate":
        return "This bet is there already. The next question asks for another one."
    cost = f" Costs take ${j['cost_r']:.2f} of each $1 risked on a trade like this." if _num(j.get("cost_r")) else ""
    family = str((idea.get("direction") or {}).get("family") or "").replace("_", " ")
    kind = f"{family} ideas on {idea.get('asset')}" if family else f"ideas on {idea.get('asset')}"
    if idea["state"] == "parked":
        return f"Good in the test, not for this account now. It is kept, and looked at again when something changes.{cost}"
    if idea["state"] == "dropped":
        first = {"costs": "costs were too high for what it made", "too_few_trades": "it traded too rarely to tell",
                 "one_market": "it lived from one market", "drop_too_big": "its drop was too big for the room",
                 "sealed_failed": "it did not hold up on prices it had not seen", "does_not_fit": "it added nothing to what runs"}.get(
                     str(cause), "there was no edge")
        return f"One more note on {kind}: {first}.{cost}"
    return f"It passed the test and six months it had not seen. Only paper can show that it works.{cost}"
