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

**The step never goes backward.** It is the furthest step really reached, and reaching a later
step makes the earlier ones done. A user who trades live but never set a goal is on Live, not
Setup; a user on paper or live whose latest backtest failed is on Paper or Live, not Backtest.
A missing goal, once past Setup, is a quiet ``hint``, never the step.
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


def _progress(p: Dict) -> float:
    """How far a paper track is toward ready, 0 to about 1, for picking the nearest one."""
    def frac(have, need):
        need = need or 0
        return 1.0 if need <= 0 else min(1.0, (have or 0) / need)
    return (frac(p.get("trades"), p.get("trades_need")) + frac(p.get("days"), p.get("days_need"))) / 2


def compute(onboarding: Dict[str, Any], stages: List[Dict],
            summary: Optional[List[Dict]] = None,
            connections: Optional[Dict[str, Any]] = None,
            positions: Optional[List[Dict]] = None,
            journeys: Optional[List[Dict]] = None,
            paper: Optional[List[Dict]] = None,
            attention: Optional[Dict[str, Any]] = None,
            first_ideas: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Where the user is on the one path, what is done, the next action, and who must do it.

    Read-only and side-effect free. The return shape is small and plain so the CLI can print it
    and the page can render it without re-deriving anything::

        {"goal": str, "goal_kind": str|None,
         "step": one of PATH, "actor": "you"|"agent",
         "says": a plain sentence,
         "hint": a quiet nudge (for example a missing goal once past Setup), or None,
         "command": the exact next CLI command, or None (a page/chat step),
         "page": where in the dashboard this happens,
         "cta": {"label", "view"} or None,   # only when the user must act
         "steps": [{"id","label","state": done|now|next|blocked}],
         "journeys": [...]}                   # the post-Live steps of any account, if any

    ``paper`` are the readiness rows for strategies on paper (from ``paper.readiness``):
    ``{"strategy","symbol","ready","trades","trades_need","days","days_need"}``. ``attention``
    are the live signals that need the user: ``{"approvals": int, "floored": [names], "killed":
    bool}``. ``first_ideas`` is ``first_run.for_next()``: the first ideas that are being tried, or the
    offer to find some that the user has not answered yet. All are worked out by the caller so this stays pure and never reads a venue.
    """
    # The example that came with the app is no step of the user's own: their path goes on as if it were not there.
    # Taken live it is not marked as one any more (``example.names``).
    examples = {s["strategy"] for s in stages or [] if s.get("example")}
    stages = [s for s in stages or [] if s["strategy"] not in examples]
    positions = positions or []
    connections = connections or {}
    paper = [p for p in paper or [] if p.get("strategy") not in examples]
    attention = attention or {}
    goal = onboarding.get("goal") or ""
    goal_kind = onboarding.get("goal_kind")

    # One "any" flag per step: the step is satisfied as soon as a single strategy has reached it,
    # so one success carries the whole path forward (a later unbuilt idea does not drag it back).
    setup_done = bool(onboarding.get("onboarded"))
    any_built = any(s.get("built") for s in stages)
    any_backtest = any(s.get("runs") for s in stages)
    any_pass = any(_passed(s) for s in stages)
    any_paper = any(s.get("stage") in ("paper", "live") for s in stages)
    # ``summary`` too: a strategy live on one market and on paper on another has one stage in
    # ``stages``, and that one may read paper.
    any_live = any(s.get("stage") == "live" for s in [*stages, *(summary or [])])

    # The step is the furthest one really reached, so it never goes backward: Live and Paper win
    # over any earlier gap (a failed latest backtest, a missing goal). Below them the order is the
    # first thing not yet done.
    if any_live:
        step = "live"
    elif any_paper:
        step = "paper"
    else:
        satisfied = {"setup": setup_done, "describe": any_built, "backtest": any_pass, "paper": False}
        step = next((k for k in ("setup", "describe", "backtest", "paper") if not satisfied[k]), "paper")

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
        if not any_paper:
            # Passed the backtest, not yet on paper: the agent's move is to run it on paper.
            pick = _pick(stages, lambda s: _passed(s) and s.get("stage") not in ("paper", "live")) or _pick(stages, _passed)
            command = _cmd_paper(pick)
            says = "A strategy passed. Your agent runs it on paper on today's prices, no money at risk."
        else:
            ready = [p for p in paper if p.get("ready")]
            if ready:
                nm = ready[0].get("strategy") or "A strategy"
                if goal_kind == "trade":
                    actor, page = "you", "desk"
                    cta = {"label": "Take it live", "view": "desk"}
                    says = f"{nm} is ready for real money. Take it live when you choose. You confirm first."
                else:
                    says = f"{nm} is ready. For your goal, paper is the finish line, so watch how it does."
            elif paper:
                p = max(paper, key=_progress)
                nm = p.get("strategy") or "It"
                says = (f"{nm}: {int(p.get('trades') or 0)} of {p.get('trades_need') or 0} trades, "
                        f"{int(p.get('days') or 0)} of {p.get('days_need') or 0} days on paper.")
            else:
                says = "Running on paper on today's prices, with no money at risk."
    else:  # live
        if attention.get("killed"):
            actor, page = "you", "trading"
            cta = {"label": "Review the kill switch", "view": "trading"}
            says = "Trading is stopped by the kill switch. Press Resume trading in the dashboard when you are ready."
        elif attention.get("floored"):
            actor, page = "you", "connections"
            nm = attention["floored"][0]
            cta = {"label": "Review your limits", "view": "connections"}
            says = f"{nm} is at its loss floor, so new trades there are paused. Check it before it goes on."
        elif attention.get("approvals"):
            actor, page = "you", "trading"
            n = int(attention["approvals"])
            cta = {"label": "Review approvals", "view": "trading"}
            says = f"{n} trade{'' if n == 1 else 's'} waiting for your approval."
        else:
            page = "positions" if positions else "desk"
            if positions:
                n = len(positions)
                says = f"Live. {n} position{'' if n == 1 else 's'} open, with your limits enforced in code."
            else:
                says = "Live and watching for the next signal. Paper keeps running underneath as a control."

    # The first ideas of Auto ideas: being tried now, or offered and not answered yet. Only before anything passed.
    if first_ideas and (step == "describe" or step == "backtest" and not first_ideas.get("ask")):
        actor, page, cta = "agent", "desk", None
        says, command = first_ideas["says"], first_ideas["command"]

    # A missing goal is part of Setup; once past it the goal is a quiet hint, never the step.
    hint = "Say what you are aiming for." if step != "setup" and not goal_kind else None

    # Per-step state for the dots: done before the current step, now on it, next for the one
    # after, future beyond that.
    cur = PATH.index(step)
    steps = []
    for i, k in enumerate(PATH):
        st = "done" if i < cur else "now" if i == cur else "next" if i == cur + 1 else "future"
        steps.append({"id": k, "label": _LABELS[k], "state": st})

    # The goal line is made from two numbers, never from words: the amount to make, before any account is connected, and the
    # total loss limit.
    return {"goal": goal, "goal_kind": goal_kind, "step": step, "actor": actor,
            "goal_make_usd": (onboarding.get("answers") or {}).get("goal_make_usd"),
            "floor_usd": (onboarding.get("answers") or {}).get("max_total_loss_usd"),
            "says": says, "hint": hint, "command": command, "page": page, "cta": cta,
            "trading": any_live, "steps": steps, "journeys": journeys or []}
