"""The paper trial of an idea: a fixed test on new prices that ends as proven, retired, or without an answer.

An idea that passed its test and its sealed months goes to paper. Paper runs for ever, so somebody who
looks often enough always finds a good week. A trial is therefore decided by a rule that is written down
when it starts and never changed after:

* **What is measured.** The result of each closed paper trade in R (what one trade risked) after costs, from
  the paper track (``paper.track``), only of trades opened after the trial began. A trade counts once and
  keeps the result it had when it was first seen.
* **Proven.** Three imagined accounts stake 6, 12 and 25% of themselves for each R. When their average has
  grown ``PROVEN_AT`` times, the idea is proven on paper. For a rule that makes nothing after costs, whatever
  its results look like, the chance that this EVER happens is at most 1 in ``PROVEN_AT`` (Ville's inequality),
  so it may be looked at after every trade.
* **Retired.** The same the other way round, against a rule worth ``WORTH_R`` a trade: when the results are so
  poor that such a rule shows them at most 1 time in ``RETIRED_AT``; or when paper falls ``max_drop_r`` from its best.
* **Time is over.** Neither happened by ``ends_at``. That is no verdict: state ``unfinished``, ended by ``time``.

Several markets move together, so trades opened in different markets within 12 candles (two days of
4h candles) count as one result, their average, once all of them are closed. A changed version of the rules starts a new trial, and
each new trial of the same strategy asks for twice as much, so editing until it passes does not work.

It never goes further than paper: this module imports no trader and no adapter, starts and stops nothing.

How often it is right (``simulate``, 2,000 made-up rules a row, one market, trend-like results: 38% winners,
a long right tail, one result spread about 1.4R):

    real average      proven after at most        retired after at most
    a trade           60    120    250 results    60    120    250 results
    -0.10R             2%     1%     2%           26%    64%    93%
     0.00R             3%     4%     6%           12%    39%    71%
    +0.10R             8%    13%    22%            5%    18%    38%
    +0.20R            18%    34%    56%            1%     6%    11%
    +0.30R            32%    61%    87%            0%     1%     1%
    +0.45R            66%    91%   100%            0%     0%     0%

So a rule without an edge is seldom called proven, and a small real edge often ends without an answer: that is
what a few dozen trades can say. With steadier results (62% winners, spread 0.9R) +0.20R is proven in 62% of
trials after 120 results. Four markets that share 80% of their moves, up to three days apart, gave 27% falsely
proven when every trade counted, and 7% with the grouping above.

Stored in ``idea_trial.json``.
"""
import math
import random
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import state
from .plain_words import per_dollar

FILE = "idea_trial.json"
DAY = 86_400
BETS = (0.06, 0.12, 0.25)
PROVEN_AT = 10          # 1 in 10 rules without an edge at most, at any moment
RETIRED_AT = 10
WORTH_R = 0.10          # an average below this is not worth the trouble
RETIRE_BET = 0.10
MIN_RESULTS = 20
MAX_DROP_R = 20.0
MIN_DAYS, MAX_DAYS = 90, 365
GROUP_CANDLES = 12
CHECK_EVERY = 1800      # a paper track is a replay: not more often than this
MAX_MARKETS = 12
#: Average R of the rule -> results after which about half of such rules are proven (``simulate``, trend).
NEED = ((0.10, 900), (0.15, 430), (0.20, 200), (0.30, 90), (0.45, 45))
OPEN, ENDED = "trial", ("proven", "retired", "unfinished")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
_MARKET = re.compile(r"[A-Z0-9^][A-Z0-9.:/_=^-]{0,31}")


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _date(at: float) -> str:
    t = time.localtime(at)
    return f"{t.tm_mday} {time.strftime('%B %Y', t)}"


def _s(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


# ------------------------------------------------------------------ the rule

def need_for(avg_r: float) -> int:
    """About how many results a rule this good needs before it is proven, half of the time."""
    x = min(max(avg_r, NEED[0][0]), NEED[-1][0])
    for (a, na), (b, nb) in zip(NEED, NEED[1:]):
        if x <= b:
            w = (x - a) / (b - a)
            return int(round(math.exp(math.log(na) * (1 - w) + math.log(nb) * w), -1))
    return NEED[-1][1]


def make_rule(judged: Optional[Dict], attempt: int, now: float, min_results: int = MIN_RESULTS) -> Dict:
    """The rule of one trial, from what the test said. Only its length, its drop limit and what it is
    expected to need depend on the test; what proves an idea is the same for all."""
    j = judged if isinstance(judged, dict) else {}
    avg = float(j["avg_r"]) if _num(j.get("avg_r")) else 0.2
    low = float(j["avg_r_low"]) if _num(j.get("avg_r_low")) else 0.0
    need = need_for(max(low, avg / 2))          # a test flatters: half of it, or its own careful figure
    pace = j.get("results_per_month")
    pace = float(pace) if _num(pace) and pace > 0 else None
    days = MAX_DAYS if pace is None else min(MAX_DAYS, max(MIN_DAYS, int(need / pace * 30.4)))
    drop = max(MAX_DROP_R, 2 * float(j["drop_r"])) if _num(j.get("drop_r")) else MAX_DROP_R
    return {"bets": list(BETS), "proven_at": PROVEN_AT * 2 ** (attempt - 1), "retired_at": RETIRED_AT, "worth_r": WORTH_R,
            "retire_bet": RETIRE_BET, "min_results": max(MIN_RESULTS, int(min_results)), "max_drop_r": round(drop, 1),
            "need": need, "ends_at": int(now + days * DAY), "tested_avg_r": round(avg, 3) if _num(j.get("avg_r")) else None,
            "enough_time": None if pace is None else bool(pace * days / 30.4 >= need)}


def rule_says(rule: Dict) -> str:
    return (f"Fixed at the start. Proven when the results after costs are so good that a rule without an edge shows them in at most "
            f"1 of {rule['proven_at']} trials. Retired when a rule that makes ${rule['worth_r']:.2f} for each $1 risked would do this badly in at most "
            f"1 of {rule['retired_at']}, or after a fall of {rule['max_drop_r']:g} times what one trade risks. At least {rule['min_results']} results, "
            f"and it ends on {_date(rule['ends_at'])}.")


def decide(rule: Dict, results: Sequence[float]) -> Tuple[Optional[str], Optional[str], int]:
    """``(state, ended by, after how many results)``; ``(None, None, n)`` while nothing is decided. Read
    in order, so the first result that decides is the one that counts, however late it is looked at."""
    logs, bad = [0.0] * len(rule["bets"]), 0.0
    total = best = 0.0
    for n, r in enumerate(results, 1):
        for i, b in enumerate(rule["bets"]):
            logs[i] += math.log(max(1 + b * r, 1e-9))
        # a single huge win may not wipe out the whole record against a rule
        bad += math.log(max(1 - rule["retire_bet"] * (r - rule["worth_r"]), 0.05))
        total += r
        best = max(best, total)
        if n < rule["min_results"]:
            continue
        top = max(logs)
        if top + math.log(sum(math.exp(x - top) for x in logs) / len(logs)) >= math.log(rule["proven_at"]):
            return "proven", "results", n
        if bad >= math.log(rule["retired_at"]):
            return "retired", "results", n
        if best - total >= rule["max_drop_r"]:
            return "retired", "drop", n
    return None, None, len(results)


def group(trades: Sequence[Sequence], markets: int, candle_s: int, now: float,
          holding: Sequence[int] = ()) -> List[float]:
    """The results in the order they became known. ``trades`` are ``[market, entry s, exit s, r]``. With one
    market each trade is a result. With more, all trades opened within ``GROUP_CANDLES`` candles of the first
    are one result, their average, once that stretch is over and none of them is still open (``holding``: when
    the trades still open were entered)."""
    if markets <= 1:
        return [t[3] for t in sorted(trades, key=lambda t: (t[2], t[1]))]
    span = max(1, GROUP_CANDLES * candle_s)
    stretches: List[Dict] = []       # each begins with the first trade opened after the one before is over
    for entered, t in sorted([(t[1], t) for t in trades] + [(h, None) for h in holding], key=lambda x: (x[0], x[1] is None)):
        if not stretches or entered >= stretches[-1]["from"] + span:
            stretches.append({"from": entered, "trades": [], "open": False})
        if t is None:
            stretches[-1]["open"] = True
        else:
            stretches[-1]["trades"].append(t)
    done = [(max(t[2] for t in g["trades"]), g["from"], sum(t[3] for t in g["trades"]) / len(g["trades"]))
            for g in stretches if not g["open"] and g["trades"] and g["from"] + span <= now]
    return [r for _, _, r in sorted(done)]


# ------------------------------------------------------------------ the file

def _read() -> Dict[str, List[Dict]]:
    """``{strategy: [trial, ...]}``, newest last. Raises ValueError when the file cannot be read: a trial
    whose rule is lost must never be started again as if it were the first."""
    try:
        d = state.read_json(FILE, {"version": 1, "trials": {}})
        trials = d["trials"]
        ok = isinstance(trials, dict) and all(isinstance(v, list) and all(
            isinstance(t, dict) and isinstance(t.get("rule"), dict) and isinstance(t.get("trades"), list) for t in v)
            for v in trials.values())
    except (ValueError, OSError, KeyError, TypeError):
        ok = False
    if not ok:
        raise ValueError(f"{FILE} cannot be read, so no trial is started or changed. Its content is left as it is.")
    return trials


def _write(trials: Dict) -> None:
    state.write_json(FILE, {"version": 1, "trials": trials})


def _paper_rows(name: str) -> List[Dict]:
    from . import deployments
    return [d for d in deployments.load() if d.get("strategy") == name and d.get("mode") == "paper"]


def _track(name: str, market: str) -> Dict:
    """The paper track, with its closed trades, at the costs its paper card shows."""
    from . import paper
    return paper.track(name, market, state.load_config(), with_trades=True)


def _new(name: str, markets: List[str], judged: Optional[Dict], attempt: int, now: float, version: Optional[str]) -> Dict:
    least = (state.load_config().get("promotion") or {}).get("paper_trades_min")
    return {"id": f"{name}-{attempt}", "strategy": name, "markets": markets, "attempt": attempt, "started_at": int(now),
            "version": version, "state": OPEN, "ended_at": None, "ended_by": None, "checked_at": None, "trades": [],
            "holding": [], "gap": False, "candle_s": None,
            "rule": make_rule(judged, attempt, now, least if _num(least) else MIN_RESULTS)}


# ------------------------------------------------------------------ the doors

def start(name: str, markets: Sequence[str], judged: Optional[Dict] = None, now: Optional[float] = None) -> Dict:
    """Start the trial of a strategy that is on paper on ``markets``. One trial for each version of the
    rules: a second start while one runs, or for a version already judged, changes nothing."""
    now = time.time() if now is None else now
    if not _NAME.fullmatch(str(name or "")):
        raise ValueError("a trial needs a strategy's name")
    want = sorted({str(m).upper() for m in markets if _MARKET.fullmatch(str(m).upper())})
    rows = {str(d.get("symbol")).upper(): d for d in _paper_rows(name)}
    here = [m for m in want if m in rows][:MAX_MARKETS]
    if not here:
        raise ValueError(f"{name} is not running on paper on any of those markets, so there is nothing to follow. Send it to paper first.")
    version = next((rows[m].get("fingerprint") for m in here if rows[m].get("fingerprint")), None)
    with state.exclusive(FILE):
        trials = _read()
        mine = trials.setdefault(name, [])
        last = mine[-1] if mine else None
        if last and (last["state"] == OPEN or (version and last.get("version") == version)):
            return _status(last)
        mine.append(_new(name, here, judged, len(mine) + 1, now, version))
        _write(trials)
        return _status(mine[-1])


def _status(t: Dict, now: Optional[float] = None) -> Dict:
    rule, rs = t["rule"], results(t, now)
    n, avg = len(rs), (sum(rs) / len(rs) if rs else None)
    seen = len(t["trades"])
    so_far = f"{_s(n, 'result')} so far" + (f", {per_dollar(avg)} after costs" if avg is not None else "")
    if seen != n:
        so_far += f" ({_s(seen, 'closed trade')}; trades opened together in several markets count as one)"
    if t["state"] == OPEN:
        says = f"On trial on paper: {so_far}. A rule half as good as its test needs about {rule['need']} to be proven, often more. " \
               f"It ends on {_date(rule['ends_at'])} at the latest."
        if rule.get("enough_time") is False:
            says += " At its pace that is likely too short for an answer."
    elif t["state"] == "proven":
        says = f"Proven on paper after {_s(n, 'result')}: {per_dollar(avg or 0)} after costs. A rule without an edge gets this far in " \
               f"at most 1 of {rule['proven_at']} trials. Real money is your own step."
    elif t["state"] == "retired":
        says = (f"Retired: paper fell {rule['max_drop_r']:g} times what one trade risks, or more, from its best. " if t["ended_by"] == "drop" else
                f"Retired: the results are too poor for a rule that makes ${rule['worth_r']:.2f} for each $1 risked. ") + f"{so_far[0].upper()}{so_far[1:]}."
        says = says.replace(" so far", "")
    else:
        says = {"time": f"The time is over without an answer: {so_far.replace(' so far', '')}. That is no verdict either way.",
                "version": "Ended because its rules were changed. The new version has a trial of its own.",
                "paper": "Ended because it was taken off paper."}.get(str(t["ended_by"]), "Ended without an answer.")
    if t["gap"]:
        says += " Some early trades may be missing: prices did not reach back far enough."
    if t["attempt"] > 1:
        says += f" This is trial {t['attempt']} of this strategy, so it asks for more."
    return {"strategy": t["strategy"], "state": t["state"], "trades": n, "closed_trades": seen, "need": rule["need"],
            "ends_at": rule["ends_at"], "avg_r": round(avg, 3) if avg is not None else None, "started_at": t["started_at"],
            "ended_at": t["ended_at"], "ended_by": t["ended_by"], "attempt": t["attempt"], "markets": t["markets"],
            "version": t["version"], "checked_at": t["checked_at"], "rule": rule, "rule_says": rule_says(rule), "says": says}


def results(t: Dict, now: Optional[float] = None) -> List[float]:
    """The results of one stored trial, up to the one that decided it."""
    if t.get("results") is not None:
        return t["results"]
    return group(t["trades"], len(t["markets"]), t.get("candle_s") or 14_400, now or t.get("checked_at") or time.time(), t["holding"])


def status(name: str) -> Dict:
    """The newest trial of a strategy in words and numbers."""
    none = {"strategy": name, "state": None, "trades": 0, "need": None, "ends_at": None}
    try:
        mine = _read().get(name)
    except ValueError as e:
        return {**none, "says": str(e)}
    return _status(mine[-1]) if mine else {**none, "says": "No paper trial yet."}


def listing() -> List[Dict]:
    """The newest trial of every strategy, the running ones first. An unreadable file gives none."""
    try:
        rows = [_status(v[-1]) for v in _read().values() if v]
    except ValueError:
        return []
    return sorted(rows, key=lambda t: (t["state"] != OPEN, -(t["ended_at"] or t["started_at"])))


def _entered(t: Dict, tr: Dict) -> Optional[List]:
    if not isinstance(tr, dict) or tr.get("exit_reason") == "end" or not all(_num(tr.get(k)) for k in ("entry_ts", "exit_ts", "r")):
        return None
    a, b = int(tr["entry_ts"]) // 1000, int(tr["exit_ts"]) // 1000
    return [a, b, round(float(tr["r"]), 4)] if a >= t["started_at"] else None


def _follow(t: Dict, tracks: Dict[str, Dict], now: float) -> None:
    """Add what paper closed since the last look. What was seen once is never read again."""
    seen = {(x[0], x[1]) for x in t["trades"]}
    holding = []
    for m, tk in tracks.items():
        for tr in tk.get("closed") or []:
            e = _entered(t, tr)
            if e and (m, e[0]) not in seen:
                seen.add((m, e[0]))
                t["trades"].append([m, *e])
        pos = tk.get("position") or {}
        if _num(pos.get("entry_ts")):
            holding.append(int(pos["entry_ts"]) // 1000)
        if tk.get("complete") is False and _num(tk.get("from_ts")) and tk["from_ts"] / 1000 > max(t["started_at"], t["checked_at"] or 0):
            t["gap"] = True
        try:
            from .data import timeframe_ms
            t["candle_s"] = timeframe_ms(tk["timeframe"]) // 1000
        except Exception:  # noqa: BLE001 - an unknown timeframe keeps the usual one
            pass
    t["holding"], t["checked_at"] = holding, int(now)


def _end(t: Dict, state_: str, by: str, now: float, results_: Sequence[float]) -> None:
    t.update(state=state_, ended_by=by, ended_at=int(now), results=[round(x, 4) for x in results_])


def tick(now: Optional[float] = None, reader: Optional[Callable[[str, str], Dict]] = None, force: bool = False) -> List[Dict]:
    """Look at every running trial, at most once in ``CHECK_EVERY`` seconds each, one replay after another.
    Returns the ones whose state changed: ``[{"strategy", "from", "to", "by", "says"}]``. A market whose
    prices cannot be read leaves its trial as it is until the next look."""
    given, reader = now is not None, reader or _track
    now = time.time() if now is None else now
    try:
        running = {n: v[-1] for n, v in _read().items() if v and v[-1]["state"] == OPEN}
    except ValueError:
        return []
    changed = []
    for name, t in running.items():
        if not force and t["checked_at"] and now - t["checked_at"] < CHECK_EVERY:
            continue
        try:
            on = {str(d.get("symbol")).upper(): d for d in _paper_rows(name)}
        except Exception:  # noqa: BLE001 - unreadable rows say nothing about this trial
            continue
        here = [m for m in t["markets"] if m in on]
        tracks: Dict[str, Dict] = {}
        try:
            for m in here:
                tracks[m] = reader(name, m)
        except Exception:  # noqa: BLE001 - one market without prices: the whole trial waits, or its groups would be wrong
            if now < t["rule"]["ends_at"]:
                continue
            tracks = {}
        versions = [tracks[m].get("fingerprint") for m in here if m in tracks and tracks[m].get("fingerprint")]
        with state.exclusive(FILE):
            trials = _read()
            mine = trials.get(name) or []
            t = mine[-1] if mine else t
            if not mine or t["state"] != OPEN:
                continue
            new = next((v for v in versions if t["version"] and v != t["version"]), None)
            if not here:
                _end(t, "unfinished", "paper", now, results(t, now))
            elif new:
                _end(t, "unfinished", "version", now, results(t, now))
                nxt = _new(name, [m for m in here if tracks[m].get("fingerprint") == new], None, len(mine) + 1, now, new)
                nxt["rule"].update({k: t["rule"][k] for k in ("need", "max_drop_r", "min_results")})
                mine.append(nxt)
            else:
                t["version"] = t["version"] or (versions[0] if versions else None)
                if tracks:
                    _follow(t, tracks, now)
                rs = results(t, now)
                to, by, n = decide(t["rule"], rs)
                if to:
                    _end(t, to, by, now, rs[:n])
                elif now >= t["rule"]["ends_at"]:
                    _end(t, "unfinished", "time", now, rs)
            _write(trials)
        if t["state"] != OPEN:
            changed.append({"strategy": name, "from": OPEN, "to": t["state"], "by": t["ended_by"], "says": _status(t)["says"]})
        if not given:
            now = time.time()
    return changed


# ------------------------------------------------------------------ how often the rule is right

def made_up(rng: random.Random, kind: str = "trend") -> float:
    """One made-up result with an average of 0: ``trend`` wins 38% of the time and big, ``steady`` 62% and small."""
    if kind == "trend":
        win = 0.38
        x = rng.lognormvariate(math.log(1.55), 0.55) if rng.random() < win else -(1 + abs(rng.gauss(0, 0.12)))
        return x - (win * 1.55 * math.exp(0.55 ** 2 / 2) - (1 - win) * (1 + 0.12 * math.sqrt(2 / math.pi)))
    win = 0.62
    x = abs(rng.gauss(0.65, 0.25)) if rng.random() < win else -(1 + abs(rng.gauss(0, 0.2)))
    return x - (win * 0.652 - (1 - win) * (1 + 0.2 * math.sqrt(2 / math.pi)))


def simulate(avg_r: float, limit: int = 250, rules: int = 2000, kind: str = "trend", seed: int = 7,
             rule: Optional[Dict] = None) -> Dict:
    """``rules`` made-up strategies that really make ``avg_r`` a trade, each through the real rule for at most
    ``limit`` results: the shares that end proven, retired and without an answer, and the usual length."""
    rng = random.Random(seed)
    rule = rule or make_rule(None, 1, 0)
    ends: Dict[str, List[int]] = {"proven": [], "retired": [], "unfinished": []}
    for _ in range(rules):
        to, _by, n = decide(rule, [made_up(rng, kind) + avg_r for _ in range(limit)])
        ends[to or "unfinished"].append(n)
    mid = sorted(ends["proven"])
    return {"avg_r": avg_r, "limit": limit, **{k: round(len(v) / rules, 4) for k, v in ends.items()},
            "usual_results": mid[len(mid) // 2] if mid else None}
