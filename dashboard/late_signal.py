"""What to do with an entry signal the app missed while it was off, found at start while still valid.

"Missed" is read from disk: the candle of the signal closed while the running app was not awake
(``RUN_FILE``: its process id, its start, and a beat every BEAT_SECONDS; a gap longer than GAP_SECONDS,
a laptop asleep, counts as away). A slow price source that brings a signal late while the app is awake
has its candle close inside an awake stretch, so that signal is never one, however late it arrives. Past
``delay_limit`` it is "delayed" instead: skipped (``awake_age``, ``Trader._skip_delayed``), with no choice.
Only a missed signal that is also older than ``execution.entry_retry_cutoff`` of a candle is "late"; a
younger one is entered as normal.

Three choices (``CHOICES``), for a strategy on Auto only (one on Ask is always asked, as before):

* ``enter``, the default and what happened before this setting: the full entry path, re-priced. A
  price that ran too far either way since the signal is refused there, as for any entry.
* ``ask``: it waits in the approvals with its age and the price then and now.
* ``skip``: journalled in plain words, nothing sent.

Never an exit or a stop, and it never overrides a limit, the kill switch, a pause or the switch-off
rule: enter and ask go through every one of them. Looser (toward enter) is the user's own choice, made
on the dashboard page; stricter may come from anywhere (your agent, after the user's yes).
"""
import json
import os
import time
from typing import Dict, Optional

from . import state

FILE = "late_signal.json"
RUN_FILE = "live_run.json"
CHOICES = ("enter", "ask", "skip")
DEFAULT = "enter"
RANK = {"enter": 0, "ask": 1, "skip": 2}   # higher is stricter
PAGE_ONLY = "that is the user's own choice, on the dashboard page (Your profile)"
SAYS = {"enter": "A late signal missed while the app was off or asleep is entered, re-priced, with the usual checks.",
        "ask": "A late signal missed while the app was off or asleep waits for your approval.",
        "skip": "A late signal missed while the app was off or asleep is skipped and noted."}


def load() -> Dict:
    """The choice in force: ``{"choice", "is_default", "set_by", "set_at", "problem"}``. Never raises:
    a file that cannot be read gives ``ask`` (nothing is sent without you) and says so."""
    p = state.home() / FILE
    base = {"choice": DEFAULT, "is_default": True, "set_by": None, "set_at": None, "problem": None}
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text())
        choice = raw.get("choice") if isinstance(raw, dict) else None
        if choice not in CHOICES:
            raise ValueError(f"unknown choice {choice!r}")
    except Exception as e:  # noqa: BLE001
        return {**base, "choice": "ask", "is_default": False,
                "problem": f"{FILE} could not be read ({e}), so late signals are asked; choose again on the page"}
    return {"choice": choice, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def status(loaded: Optional[Dict] = None) -> Dict:
    ld = loaded or load()
    says = SAYS[ld["choice"]] + (" This is the default, not chosen by you yet." if ld["is_default"] else "")
    return {**ld, "says": says, "choices": list(CHOICES), "default": DEFAULT,
            "chosen_by_you": (not ld["is_default"]) and ld.get("set_by") == "dashboard",
            "applies_to": ("New entries on Auto whose candle closed while the app was off or asleep and that are "
                           "older than the retry cut-off. Never an exit or a stop; limits, pauses, the kill "
                           "switch and the switch-off rule still apply.")}


def loosening_reason(choice: str, old: Optional[Dict] = None) -> Optional[str]:
    """Why only the user's page may save ``choice`` now, or None: it is not looser than what is in
    force (``old``, read now when not given)."""
    old = old or load()
    if old["problem"]:
        return ("the late signal setting in force cannot be read, so a stricter one cannot be told from a "
                f"looser one; {PAGE_ONLY}")
    if choice in RANK and RANK[choice] < RANK[old["choice"]]:
        return f"moving late signals from {old['choice']} to {choice} loosens it; {PAGE_ONLY}"
    return None


def set_choice(choice: str, source: str, page: bool = False, model: Optional[str] = None) -> Dict:
    """Save ``choice``. Without the page (an agent, a program) it may only get stricter. Raises
    ValueError and writes nothing on a refusal. Read, judged and written as one step, so a stricter
    choice saved at the same moment is never put back; trading never waits for it (``load`` takes no
    lock). Journalled as ``late_signal_set``."""
    if choice not in CHOICES:
        raise ValueError(f"choose one of: {', '.join(CHOICES)}")
    with state.exclusive(FILE):
        old = load()
        why = None if page else loosening_reason(choice, old)
        if why:
            raise ValueError(why)
        state.write_json(FILE, {"choice": choice, "set_by": source, "set_at": int(time.time())})
        state.journal("late_signal_set", old=old["choice"], new=choice, says=SAYS[choice],
                      source=source, **({"model": model} if model else {}))
    return status()


# ------------------------------------------------------------------ the live run

#: How often the running app writes that it is awake, and the gap that counts as away: a laptop that
#: slept with the app open did not watch its candles, which is the same to you as the app being off.
BEAT_SECONDS = 20.0
GAP_SECONDS = 90.0


def mark_run(now: Optional[float] = None) -> Dict:
    """Write when this live run started, with this process id (the dashboard, as it starts). The
    caller guards it: a full disk must never stop the app from starting."""
    now = time.time() if now is None else now
    rec = {"started_at": now, "awake_since": now, "beat_at": now, "pid": os.getpid(),
           "unslept_since": now, "mono": time.monotonic()}
    state.write_json(RUN_FILE, rec)
    return rec


def beat(now: Optional[float] = None) -> Dict:
    """The running app is awake now. After a gap longer than GAP_SECONDS (asleep, or stalled) it has
    been awake only since now. When the clock went back, a gap cannot be told, so the run counts as
    awake since its start. A second dashboard on the same home that wrote its own mark: this one takes
    it back as awake only from now (the safe side; two dashboards on one home are not otherwise
    covered, and each then makes the other's older signals count as missed)."""
    now = time.time() if now is None else now
    try:
        run = state.read_json(RUN_FILE, {})
    except Exception:  # noqa: BLE001 - unreadable: start the mark again from now
        run = None
    if not isinstance(run, dict) or run.get("pid") != os.getpid():
        run = {"started_at": now, "awake_since": now, "beat_at": now, "pid": os.getpid(), "unslept_since": now}
    else:
        if _slept(run, now):
            run["unslept_since"] = now
        last = float(run.get("beat_at") or 0)
        if now < last:   # the clock went back
            run["awake_since"] = min(float(run.get("awake_since") or now), float(run.get("started_at") or now), now)
        elif now - last > GAP_SECONDS:
            run["awake_since"] = now
        run["beat_at"] = now
    run["mono"] = time.monotonic()
    state.write_json(RUN_FILE, run)
    return run


def missed_while_off(signal_time: float, now: Optional[float] = None) -> bool:
    """Whether a signal whose candle closed at ``signal_time`` was missed while the app was off or
    asleep: this process is the live run on record, and the candle closed before it was last awake
    without a gap (``awake_since``), or after its last beat when no beat came for GAP_SECONDS (it
    is just waking now, whenever the candle closed). A poll that comes late while the app is awake
    is never one."""
    now = time.time() if now is None else now
    try:
        run = state.read_json(RUN_FILE, {})
    except Exception:  # noqa: BLE001 - an unknown start is not called missed: the path before this runs
        return False
    if not isinstance(run, dict) or run.get("pid") != os.getpid():
        return False
    try:
        t = float(signal_time)
        awake = float(run.get("awake_since", run["started_at"]))
        last = float(run.get("beat_at", run["started_at"]))
    except (KeyError, TypeError, ValueError):
        return False
    return t < min(awake, now) or now - last > GAP_SECONDS


# ------------------------------------------------------------------ a signal that is delayed

#: A new entry handled later than this after its candle closed is old, in seconds: never under the first
#: (a price source that is polled brings the candle some seconds to about 90 s after its close, and one
#: failed read adds a wait of 60 s), never over the second, and a tenth of the candle in between.
DELAYED_AFTER = (120.0, 300.0)


def delay_limit(candle_seconds: float) -> float:
    """How long after its candle closed a signal may still open a trade while the app is awake."""
    least, most = DELAYED_AFTER
    return max(least, min(most, candle_seconds / 10.0))


def _slept(run: Dict, now: float) -> bool:
    """Whether the computer slept, or its clock was set, since the last beat. An app that was only busy
    did not: the time awake went on (``time.monotonic``, which stands still in a sleep, but not on Windows,
    where any gap counts as a sleep)."""
    gone = now - float(run.get("beat_at") or 0)
    worked = time.monotonic() - float(run["mono"]) if run.get("mono") and os.name != "nt" else 0.0
    return gone < 0 or gone - worked > GAP_SECONDS


def awake_age(signal_time: float, now: Optional[float] = None) -> Optional[float]:
    """Seconds since the candle closed at ``signal_time``, or None when this run was not awake all that
    time (off, asleep, or the clock was set): such a signal is never delayed, ``missed_while_off`` and
    the choice above decide. Unlike there, a gap in the beats while the computer was awake is no sleep."""
    now = time.time() if now is None else now
    try:
        run = state.read_json(RUN_FILE, {})
        if run.get("pid") != os.getpid() or signal_time < float(run["unslept_since"]) or _slept(run, now):
            return None
    except Exception:  # noqa: BLE001 - not known: as before this rule
        return None
    return now - signal_time
