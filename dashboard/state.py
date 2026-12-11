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
    },
    "execution": {
        # Entries are limit orders that only fill within this % of the current price (the rest is
        # cancelled), so a thin or jumpy order book can never give a terrible fill.
        "max_slippage_pct": 0.2,
        # Skip an entry if, by the time it is placed (e.g. after an AI review or your approval),
        # price has moved more than this fraction of the stop distance away from the signal price.
        "max_signal_drift": 0.5,
        "fee_bps": 0.0,  # set e.g. 10 (0.1%) to include exchange fees
        "slippage_bps": 0.0,  # set e.g. 5 (0.05%) to include slippage
        "intent_ttl_minutes": 15,
    },
    # AI filter: Claude reviews each entry signal (approve / half / veto) before it is traded.
    "ai_filter": {
        "model": "sonnet",            # any Claude model alias or name
        "fallback_model": "haiku",
        "timeout_seconds": 120,
        "on_failure": "skip",         # skip (safe) | trade (as if approved) when Claude can't answer
        "web_search": True,
        "news_search_min_timeframe": "15m",  # faster strategies skip the news search (~5 s instead of ~15 s)
        "fast_effort": "low",         # thinking effort on those fast timeframes (low/medium/high): ~1-1.5 s faster
        "max_budget_usd": 0.25,       # cost cap per review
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


def limits_are_default() -> bool:
    """True while every hard limit is still the number this shipped with. A default is not
    a decision: an agent that sees this should ask before anything trades."""
    lim = load_config()["limits"]
    return all(lim.get(k) == v for k, v in DEFAULT_CONFIG["limits"].items())


def rules_are_default() -> bool:
    """True while nobody has chosen what "good enough to forward-test" means. Same reasoning
    as the limits: a shipped number is not the user's judgement."""
    r = load_config()["rules"]
    return all(r.get(k) == v for k, v in DEFAULT_CONFIG["rules"].items())


#: What onboarding asks once. Everything is optional; what matters is that the answers
#: are remembered, so a returning user is never interviewed twice.
PROFILE_FIELDS = ("experience", "frequency", "venue", "goal", "notes")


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


def set_limit(key: str, value) -> Dict[str, Any]:
    """Change one hard limit in config.yaml, keeping the user's other edits and comments out
    of harm's way by rewriting the file from the merged config."""
    return _set_section("limits", key, value)


def set_rule(key: str, value) -> Dict[str, Any]:
    """Change one pass rule. Moving one re-decides every strategy's verdict, which is the
    point: the rules are settings, not a readout."""
    return _set_section("rules", key, value)


def _set_section(section: str, key: str, value) -> Dict[str, Any]:
    p = config_path()
    user = (yaml.safe_load(p.read_text()) if p.exists() else {}) or {}
    user.setdefault(section, {})[key] = value
    p.write_text("# opentradingagents config. Hard limits here override every strategy.\n"
                 + yaml.safe_dump(_deep_merge(DEFAULT_CONFIG, user), sort_keys=False))
    return load_config()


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


# ---------------------------------------------------------------- journal

def read_journal() -> List[dict]:
    p = home() / "journal.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
