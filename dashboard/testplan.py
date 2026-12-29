"""The test plan: what will be tested, written down and locked before the first result.

An agent can try many ideas fast, change the rules after seeing a number and report only the
winner. A plan makes that visible. It holds the idea, why it should make money, what would prove
it wrong, the markets, history, price source, costs, exits, pass rules, the part of the history
held back and every setting that will be tried. ``lock`` writes it once, dated, with a hash of its
own text; the journal keeps the hash too. A plan is never edited: a change is a new plan, linked to
the one before, and both stay on record.

What a backtest says against it (``check``), saved with the run:

* ``planned``: it matches a plan locked before any result of this search was on record.
* ``changed``: it differs from the plan, or its plan was locked, after a result was on record.
* ``outside``: it differs from the plan, and no result was on record yet.
* ``none``: there is no plan.

THE COUNT. ``tally`` is the count the deflated Sharpe uses (``cli._trial_inputs``), with the
identity of ``variants.py``: one version of the rules on one market is one try. Beside the saved
runs it counts what else is on record: a run made with ``--no-record``, a saved run that is no
longer in the file (the journal names it), and every try a plan registered, run or not, because
picking the best of twelve is picking from twelve from the start.

ONE SEARCH is the strategy, any other name with the same version or the same code, and every plan
linked to them. A copy under a new name does not start clean.

THE SETTING (``test_plan.json``): ``off`` (the default) asks for nothing, ``advice`` warns,
``required`` lets a run pass only as planned. An agent may make it stricter. Making it looser, and
saying yes to a test added after a result, are the user's steps, on the dashboard page.

WHAT IT CANNOT DO. It stops nobody from deleting files, from locking a new plan for the same idea,
or from testing in a script outside the app. It makes the first two visible; the last it cannot see.
Whoever can edit the files here can edit the plan and the journal together.
"""
import hashlib
import itertools
import json
import secrets as pysecrets
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import fingerprint, state, variants

FILE = "test_plans.jsonl"
SETTING_FILE = "test_plan.json"
MODES = ("off", "advice", "required")
RULE = "test_plan"             # its name in a run's ``missed``
RULE_SAYS = "You ask for a test plan locked before the first result, and this run was not as planned."
MAX_TRIES = 500
MAX_TEXT = 600
SAVED_WITHIN = 300             # a run and its journal row are written together, seconds apart
PAGE_ONLY = "that is the user's own step, on the dashboard page (Your profile)"
OUTSIDE_APP = "Only what runs through the app is counted. A test in a script outside it is not seen."
WORDS = {"planned": "as planned", "changed": "changed after seeing results", "outside": "outside the plan",
         "none": "no plan"}


def _plain(text: Any) -> str:
    s = " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())
    return s if len(s) <= MAX_TEXT else s[:MAX_TEXT - 3].rstrip() + "..."


def tries_word(n: int) -> str:
    return f"{n} {'try' if n == 1 else 'tries'}"


def _day(at: Optional[int]) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(at or 0))


# ------------------------------------------------------------------ the setting

SAYS = {"off": "Off: a plan is optional. A run without one passes or fails on your pass rules alone.",
        "advice": "Advice: a run without a plan, or not as planned, gets a warning. Nothing is held.",
        "required": "Required: a run passes only as planned. A test added after a result needs your yes."}


def setting() -> Dict:
    """The setting in force. Never raises: a file that cannot be read counts as ``required``."""
    out = {"mode": "off", "chosen": False, "problem": None}
    if (state.home() / SETTING_FILE).exists():
        try:
            mode = state.read_json(SETTING_FILE, {})["mode"]
            if mode not in MODES:
                raise ValueError(f"mode is {mode!r}")
            out.update(mode=mode, chosen=True)
        except Exception:  # noqa: BLE001 - a bad file falls back to the strict side
            out.update(mode="required", problem=f"{SETTING_FILE} could not be read, so a plan counts as required. "
                                                f"Choose again on the dashboard page (Your profile)")
    return {**out, "says": SAYS[out["mode"]], "honest": OUTSIDE_APP}


def set_mode(mode: Any, source: str, page: bool = False) -> Dict:
    """Only ``page`` (the user on the dashboard) may make it looser. Read, judged and written as one
    step, so a stricter mode saved at the same moment is never put back; ``setting`` takes no lock."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    with state.exclusive(SETTING_FILE):
        old = setting()["mode"]
        if not page and MODES.index(mode) < MODES.index(old):
            raise ValueError(f"moving the test plan from {old} to {mode} makes it looser; {PAGE_ONLY}")
        state.write_json(SETTING_FILE, {"mode": mode, "set_at": int(time.time())})
        state.journal("test_plan_setting", old=old, new=mode, source=source)
    return setting()


# ------------------------------------------------------------------ what the journal remembers

def trace() -> Dict[str, List[Dict]]:
    """The journal rows this module reads. A torn line is skipped."""
    out: Dict[str, List[Dict]] = {"saved": [], "unsaved": [], "locked": [], "answers": []}
    p = state.home() / "journal.jsonl"
    if not p.exists():
        return out
    with open(p, "rb") as f:
        for line in f:
            if b'"backtest"' not in line and b'"test_' not in line:
                continue
            try:
                e = json.loads(line)
            except (ValueError, RecursionError):
                continue
            ev = e.get("event")
            # a row from before the version was kept in it cannot say which try it was
            if ev == "backtest" and e.get("run") is not None and e.get("fingerprint"):
                out["saved"].append({**e, "symbols": e.get("symbols") or [e.get("symbol")]})
            elif ev == "test_not_saved" and isinstance(e.get("try"), dict):
                out["unsaved"].append(e["try"])
            elif ev == "test_plan_locked":
                out["locked"].append(e)
            elif ev == "test_plan_answer":
                out["answers"].append(e)
    return out


def code_id(s: Any) -> Optional[str]:
    """The code alone, without its settings: the same in a copy with another name and number."""
    files = fingerprint.code_files(s.path)
    if "signal.py" not in files:
        return None
    return hashlib.sha256(b"\0".join(n.encode() + b"\0" + b for n, b in files.items())).hexdigest()[:12]


def _missing_runs(runs: Sequence[Dict], saved_rows: Sequence[Dict]) -> List[Dict]:
    """Backtests the journal says were saved that are no longer in the run history."""
    have: Dict[Tuple, List[int]] = {}
    for r in runs:
        have.setdefault((r.get("strategy"), r.get("n")), []).append(r.get("started_at") or 0)
    return [e for e in saved_rows if not any(abs((e.get("at") or 0) - t) <= SAVED_WITHIN
                                             for t in have.get((e.get("strategy"), e["run"]), []))]


# ------------------------------------------------------------------ the plans on record

def digest(plan: Dict) -> str:
    body = {k: v for k, v in plan.items() if k not in ("hash", "problem", "answer")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read(tr: Optional[Dict] = None) -> List[Dict]:
    """Every plan, oldest first, each with ``problem`` (None while it is as it was locked) and the
    user's ``answer`` from the journal. A plan taken out of the file is still listed, from its
    journal row."""
    tr = trace() if tr is None else tr
    p, plans = state.home() / FILE, []
    for line in (p.read_text(encoding="utf-8", errors="replace").splitlines() if p.exists() else []):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("terms"), dict):
            plans.append(r)
    locked = {e.get("plan"): e for e in tr["locked"]}
    for plan in plans:
        e = locked.pop(plan.get("id"), None)
        plan["problem"] = ("the plan was changed after it was locked"
                           if digest(plan) != plan.get("hash") or (e and e.get("hash") != plan["hash"]) else
                           "the journal has no record of this plan being locked" if e is None else None)
        if plan["problem"]:   # never trust the shape of a plan somebody changed: only count it
            keys = plan.get("keys")
            plan["keys"] = [k for k in keys if isinstance(k, str)] if isinstance(keys, list) else []
            plan["planned"] = max(len(plan["keys"]), (e or {}).get("planned") or 0)
        mine = [a for a in tr["answers"] if a.get("plan") == plan.get("id") and a.get("hash") == plan.get("hash")]
        plan["answer"] = mine[-1].get("choice") if mine else None
    for pid, e in locked.items():
        plans.append({"id": pid, "at": e.get("at"), "strategy": e.get("strategy"), "terms": None, "keys": [],
                      "planned": e.get("planned") or 0, "seen": e.get("seen") or 0, "after": e.get("after"),
                      "answer": None, "problem": "the plan was taken out of the file after it was locked"})
    return sorted(plans, key=lambda x: x.get("at") or 0)


# ------------------------------------------------------------------ counting

def tally(runs: Sequence[Dict], this: Optional[Dict] = None, tr: Optional[Dict] = None,
          plans: Optional[Sequence[Dict]] = None, name: Optional[str] = None) -> Dict:
    """Every try on record, ``this`` run included, over all strategies. With ``name``, ``search`` is
    the same count for that strategy's own search, and ``before`` how many tries had a result."""
    tr = trace() if tr is None else tr
    plans = read(tr) if plans is None else plans
    gone = _missing_runs(runs, tr["saved"])
    parts = [("saved", list(runs)), ("not_saved", tr["unsaved"]), ("gone", gone), ("this", [this] if this else [])]
    every = [r for _, rs in parts for r in rs]
    ident = variants.version_resolver(every)

    def count(keep) -> Dict:
        seen: set = set()
        out: Dict[str, int] = {}
        for word, rs in parts:
            new = {variants.variant_key(r, ident) for r in rs if keep(r)} - seen
            out[word], seen = len(new), seen | new
        ours = [p for p in plans if keep(p)]
        planned = len({k for p in ours for k in p["keys"]} - seen) + sum(max(0, p["planned"] - len(p["keys"]))
                                                                         for p in ours)
        return {**out, "planned": planned, "before": len(seen) - out["this"], "trials": len(seen) + planned}

    out = {**count(lambda r: True), "strategies": len({r.get("strategy") for r in every} - {None})}
    if name is not None:
        names = _search(name, every, plans)
        out["search"] = {**count(lambda r: r.get("strategy") in names), "names": sorted(names),
                         "gone_runs": sum(1 for r in gone if r.get("strategy") in names)}
    return out


def _search(name: str, rows: Sequence[Dict], plans: Sequence[Dict]) -> set:
    names, by_id = {name}, {p.get("id"): p for p in plans}
    everyone = [*rows, *plans]
    while True:
        size = len(names)
        same = {(k, r.get(k)) for r in everyone if r.get("strategy") in names for k in ("code", "fingerprint") if r.get(k)}
        names |= {r["strategy"] for r in everyone if r.get("strategy")
                  and any((k, r.get(k)) in same for k in ("code", "fingerprint"))}
        for p in plans:
            pair = {p.get("strategy"), (by_id.get(p.get("after")) or {}).get("strategy")} - {None}
            if pair & names:
                names |= pair
        if len(names) == size:
            return names


def tally_says(t: Dict) -> str:
    """Where a count came from, naming only the parts that are not zero."""
    n = t["saved"] + t["this"]
    return ", ".join([f"{n} saved"] + [w for k, w in ((t["not_saved"], f"{t['not_saved']} run without saving"),
                                                      (t["gone"], f"{t['gone']} whose saved run is gone"),
                                                      (t["planned"], f"{t['planned']} planned and not run yet")) if k])


# ------------------------------------------------------------------ locking a plan

def market_word(symbols: Sequence[str]) -> str:
    return ", ".join(symbols)


def _grid(s: Any, tries: Dict[str, List]) -> List[Dict]:
    unknown = [k for k in tries if k not in (s.params or {})]
    if unknown:
        raise ValueError(f"{', '.join(unknown)} is not in the strategy's params, so it cannot be tried")
    if any(not v for v in tries.values()):
        raise ValueError("give at least one value for each setting, e.g. --try fast=10,12,14")
    names = sorted(tries)
    return [dict(zip(names, combo)) for combo in itertools.product(*(tries[k] for k in names))]


def lock(s: Any, terms: Dict, tries: Dict[str, List], flags: Dict, why: str = "", idea: str = "",
         wrong_if: str = "", change: str = "") -> Dict:
    """Write one plan. ``terms`` is what a run is compared with (``differences``), ``flags`` what
    ``backtest --plan`` runs with. Raises ValueError with the next step."""
    fp = fingerprint.of(s)
    if not fp:
        raise ValueError(f"{s.name} has no signal.py yet: the plan locks the exact rules, so write them first")
    idea, why, change = _plain(idea or s.description), _plain(why), _plain(change)
    wrong_if = _plain(wrong_if or (s.case_against or {}).get("wrong_if"))
    for text, ask in ((idea, "the idea in one or two sentences with --idea"),
                      (why, "why it should make money with --why"),
                      (wrong_if, "what would prove it wrong, with a number, with --wrong-if")):
        if len(text) < 5:
            raise ValueError(f"say {ask}")
    combos = _grid(s, tries)
    if len(combos) * len(terms["markets"]) > MAX_TRIES:
        raise ValueError(f"that is {len(combos) * len(terms['markets'])} tries; a plan holds at most {MAX_TRIES}. "
                         f"Fewer settings make a stronger result")
    terms = json.loads(json.dumps(terms))
    code = code_id(s)

    def row(symbols, params=None):
        return {"strategy": s.name, "symbols": symbols, "timeframe": s.timeframe, "code": code,
                "fingerprint": fingerprint.of(s, params)}
    keys = sorted({variants.variant_key(row(m, c)) for c in combos for m in terms["markets"]})
    with state.exclusive(FILE):
        tr = trace()
        plans = read(tr)
        t = tally(state.read_runs(), row(terms["markets"][0]), tr, plans, s.name)["search"]
        before = [p for p in plans if p.get("strategy") in t["names"]]
        last = before[-1] if before else None
        if last:
            if last["keys"] == keys and last["terms"] == terms and not last["problem"]:
                raise ValueError(f"this is plan {last['id']}, already locked on {_day(last['at'])}. Nothing to change")
            if len(change) < 5:
                raise ValueError(f"plan {last['id']} is already locked and is never edited. A new plan is linked to "
                                 f"it and both count: say what changed and why with --change")
        plan = json.loads(json.dumps({
            "id": pysecrets.token_hex(4), "at": int(time.time()), "strategy": s.name, "fingerprint": fp, "code": code,
            "idea": idea, "why": why, "wrong_if": wrong_if, "terms": terms, "params": dict(s.params or {}),
            "tries": tries, "keys": keys, "planned": len(keys),
            "seen": t["before"],   # tries of this search that had a result when it was locked
            "after": last["id"] if last else None, "change": change if last else "", "flags": flags,
            "by": state.agent_tags()}))
        plan["hash"] = digest(plan)
        _append(plan)
        state.journal("test_plan_locked", **state.agent_tags(), strategy=s.name, plan=plan["id"], hash=plan["hash"],
                      planned=plan["planned"], seen=plan["seen"], after=plan["after"])
    return {**plan, "problem": None, "answer": None}


def _append(plan: Dict) -> None:
    """One line. After a line that was cut off by a crash, on a new one, so neither is lost."""
    p = state.home() / FILE
    torn = p.exists() and p.stat().st_size > 0 and p.read_bytes()[-1:] != b"\n"
    with open(p, "a", encoding="utf-8") as f:
        f.write(("\n" if torn else "") + json.dumps(plan, sort_keys=True) + "\n")


def needs_yes(plan: Dict) -> bool:
    """A plan locked after a result of its search was on record is an added test."""
    return bool(plan.get("seen")) and not plan.get("problem")


def answer(plan_id: str, choice: Any, source: str = "dashboard") -> Dict:
    """The user's yes or no to a test added after a result. Given on the dashboard page only."""
    if choice not in ("yes", "no"):
        raise ValueError("answer must be yes or no")
    with state.exclusive(FILE):
        plan = next((p for p in read() if p.get("id") == plan_id), None)
        if plan is None:
            raise ValueError(f"there is no plan {plan_id}")
        if not needs_yes(plan):
            raise ValueError(f"plan {plan_id} cannot be answered: "
                             + (plan["problem"] or "it was locked before any result, so it needs no yes"))
        return state.journal("test_plan_answer", strategy=plan["strategy"], plan=plan_id, hash=plan["hash"],
                             choice=choice, source=source)


# ------------------------------------------------------------------ a run against the plan

_WORD = {"timeframe": "timeframe", "bars": "bars of history", "data_source": "price source",
         "holdout_pct": "percent held back", "oos_gap": "gap before the untuned part"}
_COST = {"venue": "costs of", "fee_bps": "fee bps", "slippage_bps": "slippage bps",
         "stop_slippage_bps": "stop slippage bps", "funding_bps": "flat funding bps",
         "open_stop_r": "extra loss in R of a stop at the US open"}
#: A cost read from the user's own fills moves a little with each fill; that is not a changed plan.
MEASURED_BPS = 1.0


def cost_terms(charged: Dict) -> Dict:
    """The costs a run is charged (``costs.charge``), as a plan keeps them. ``funding_bps`` is the flat
    rate that was typed, or None for the venue's own funding. ``open_stop_r`` is added by the caller, for a
    market that has it (``cli._plan_now``)."""
    return {**{k: charged.get(k) for k in ("venue", "fee_bps", "slippage_bps", "stop_slippage_bps")},
            "measured": any("measured" in str(v) for v in charged["from"].values()),
            "funding_bps": charged["funding"]["typed_bps"]}


def _cost_differences(now: Dict, want: Dict) -> List[str]:
    """The costs that are not the plan's. A plan locked before a cost existed says nothing on it."""
    out = []
    for k, word in _COST.items():
        if k not in want:
            continue
        x, y = now.get(k), want[k]
        both = now.get("measured") and want.get("measured") and k.endswith("slippage_bps")
        if x == y or (both and abs(x - y) <= MEASURED_BPS):
            continue
        none = "the venue's own" if k == "funding_bps" else None
        out.append(f"{word} {none if x is None else x}, the plan says {none if y is None else y}")
    return out


def differences(plan: Dict, s: Any, now: Dict, params: Dict) -> List[str]:
    """What a run does that the plan does not say, in plain words. Empty when it is as planned.
    ``now`` has the shape of the plan's ``terms``, with the run's one market list; ``params`` are its
    overrides."""
    if plan["problem"]:
        return [plan["problem"]]
    want, out = plan["terms"], []
    if plan["fingerprint"] != fingerprint.of(s):
        out.append("the strategy's code or settings changed after the lock")
    else:
        for k, v in {**(s.params or {}), **params}.items():
            ok = plan["tries"].get(k, [plan["params"].get(k)])
            if fingerprint._plain(v) not in [fingerprint._plain(x) for x in ok]:
                out.append(f"{k} is {v}, the plan says {' or '.join(map(str, ok))}")
    mk = now["markets"][0]
    if mk not in want["markets"]:
        out.append(f"the market is {market_word(mk)}, the plan says {' or '.join(map(market_word, want['markets']))}")
    for k, word in _WORD.items():
        if now.get(k) != want.get(k):
            out.append(f"{word}: {now.get(k)}, the plan says {want.get(k)}")
    a, b = now["costs"].get(market_word(mk)) or {}, want["costs"].get(market_word(mk))
    if b is not None:
        out += _cost_differences(a, b)
    if (now.get("event_pause") or {}).get(market_word(mk)) != (want.get("event_pause") or {}).get(market_word(mk)):
        out.append("the event pause is not the one in the plan")
    if now.get("exits") != want.get("exits"):
        out.append("the exit rules are not the ones in the plan")
    moved = [k for k, v in want["rules"].items() if now["rules"].get(k) != v]
    if moved:
        out.append(f"the pass rules moved ({', '.join(moved)})")
    return out


def check(s: Any, now: Dict, params: Dict, plans: Sequence[Dict], search: Dict) -> Dict:
    """Where one run stands: ``state`` (see the module), ``ok`` (it may pass when a plan is
    required), ``says``, and ``short``, which names no setting and is the only sentence saved with the
    run's own words (a shared report reads those)."""
    now = json.loads(json.dumps(now))
    mine = [p for p in plans if p.get("strategy") in search["names"]]
    if not mine:
        return {"state": "none", "ok": False, "says": "No plan was locked for this test."}
    rows = [(p, differences(p, s, now, params)) for p in mine]
    fits = [p for p, d in rows if not d]
    before = [p for p in fits if not needs_yes(p)]
    yes = [p for p in fits if p["answer"] == "yes"]
    plan = (before or yes or fits or mine)[-1]
    out = {"plan": plan["id"], "planned": plan["planned"], "locked_at": plan["at"]}
    if before:
        out.update(state="planned", ok=True, says=f"As planned: one of the {tries_word(plan['planned'])} in the plan "
                                                  f"locked on {_day(plan['at'])}, before any result.")
    elif fits:
        out.update(state="changed", ok=bool(yes), says=(
            f"Changed after seeing results: its plan was locked after {tries_word(plan['seen'])} had a result. "
            + ("The user said yes to this added test." if yes else "The user has not said yes to this added test.")))
    else:
        diff = next(d for p, d in rows if p is plan)
        st = "changed" if search["before"] else "outside"
        out.update(state=st, ok=False, differs=diff, says=f"{WORDS[st].capitalize()}: {'; '.join(diff)}.")
    return {**out, "short": f"Test plan: {WORDS[out['state']]}."}


def judge(res: Dict, block: Dict) -> None:
    """Put the plan into a fresh result. Only ``required`` touches its verdict, and only to fail; a
    run already saved is never judged again on it. With no plan and the setting off, nothing is added."""
    mode = setting()["mode"]
    if mode == "off" and block["state"] == "none":
        return
    res["test_plan"] = {**block, "word": WORDS[block["state"]], "mode": mode}
    if mode == "required" and not block["ok"]:
        res["says"].insert(len(res["missed"]), RULE_SAYS)
        res["missed"] = res["missed"] + [RULE]
        res["verdict"] = "fail"
    res["says"].append(block.get("short") or "Test plan: no plan.")
    if mode != "off" and not block["ok"]:
        res.setdefault("warnings", []).append(block["says"] + (
            " Lock one with opentradingagents test-plan lock before the first run." if block["state"] == "none" else ""))


def keep_missed(run: Dict, verdict: Dict) -> Dict:
    """``verdict``, worked out again from today's pass rules, for a saved run: one that failed for its
    missing plan still fails for it, whatever the numbers say."""
    if RULE not in (run.get("missed") or []):
        return verdict
    n = len(verdict["missed"])
    return {**verdict, "verdict": "fail", "missed": verdict["missed"] + [RULE],
            "says": verdict["says"][:n] + [RULE_SAYS] + verdict["says"][n:]}


# ------------------------------------------------------------------ what the page and the CLI show

def show(s: Any) -> Dict:
    """A strategy's plans (newest first), its last run against them, and the count. Local files only."""
    runs, tr = state.read_runs(), trace()
    plans = read(tr)
    t = tally(runs, None, tr, plans, s.name)
    mine = [p for p in plans if p.get("strategy") in t["search"]["names"]]
    last = next((r for r in reversed(runs) if r.get("strategy") == s.name), None)
    b = (last or {}).get("test_plan") or {"state": "none"}
    keep = ("id", "at", "strategy", "idea", "why", "wrong_if", "terms", "tries", "planned", "seen", "after",
            "change", "by", "problem", "answer")
    return {"mode": setting()["mode"],
            "plans": [{**{k: p.get(k) for k in keep}, "needs_yes": needs_yes(p)} for p in reversed(mine)],
            "edited": bool(mine and not mine[-1]["problem"] and mine[-1]["fingerprint"] != fingerprint.of(s)),
            "last_run": {"n": last["n"], "state": b["state"], "word": WORDS[b["state"]], "says": b.get("says"),
                         "differs": b.get("differs") or []} if last else None,
            "count": {**t["search"], "says": tally_says(t["search"]), "everything": t["trials"],
                      "strategies": t["strategies"]},
            "honest": OUTSIDE_APP}
