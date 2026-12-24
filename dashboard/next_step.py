"""What is next: one derivation of where the user is on the one path, shared everywhere.

OTA has a single path -- **Setup, Describe, Backtest, Paper, Live** -- and the goal is where
it starts and what it is measured against. Three places need to agree about where the user is
on it: the CLI (``opentradingagents next``), the Overview and the Desk. If each worked it out
on its own they would drift, so this module works it out once, from what already exists, and
all three read the result.

Nothing about progress is stored. Everything here is derived from the profile (the goal and
onboarding), the strategies and their runs (``stages``), what is deployed (``summary``), the
connections and the open positions. It never calls a venue: the optional post-Live journey of
an account (see ``adapters.BaseAdapter.journey``) is read from what the last account read saved
and passed in as ``journeys``, never fetched here.
"""
from typing import Any, Dict, List, Optional

#: The one path. Setup is the goal and the rest of onboarding; the other four are the product's
#: own stages (``deployments.STAGES``), with the goal in front of them.
PATH = ("setup", "describe", "backtest", "paper", "live")

_LABELS = {"setup": "Setup", "describe": "Describe", "backtest": "Backtest",
           "paper": "Paper", "live": "Live"}


def _passed(s: Dict) -> bool:
    return (s.get("latest_run") or {}).get("verdict") == "pass"


def _pick(stages: List[Dict], want) -> Optional[Dict]:
    """The first strategy matching ``want``, preferring one with a market to name."""
    hits = [s for s in stages if want(s)]
    hits.sort(key=lambda s: (0 if s.get("markets") else 1, s.get("strategy") or ""))
    return hits[0] if hits else None


def _first_symbol(s: Optional[Dict]) -> Optional[str]:
    if not s:
        return None
    mk = s.get("markets") or []
    return mk[0] if mk else None


def _cmd_backtest(s: Optional[Dict]) -> Optional[str]:
    if not s:
        return None
    sym = _first_symbol(s)
    base = f"opentradingagents backtest {s['strategy']}"
    return f"{base} --symbol {sym}" if sym else base


def _cmd_paper(s: Optional[Dict]) -> Optional[str]:
    if not s:
        return None
    sym = _first_symbol(s)
    base = f"opentradingagents promote {s['strategy']}"
    return f"{base} --symbol {sym}" if sym else base


def compute(onboarding: Dict[str, Any], stages: List[Dict],
            summary: Optional[List[Dict]] = None,
            connections: Optional[Dict[str, Any]] = None,
            positions: Optional[List[Dict]] = None,
            journeys: Optional[List[Dict]] = None) -> Dict[str, Any]:
    """Where the user is on the one path, what is done, the next action, and who must do it.

    Read-only and side-effect free. The return shape is small and plain so the CLI can print it
    and the page can render it without re-deriving anything::

        {"goal": str, "goal_kind": str|None,
         "step": one of PATH, "actor": "you"|"agent",
         "says": a plain sentence,
         "command": the exact next CLI command, or None (a page/chat step),
         "page": where in the dashboard this happens,
         "cta": {"label", "view"} or None,   # only when the user must act
         "steps": [{"id","label","state": done|now|next|blocked}],
         "journeys": [...]}                   # the post-Live steps of any account, if any
    """
    stages = stages or []
    positions = positions or []
    connections = connections or {}
    goal = onboarding.get("goal") or ""
    goal_kind = onboarding.get("goal_kind")

    # One "any" flag per step: the step is satisfied as soon as a single strategy has reached it,
    # so one success carries the whole path forward (a later unbuilt idea does not drag it back).
    setup_done = bool(onboarding.get("onboarded"))
    any_built = any(s.get("built") for s in stages)
    any_backtest = any(s.get("runs") for s in stages)
    any_pass = any(_passed(s) for s in stages)
    any_paper = any(s.get("stage") in ("paper", "live") for s in stages)
    any_live = any(s.get("stage") == "live" for s in stages)
    satisfied = {"setup": setup_done, "describe": any_built, "backtest": any_pass,
                 "paper": any_paper, "live": any_live}

    # The current step is the first that is not satisfied; if all are, the path is complete and
    # the current step is Live (the steady state).
    step = next((k for k in PATH if not satisfied[k]), "live")

    actor, command, page, cta = "agent", None, "desk", None

    if step == "setup":
        actor, page = "you", "overview"
        command = "opentradingagents profile"
        if not goal_kind:
            says = "Tell your agent what you want to do here. Everything starts from your goal."
        else:
            n = len(onboarding.get("missing") or [])
            left = "one more answer" if n == 1 else f"{n} more answers"
            says = f"Finish setting up: {left} and your agent can begin."
    elif step == "describe":
        page, command = "desk", None
        if goal_kind == "test":
            says = "Tell your agent your idea in the chat and it writes it up as a strategy."
        elif goal_kind == "learn":
            says = "Ask your agent to build a first strategy so you can watch it work."
        else:
            says = "Ask your agent to build a strategy for your goal. Describe it in the chat."
    elif step == "backtest":
        pick = _pick(stages, lambda s: s.get("built") and not _passed(s)) or _pick(stages, lambda s: s.get("built"))
        command = _cmd_backtest(pick)
        if any_backtest and not any_pass:
            says = "Nothing has passed the rules yet. Your agent tunes this idea or tries another."
        else:
            says = "Your agent backtests the idea against years of past data, with costs on."
    elif step == "paper":
        pick = _pick(stages, lambda s: _passed(s) and s.get("stage") not in ("paper", "live")) or _pick(stages, _passed)
        command = _cmd_paper(pick)
        says = "A strategy passed. Your agent runs it on paper on today's prices, no money at risk."
    else:  # live
        if not any_live:
            # On paper, not yet live. For learn and test that is the finish line; for trade it is
            # the user's move (connect an account, then take a proven strategy live).
            if goal_kind == "trade":
                actor = "you"
                if not connections:
                    page = "connections"
                    cta = {"label": "Connect an account", "view": "connections"}
                    says = ("When a paper strategy has proved itself, connect an account to trade "
                            "it. You do that yourself, with your own login.")
                else:
                    says = ("When a paper strategy has proved itself, tell your agent to take it "
                            "live. You confirm before anything trades.")
            else:
                says = "It is running on paper. For your goal that is the finish line -- watch how it does."
        else:
            page = "positions" if positions else "desk"
            if positions:
                n = len(positions)
                says = f"Live. {n} position{'' if n == 1 else 's'} open, with your limits enforced in code."
            else:
                says = "Live and watching for the next signal. Paper keeps running underneath as a control."

    # Per-step state for the dots: done before the current step, now on it, next for the one
    # after, future beyond that.
    cur = PATH.index(step)
    steps = []
    for i, k in enumerate(PATH):
        st = "done" if i < cur else "now" if i == cur else "next" if i == cur + 1 else "future"
        steps.append({"id": k, "label": _LABELS[k], "state": st})

    return {"goal": goal, "goal_kind": goal_kind, "step": step, "actor": actor,
            "says": says, "command": command, "page": page, "cta": cta,
            "trading": any_live, "steps": steps, "journeys": journeys or []}
