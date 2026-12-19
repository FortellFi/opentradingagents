"""Local state: config, ledger, intents and the append-only journal.

Everything lives in ``$OPENTRADINGAGENTS_HOME`` (default ``~/.opentradingagents``) so each trader's state stays
on their machine and the dashboard shows the same data whatever folder the agent runs in.
"""
import copy
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

try:
    import yaml
except ImportError:  # zero-dependency fallback
    from . import miniyaml as yaml  # type: ignore

DEFAULT_CONFIG = {
    "data": {"source": "binance"},
    "account": {"starting_equity_usd": 10000.0},
    # Hard limits. They apply to every strategy, on top of each strategy's own risk block.
    "limits": {
        "max_risk_per_trade_usd": 100.0,
        "max_notional_usd": 5000.0,
        "max_open_positions": 3,
        "max_daily_loss_usd": 300.0,
        # The floor: stop everything once this much is lost on a connection since it was
        # added. null until the user sets it, and trading cannot be switched on without it.
        "max_total_loss_usd": None,
        "max_orders_per_hour": 20,
        "allowed_symbols": [],  # empty = any symbol
    },
    # Pass rules: what a backtest must clear before an idea is worth forward-testing. The
    # user moves these and watches strategies qualify or stop qualifying, which is how
    # someone who has never traded learns what "steadiness" costs.
    "rules": {
        "sharpe_min": 1.0,
        "max_drawdown_pct": 15.0,
        # Absolute, not per year: telling skill from luck needs a sample whatever the
        # timeframe. It does mean a slow strategy needs a long window to qualify at all --
        # a daily strategy over one year of bars cannot reach 80 trades however good it is.
        "trades_min": 80,
        "profit_factor_min": 1.2,
    },
    # When a forward test has run long enough to risk real money on. Separate from the pass
    # rules on purpose: those judge a backtest, these judge a paper run.
    "promotion": {
        "paper_days_min": 30,
        "paper_trades_min": 20,
        # A forward test that lost money is not ready however long it ran: net result after
        # costs must clear this %. 0.0 means "must not have lost money" -- break-even passes.
        "paper_profit_min_pct": 0.0,
    },
    "execution": {
        # Entries are limit orders that only fill within this % of the current price (the rest is
        # cancelled), so a thin or jumpy order book can never give a terrible fill.
        "max_slippage_pct": 0.2,
        # Polled venues (Fortell etc.) deliver 1m signals late, so by the time an entry is placed
        # (e.g. after your approval) price has moved. We do NOT drop the trade: we re-size at the
        # current price so the risk stays within your per-trade limit, then place it. The size is
        # never raised above what was sized / approved (an adverse move may only shrink it).
        # Two bounds, measured in fractions of the original stop distance, decide when to refuse:
        # how far price may move TOWARD the stop (adverse) before the setup is too far gone to enter,
        "max_adverse_drift": 0.5,
        # and how far it may run OUR WAY (favourable) before entering now would be chasing.
        "max_favourable_drift": 1.0,
        # If nothing fills within max_slippage_pct, try again this many more times with a fresh
        # price (re-checking the setup is still valid each time) before giving up.
        "nofill_retries": 2,
        # Fee and slippage, per side, in basis points. 0 or unset means the forward (paper)
        # test charges a realistic default for the venue its prices come from (Fortell ~3.5,
        # Binance ~10, else 10 bps fee + 5 bps slippage), so a paper return is never the
        # costless best case. Set a positive number here to pin your own for every run.
        "fee_bps": 0.0,
        "slippage_bps": 0.0,
        "intent_ttl_minutes": 15,
        # Seconds between checks that each open position is still open at the exchange (its
        # stop or target may have fired there). Unset = the venue's own pace: 15 s, or 60 s on
        # venues that run stops on their own server and meter every call (Fortell).
        "reconcile_seconds": None,
        # Extra exits every strategy gets unless its own strategy.md ``exits:`` says otherwise
        # (see dashboard/exits.py). Empty = off. Example: {time_limit: "2d"} closes any trade
        # still open after two days if neither its stop nor its target was hit.
        "exits": {},
    },
}


def home() -> Path:
    p = Path(os.environ.get("OPENTRADINGAGENTS_HOME", Path.home() / ".opentradingagents"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def config_path() -> Path:
    return home() / "config.yaml"


def load_config() -> Dict[str, Any]:
    p = config_path()
    user = yaml.safe_load(p.read_text()) if p.exists() else {}
    return _deep_merge(DEFAULT_CONFIG, user or {})


def init_config(force: bool = False) -> Path:
    p = config_path()
    if p.exists() and not force:
        return p
    p.write_text(
        "# opentradingagents config. Hard limits here override every strategy.\n"
        + yaml.safe_dump(DEFAULT_CONFIG, sort_keys=False)
    )
    return p


def _answered_any(prefix: str) -> bool:
    """Whether an onboarding question that writes under ``prefix`` was answered. Someone
    who picks exactly the shipped number has still decided; see ``_mark_answered``."""
    done = set(read_json("profile.json", {}).get("answered", []))
    return any(q["key"] in done and q["writes"].startswith(prefix) for q in ONBOARDING)


def limits_are_default() -> bool:
    """True while every hard limit is still the number this shipped with and nobody was
    asked. A default is not a decision: an agent that sees this should ask before anything
    trades."""
    if _answered_any("config:limits."):
        return False
    lim = load_config()["limits"]
    return all(lim.get(k) == v for k, v in DEFAULT_CONFIG["limits"].items())


def rules_are_default() -> bool:
    """True while nobody has chosen what "good enough to forward-test" means. Same reasoning
    as the limits: a shipped number is not the user's judgement -- but a user who was asked
    and chose the shipped numbers has made one."""
    if _answered_any("config:rules"):
        return False
    r = load_config()["rules"]
    return all(r.get(k) == v for k, v in DEFAULT_CONFIG["rules"].items())


#: The onboarding interview, defined once and read by both the chat and the dashboard.
#:
#: The user answers these in whichever place they happen to be, and sees the same six
#: questions in the other. That is the whole point of defining them here rather than in the
#: page: two copies would drift, and a user asked the same thing twice in different words
#: learns that nothing is listening.
#:
#: ``writes`` says where an answer lands -- the profile, which only shapes how Claude talks,
#: or the config, which decides what the software will actually do with money. Three of them
#: are money, and they are asked plainly because a number nobody chose is not a decision.
ONBOARDING = (
    {"key": "experience", "step": 1, "from_chat": True, "kind": "one",
     "writes": "profile:experience",
     "ask": "How much trading have you done?",
     "why": "This sets how much Claude explains along the way. You can change it any time.",
     "options": (("none", "Never traded", "I want to learn by doing, with guard rails."),
                 ("some", "Some experience", "I have placed trades and know the basics."),
                 ("pro", "Experienced", "I know what a stop and a drawdown are. Skip the primers."))},
    {"key": "trader_type", "step": 2, "from_chat": True, "kind": "one",
     "writes": "profile:trader_type",
     "ask": "What kind of trader are you, or want to be?",
     "why": "Claude uses this to pick timeframes and suggest sensible ideas.",
     "options": (("scalp", "Scalper", "Many quick trades, minutes at a time."),
                 ("day", "Day trader", "In and out within the session."),
                 ("swing", "Swing trader", "Holding for days to weeks."),
                 ("position", "Position trader", "Weeks to months, fewer decisions."),
                 ("algo", "Algo-curious", "I have ideas and want them tested properly."))},
    {"key": "venues", "step": 3, "from_chat": False, "kind": "many",
     "writes": "profile:venues",
     "ask": "Where would you like to trade?",
     "why": "Nothing is connected yet - you do that yourself on the Connections page, with "
            "your own login. Claude never handles credentials.",
     "options": (("binance", "Binance", "Crypto spot and futures"),
                 ("fortell", "Fortell Finance", "Futures, prop evaluations, US stocks"),
                 ("later", "Decide later", "Paper trading works without a broker"))},
    {"key": "rules", "step": 4, "from_chat": False, "kind": "rules",
     "writes": "config:rules",
     "ask": "How strict should Claude be before an idea moves to pretend money?",
     "why": "An idea must clear all four of these in its test. You can change them later on "
            "the Desk, and moving one re-decides every strategy."},
    {"key": "risk_per_trade_usd", "step": 5, "from_chat": False, "kind": "money",
     "writes": "config:limits.max_risk_per_trade_usd",
     "ask": "How much are you willing to lose on a single trade?",
     "why": "Claude will refuse to write strategies that risk more than this without asking."},
    {"key": "capital", "step": 6, "from_chat": True, "kind": "money",
     "writes": "config:account.starting_equity_usd",
     "ask": "How much capital are you starting with?",
     "why": "Used to size positions and to show returns in real money. Paper accounts start "
            "with this amount too."},
    {"key": "max_total_loss_usd", "step": 6, "from_chat": False, "kind": "money",
     "writes": "config:limits.max_total_loss_usd",
     "ask": "And if you lose this much in total, stop everything?",
     "why": "The floor. Trading cannot be switched on until you have chosen it: everything "
            "stops and open positions close once it is reached."},
)

#: What the profile remembers about the person. Everything else an answer touches is config,
#: because it decides what happens to money rather than how Claude talks.
PROFILE_FIELDS = tuple(q["key"] for q in ONBOARDING if q["writes"].startswith("profile:")) + ("notes",)

_BY_KEY = {q["key"]: q for q in ONBOARDING}


def profile() -> Dict[str, Any]:
    p = read_json("profile.json", {})
    return {"onboarded": bool(p.get("onboarded_at")), **p}


def set_profile(**fields) -> Dict[str, Any]:
    unknown = set(fields) - set(PROFILE_FIELDS)
    if unknown:
        raise ValueError(f"unknown profile field(s): {', '.join(sorted(unknown))}. "
                         f"Known: {', '.join(PROFILE_FIELDS)}")
    p = read_json("profile.json", {})
    p.update({k: v for k, v in fields.items() if v is not None})
    p.setdefault("onboarded_at", int(time.time()))
    write_json("profile.json", p)
    return profile()


def answer(key: str, value: Any) -> Dict[str, Any]:
    """Record one onboarding answer, wherever it belongs.

    The caller does not need to know whether a question shapes the conversation or the
    money: it hands over the answer and this routes it. That is what keeps the chat and the
    dashboard in step without either of them knowing the layout of the other's store."""
    q = _BY_KEY.get(key)
    if q is None:
        raise ValueError(f"unknown onboarding question {key!r}. "
                         f"Known: {', '.join(_BY_KEY)}")
    value = _check(q, value)
    target, _, path = q["writes"].partition(":")
    if target == "profile":
        set_profile(**{key: value})
    elif key == "rules":
        for k, v in value.items():
            set_rule(k, v)
    else:
        set_config_path(path, value)
    _mark_answered(key)
    return onboarding()


def _mark_answered(key: str) -> None:
    """Remember that this question was answered, rather than guessing from the value.

    Inferring it from "differs from the shipped default" looks tidy and is wrong: someone
    who wants exactly the number this ships with would be asked again every session, and
    told their decision was never made."""
    p = read_json("profile.json", {})
    done = [k for k in p.get("answered", []) if k != key]
    p["answered"] = done + [key]
    p.setdefault("onboarded_at", int(time.time()))
    write_json("profile.json", p)


def _check(q: Dict, value: Any) -> Any:
    kind = q["kind"]
    if kind == "one":
        allowed = [o[0] for o in q["options"]]
        if value not in allowed:
            raise ValueError(f"{q['key']} must be one of: {', '.join(allowed)}")
        return value
    if kind == "many":
        allowed = [o[0] for o in q["options"]]
        if isinstance(value, str):
            value = [v.strip() for v in value.split(",") if v.strip()]
        if not isinstance(value, list) or not value:
            raise ValueError(f"{q['key']} must be a list, e.g. binance,fortell")
        bad = [v for v in value if v not in allowed]
        if bad:
            raise ValueError(f"{q['key']}: unknown {', '.join(bad)}. Choose from: {', '.join(allowed)}")
        return value
    if kind == "money":
        try:
            value = float(value)
        except (TypeError, ValueError) as e:
            raise ValueError(f"{q['key']} must be an amount in dollars") from e
        if value <= 0:
            raise ValueError(f"{q['key']} must be more than zero")
        return value
    if kind == "rules":
        if not isinstance(value, dict) or not value:
            raise ValueError("rules must be given as a mapping, e.g. sharpe_min=1.2")
        bad = set(value) - set(DEFAULT_CONFIG["rules"])
        if bad:
            raise ValueError(f"unknown rule(s): {', '.join(sorted(bad))}")
        return {k: float(v) for k, v in value.items()}
    raise ValueError(f"unknown question kind {kind!r}")


def onboarding() -> Dict[str, Any]:
    """The six questions, what has been answered, and what is still missing.

    A returning user must never be interviewed twice, so this says plainly which questions
    still have no answer -- those are the only ones worth asking again."""
    cfg = load_config()
    prof = read_json("profile.json", {})
    answered = set(prof.get("answered", []))
    questions, answers, missing = [], {}, []
    for q in ONBOARDING:
        target, _, path = q["writes"].partition(":")
        if target == "profile":
            got = prof.get(q["key"])
        elif q["key"] == "rules":
            got = cfg["rules"]
        else:
            got = _config_path(cfg, path)
        answers[q["key"]] = got
        if q["key"] not in answered:
            missing.append(q["key"])
        questions.append({k: v for k, v in q.items()})
    return {"onboarded": not missing, "questions": questions, "answers": answers,
            "missing": missing, "steps": max(q["step"] for q in ONBOARDING)}


def _config_path(cfg: Dict, path: str) -> Any:
    node: Any = cfg
    for part in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def set_config_path(path: str, value) -> Dict[str, Any]:
    """Change one value in config.yaml by dotted path, keeping everything else."""
    p = config_path()
    user = (yaml.safe_load(p.read_text()) if p.exists() else {}) or {}
    node = user
    parts = path.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value
    # Written whole, then swapped in: a running engine re-reads this before every order, and
    # a half-written file would read as "no limits" -- the shipped defaults.
    tmp = p.with_suffix(".tmp")
    tmp.write_text("# opentradingagents config. Hard limits here override every strategy.\n"
                   + yaml.safe_dump(_deep_merge(DEFAULT_CONFIG, user), sort_keys=False))
    tmp.replace(p)
    return load_config()


def set_limit(key: str, value) -> Dict[str, Any]:
    """Change one hard limit in config.yaml, keeping the user's other edits and comments out
    of harm's way by rewriting the file from the merged config."""
    return _set_section("limits", key, value)


def set_rule(key: str, value) -> Dict[str, Any]:
    """Change one pass rule. Moving one re-decides every strategy's verdict, which is the
    point: the rules are settings, not a readout."""
    return _set_section("rules", key, value)


def _set_section(section: str, key: str, value) -> Dict[str, Any]:
    return set_config_path(f"{section}.{key}", value)


# ---------------------------------------------------------------- JSON helpers

def read_json(name: str, default: Any) -> Any:
    p = home() / name
    if not p.exists():
        return default
    return json.loads(p.read_text())


def write_json(name: str, data: Any) -> None:
    p = home() / name
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
    tmp.replace(p)


@contextmanager
def lock() -> Iterator[None]:
    """A lock file so two agent runs never trade at the same time."""
    p = home() / "lock"
    deadline = time.time() + 30
    while True:
        try:
            fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - p.stat().st_mtime > 120:  # stale lock
                    p.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise RuntimeError(f"another opentradingagents run holds {p}")
            time.sleep(0.2)
    try:
        yield
    finally:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------- journal

def journal(event: str, **fields: Any) -> dict:
    entry = {"at": int(time.time()), "event": event, **fields}
    with open(home() / "journal.jsonl", "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


# ----------------------------------------------------------- agent attribution

def agent_source() -> str:
    """Which agent is driving the CLI, for the journal's ``source``. Any agent that can run commands on
    this computer can drive the desk, so an explicit OPENTRADINGAGENTS_AGENT always wins. Otherwise we
    detect the host only from env markers we can confirm: CLAUDECODE=1 means Claude Code. An agent whose
    marker we cannot confirm is left out of detection rather than guessed, so unknown hosts read
    "agent". (The legacy journal value "claude" is mapped to "claude-code" only when displaying.)"""
    explicit = (os.environ.get("OPENTRADINGAGENTS_AGENT") or "").strip()
    if explicit:
        return explicit
    if (os.environ.get("CLAUDECODE") or "").strip() == "1":
        return "claude-code"
    return "agent"


def agent_model() -> str:
    """The model the agent is running on, for the journal's optional ``model``. OPENTRADINGAGENTS_MODEL
    wins. As a fallback, Claude Code's host may export the model name in ANTHROPIC_MODEL; we read only
    that, never anything key-shaped. Empty when nothing reports a model, so the dashboard shows it only
    when the agent reports it. Only ever a model name, never a key."""
    explicit = (os.environ.get("OPENTRADINGAGENTS_MODEL") or "").strip()
    if explicit:
        return explicit
    if agent_source() == "claude-code":
        return (os.environ.get("ANTHROPIC_MODEL") or "").strip()
    return ""


def agent_tags() -> dict:
    """The agent attribution to stamp on a journalled action: always ``source``, plus ``model`` when
    the agent reports one. A convenience so call sites stay a single ``**state.agent_tags()``."""
    tags = {"source": agent_source()}
    model = agent_model()
    if model:
        tags["model"] = model
    return tags


# ---------------------------------------------------------------- runs

RUNS = "runs.jsonl"


def record_run(strategy: str, **fields: Any) -> dict:
    """Append one backtest to the history and return it, numbered per strategy.

    Append-only on purpose: the whole value of a run history is that try 2 can be compared
    with try 1 after try 3 disappointed. A result that can be overwritten is not a history,
    and ``backtest.json`` -- one file per strategy, rewritten every run -- is why comparing
    two tries was impossible before."""
    n = sum(1 for r in read_runs(strategy)) + 1
    entry = {"n": n, "strategy": strategy, "started_at": int(time.time()), **fields}
    with open(home() / RUNS, "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def read_runs(strategy: Optional[str] = None) -> List[dict]:
    p = home() / RUNS
    if not p.exists():
        return []
    runs = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    return [r for r in runs if strategy is None or r.get("strategy") == strategy]


# ---------------------------------------------------------------- share offer memory

SHARE = "share.json"


def share_prefs() -> Dict[str, Any]:
    """Whether to offer sharing a result, and which results have already been declined.

    ``never_ask`` turns the offer off entirely; ``declined`` lists the per-result keys a
    user has already said no to, so the same result is never offered twice."""
    p = read_json(SHARE, {})
    return {"never_ask": bool(p.get("never_ask", False)), "declined": list(p.get("declined", []))}


def set_never_ask(value: bool = True) -> Dict[str, Any]:
    p = share_prefs()
    p["never_ask"] = bool(value)
    write_json(SHARE, p)
    return p


def remember_share_decline(key: str) -> Dict[str, Any]:
    """Record a "no" for one result, so the agent does not offer to share it again."""
    p = share_prefs()
    if key not in p["declined"]:
        p["declined"].append(key)
    write_json(SHARE, p)
    return p


def should_offer_share(key: str) -> bool:
    """True when the agent may offer to share this result: the offer is on and this exact
    result has not already been declined."""
    p = share_prefs()
    return not p["never_ask"] and key not in p["declined"]


# ---------------------------------------------------------------- journal

def read_journal() -> List[dict]:
    p = home() / "journal.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
