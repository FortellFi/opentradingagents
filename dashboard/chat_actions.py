"""The fixed list of actions the user's agent may ask for through the dashboard chat, and the
rules that say, for one action on one target, whether it runs, asks the user, or is refused.

Only actions that the dashboard can really gate are listed. Reading the account, building a
strategy and running a backtest are NOT here: the agent does those in its own session, which is
out of scope, so a switch for them would do nothing. Every action below changes money state.

The permission model follows Claude and ChatGPT tool permissions: one row per action with
"Always allow" / "Ask each time" / "Never", and one group control for all write actions that
reads "Custom" when the rows differ. An action that can use money has NO row-wide "Always allow":
its row is "Ask each time" or "Never", plus a list of accounts the user allowed by name. An
account is known by its name, practice or real money, and the moment it was connected, so a grant
on practice never covers real money, and one connection removed and added again starts with none.

This guards a well-behaved agent on the user's own computer. It is not a lock: a program running
as the user could edit the files or call the normal commands.

Everything here fails closed: an unknown action, an unknown field, a field given twice, two
fields that name different accounts, an account that cannot be found or read, or a broken
permissions file all mean "refuse" or "ask", never "run". The engine is imported lazily, so this
module stays importable on its own.
"""
import hashlib
import math
import re
import time
from typing import Any, Dict, List, Optional

ALLOW, ASK, NEVER = "allow", "ask", "never"
GROUP_WRITE = "write"


class Refused(ValueError):
    """A request that is refused before anything is asked or run. Its text is plain words for the
    agent to pass on."""


def _a(kind, label, *, money, reduces, default, allowed, required, real_confirm=False,
       agent_runs=True, grantable=None, mode_word=""):
    return {"kind": kind, "label": label, "money": money, "reduces": reduces, "default": default,
            "allowed": frozenset(allowed), "required": frozenset(required),
            "real_confirm": real_confirm, "agent_runs": agent_runs,
            # a money action may be allowed per account; raise_limit may not, it always asks
            "grantable": money if grantable is None else grantable,
            "can_always": (not money) or (money if grantable is None else grantable),
            "mode_word": mode_word, "group": GROUP_WRITE}


_SS = ("strategy", "symbol")
_SSC = ("strategy", "symbol", "connection")

#: The fixed catalogue, ordered low risk to high risk. ``reduces`` marks an action that lowers
#: risk; it still respects the user's own setting. ``money`` marks an action that can use money:
#: it has no row-wide "Always allow". ``real_confirm`` asks one more confirmation on real money.
#: "Raise a limit" can never be "Always allow": the agent cannot loosen a limit, so a raise always
#: shows the box and runs in the dashboard with its own loosening confirmation.
ACTIONS: List[Dict[str, Any]] = [
    _a("start_paper", "Start a paper run", money=False, reduces=False, default=ALLOW,
       allowed=_SS, required=_SS, mode_word="Paper: no real money"),
    _a("stop_paper", "Stop a paper run", money=False, reduces=True, default=ALLOW,
       allowed=_SS, required=_SS, mode_word="Paper run removed"),
    _a("trading_off", "Switch trading off", money=False, reduces=True, default=ALLOW,
       allowed=_SSC, required=_SS, mode_word="Off: opens no new trades"),
    _a("tighten_limit", "Tighten a limit", money=False, reduces=True, default=ALLOW,
       allowed=("limits",), required=("limits",), mode_word="Limit made stricter"),
    _a("turn_on_ask", "Turn on Ask-first trading", money=True, reduces=False, default=ASK,
       allowed=_SSC, required=_SS, mode_word="Ask first: each trade waits for you"),
    _a("turn_on_auto", "Turn on Auto trading", money=True, reduces=False, default=ASK,
       allowed=_SSC, required=_SS, real_confirm=True, mode_word="Auto: trades with no box"),
    _a("take_live", "Take a strategy live", money=True, reduces=False, default=ASK,
       allowed=_SSC, required=_SS, real_confirm=True, mode_word="Live, Ask first: each trade waits for you"),
    _a("raise_limit", "Raise a limit", money=True, reduces=False, default=ASK,
       allowed=("limits",), required=("limits",), agent_runs=False, grantable=False,
       mode_word="Limit loosened"),
]
BY_KIND: Dict[str, Dict[str, Any]] = {a["kind"]: a for a in ACTIONS}
KINDS: List[str] = [a["kind"] for a in ACTIONS]
#: the money actions that may be allowed per account
GRANTABLE: List[str] = [a["kind"] for a in ACTIONS if a["grantable"]]

#: How many actions one user message may lead to, asked or run, in all.
MAX_PER_MESSAGE = 3


def default_perms() -> Dict[str, str]:
    """The setting each row starts at."""
    return {a["kind"]: a["default"] for a in ACTIONS}


def modes_for(kind: str) -> List[str]:
    """The settings a row may take. An action that can use money has no row-wide Always allow."""
    return [ASK, NEVER] if BY_KIND[kind]["money"] else [ALLOW, ASK, NEVER]


def all_ask() -> Dict[str, str]:
    return {k: ASK for k in KINDS}


def clean_perms(perms: Any) -> Dict[str, str]:
    """A stored permissions map made safe. A row that is not stored starts at its default; a row
    stored with a value it may not take (a money row at "allow" from an older version, a typo)
    becomes "Ask each time", never its default and never "allow". A map that is not a map at all
    means every row asks."""
    if not isinstance(perms, dict):
        return all_ask()
    out = {}
    for a in ACTIONS:
        k = a["kind"]
        if k not in perms:
            out[k] = a["default"]
        else:
            out[k] = perms[k] if perms[k] in modes_for(k) else ASK
    return out


_ID = re.compile(r"[0-9a-f]{16}$")


def clean_grants(grants: Any) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Stored per-account grants made safe: ``{kind: {account_id: {name, real, added}}}``, only for
    a money kind that may be allowed per account and a well-formed account id. Anything else is
    dropped, so a damaged entry never allows anything."""
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    if not isinstance(grants, dict):
        return out
    for kind, accts in grants.items():
        if kind not in GRANTABLE or not isinstance(accts, dict):
            continue
        keep = {}
        for aid, info in accts.items():
            if isinstance(aid, str) and _ID.match(aid) and isinstance(info, dict) \
                    and isinstance(info.get("name"), str) and info.get("real") in (True, False):
                keep[aid] = {"name": info["name"][:64], "real": info["real"],
                             "added": float(info.get("added") or 0) if _is_num(info.get("added")) else 0.0}
        if keep:
            out[kind] = keep
    return out


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# ---------------------------------------------------------------- accounts

def is_real(conn: Any) -> bool:
    """Real money unless the connection says, in so many words, that it is practice. A missing or
    odd ``testnet`` counts as real money."""
    return not (isinstance(conn, dict) and conn.get("testnet") is True)


def account_id(name: str, conn: Dict[str, Any]) -> str:
    """The identity a per-account grant is remembered under: the name, practice or real money, the
    kind of connection and the moment it was connected. So a grant on practice never covers real
    money, and a connection removed and added again under the same name starts with no grant."""
    c = conn if isinstance(conn, dict) else {}
    parts = [str(name), "real" if is_real(c) else "practice", str(c.get("kind") or ""),
             str(c.get("exchange") or c.get("adapter") or ""), str(c.get("added_at") or "")]
    behind = _account_behind(name)
    raw = "|".join(parts + ([behind] if behind else []))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _account_behind(name: str) -> str:
    """Which account the connection trades now, once it has had more than one (accounts.py): an
    evaluation that ended and the next one share a connection, and what was allowed on the first is
    not allowed on the second. A record that cannot be read matches nothing that was allowed."""
    from . import accounts as acc
    try:
        data = acc.load(strict=True)
        mine = [a for a in (data.get("accounts") or {}).values() if a.get("connection") == name]
        return str(acc.current(name, data) or "none") if len(mine) > 1 else ""
    except Exception:  # noqa: BLE001 - fail closed
        return "unreadable"


def accounts(conns: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The connected accounts, each with its id and its real-money flag, for the settings list."""
    out = []
    for name, c in sorted((conns or {}).items()):
        out.append({"name": name, "id": account_id(name, c), "real": is_real(c),
                    "venue": venue_word(c)})
    return out


def venue_word(conn: Any) -> str:
    c = conn if isinstance(conn, dict) else {}
    return str(c.get("exchange") or c.get("adapter") or c.get("kind") or "unknown")


# ---------------------------------------------------------------- the request

#: a strategy name (kebab), the same rule the chat uses for page context
_STRAT = re.compile(r"[a-z0-9][a-z0-9-]{0,48}$")
#: a market symbol: letters and digits, with the few separators venues use
_SYM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,31}$")
_NUM = re.compile(r"\d{1,15}(\.\d{1,8})?$")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")

#: the fields `chat do` may carry. connection, venue and account all name the one connection
_KNOWN = ("strategy", "symbol", "connection", "venue", "account", "limits")
_CONN_ALIASES = ("connection", "venue", "account")
#: never taken from the agent: only the user, in the box, can say these
_USER_ONLY = {"anyway": "Only the user can choose to go past a practice run that is not ready, "
                        "with the tick in the box. Ask without it.",
              "approval": "Taking a strategy live always starts on Ask first. To trade on Auto, "
                          "ask for turn_on_auto after it is live."}
#: the loss floor is the one limit this chat never sets or loosens
FLOOR = "max_total_loss_usd"

LIMIT_WORDS = {
    "max_total_loss_usd": "Total loss floor", "max_daily_loss_usd": "Daily loss limit",
    "max_risk_per_trade_usd": "Most risk per trade", "max_open_positions": "Open positions at most",
    "max_notional_usd": "Position size at most", "max_orders_per_hour": "Orders an hour at most",
    "max_open_risk_usd": "Open risk at most", "max_same_side_positions": "Same side positions at most",
}


def _numeric_limit_keys() -> List[str]:
    from . import state
    return [k for k, d in state.LIMIT_DIRECTION.items() if d != "subset"]


def _one(raw: Dict[str, Any], key: str) -> Optional[str]:
    v = raw.get(key)
    vals = v if isinstance(v, (list, tuple)) else [v]
    vals = [x for x in vals if x is not None]
    if len(vals) > 1:
        raise Refused(f"`{key}` was given more than once. Give it once.")
    if not vals:
        return None
    if not isinstance(vals[0], str):
        raise Refused(f"`{key}` must be text")
    s = vals[0].strip()
    if _CTRL.search(s):
        raise Refused(f"`{key}` has characters that are not allowed")
    return s or None


def _limits(raw_limits: Any, kind: str) -> Dict[str, Any]:
    items = raw_limits if isinstance(raw_limits, (list, tuple)) else [raw_limits]
    items = [x for x in items if x is not None]
    known = _numeric_limit_keys()
    out: Dict[str, Any] = {}
    for item in items:
        if not isinstance(item, str) or "=" not in item:
            raise Refused("a limit is given as KEY=VALUE, for example max_daily_loss_usd=50")
        k, _, v = item.partition("=")
        k, v = k.strip(), v.strip()
        if k not in known:
            raise Refused(f"unknown limit {k!r}. One of: {', '.join(known)}")
        if k in out:
            raise Refused(f"the limit {k} was given more than once. Give it once.")
        if not _NUM.match(v):
            raise Refused(f"{k} must be a number, 0 or more, not {v!r}")
        num = float(v)
        if not math.isfinite(num):
            raise Refused(f"{k} must be a finite number")
        out[k] = int(num) if num == int(num) and abs(num) < 1e15 else num
    if kind == "raise_limit" and FLOOR in out:
        raise Refused("the total loss floor is never set or loosened from the chat. The user "
                      "changes it in the dashboard (Connections, Limits).")
    return out


def clean_request(kind: Any, raw: Dict[str, Any]) -> Dict[str, Any]:
    """The agent's request, checked field by field. An unknown action or field, a field given
    twice, a field that does not apply to this action, a missing one, or two fields that name
    different connections are refused here, not ignored."""
    if not isinstance(kind, str) or kind not in BY_KIND:
        raise Refused(f"unknown action {kind!r}. One of: {', '.join(KINDS)}")
    a = BY_KIND[kind]
    raw = {k: v for k, v in (raw or {}).items() if v not in (None, [], (), False, "")}
    for k in raw:
        if k in _USER_ONLY:
            raise Refused(_USER_ONLY[k])
        if k not in _KNOWN:
            raise Refused(f"unknown field {k!r} for {a['label']}")
    out: Dict[str, Any] = {}
    names = {c: _one(raw, c) for c in _CONN_ALIASES}
    given = {v for v in names.values() if v}
    if len(given) > 1:
        raise Refused("the connection, venue and account fields name different connections "
                      f"({', '.join(sorted(given))}). Name one connection.")
    if given:
        out["connection"] = given.pop()
        if len(out["connection"]) > 64:
            raise Refused("the connection name is too long")
    strat, sym = _one(raw, "strategy"), _one(raw, "symbol")
    if strat is not None:
        if not _STRAT.match(strat):
            raise Refused(f"{strat!r} is not a strategy name (lowercase letters, digits and dashes)")
        out["strategy"] = strat
    if sym is not None:
        if not _SYM.match(sym):
            raise Refused(f"{sym!r} is not a market symbol")
        out["symbol"] = sym.upper()
    if raw.get("limits") is not None:
        lim = _limits(raw["limits"], kind)
        if lim:
            out["limits"] = lim
    for k in out:
        if k not in a["allowed"]:
            raise Refused(f"`{k}` does not apply to {a['label']}")
    missing = [k for k in sorted(a["required"]) if k not in out]
    if missing:
        raise Refused(f"{a['label']} needs: {', '.join(missing)}")
    return out


# ---------------------------------------------------------------- the target

def _named(conns: Dict[str, Any], name: str) -> Dict[str, Any]:
    if name in conns:
        return conns[name]
    near = [n for n in conns if n.lower() == name.lower()]
    hint = f" Did you mean {near[0]!r}?" if near else (f" Connected: {', '.join(sorted(conns))}." if conns else "")
    raise Refused(f"no connection is named {name!r}.{hint} Nothing was done.")


def _live_rows(deps: List[Dict[str, Any]], strat: str, sym: str) -> List[Dict[str, Any]]:
    return [d for d in deps if isinstance(d, dict) and d.get("strategy") == strat
            and str(d.get("symbol") or "").upper() == sym and d.get("mode") == "live"]


def _paper_row(deps, strat, sym):
    return next((d for d in deps if isinstance(d, dict) and d.get("strategy") == strat
                 and str(d.get("symbol") or "").upper() == sym and d.get("mode") == "paper"), None)


def resolve_target(kind: str, fields: Dict[str, Any], conns: Any, deps: Any) -> Dict[str, Any]:
    """The ONE thing this action acts on, found before anything is asked or run: a paper run, the
    limits, or one connection. The same target is used to look up the permission, to fill the box,
    to snapshot what the user saw, and to run the action. When the agent names no connection, the
    one the engine would use is found and shown; when that is not clear, it is refused. A
    connection that cannot be found is refused, never guessed."""
    if not isinstance(conns, dict) or not isinstance(deps, list):
        raise Refused("the connections or the running strategies could not be read, so nothing was done")
    a = BY_KIND[kind]
    strat, sym = fields.get("strategy"), fields.get("symbol")
    if kind in ("tighten_limit", "raise_limit"):
        keys = sorted((fields.get("limits") or {}))
        return {"scope": "limits", "key": "limits:" + ",".join(keys), "connection": None, "id": None,
                "real": None, "all_accounts": True}
    base = {"strategy": strat, "symbol": sym}
    if kind == "start_paper":
        return {**base, "scope": "paper", "key": f"{strat}:{sym}", "connection": None, "id": None, "real": None}
    if kind == "stop_paper":
        if _live_rows(deps, strat, sym):
            raise Refused(f"{strat} on {sym} also has a live deployment. Stopping a paper run "
                          "here touches paper only, so it was refused. Switch trading off first, "
                          "or remove it in the dashboard.")
        if _paper_row(deps, strat, sym) is None:
            raise Refused(f"{strat} is not running on paper on {sym}")
        return {**base, "scope": "paper", "key": f"{strat}:{sym}", "connection": None, "id": None, "real": None}
    live = _live_rows(deps, strat, sym)
    name = fields.get("connection")
    if kind == "trading_off":
        on = [d for d in live if d.get("approval") != "off"]
        if name:
            c = _named(conns, name)
            if not any(d.get("venue") == name for d in on):
                raise Refused(f"{strat} on {sym} is not trading on {name}, so there is nothing to switch off")
            return {**base, "scope": "connection", "key": f"{strat}:{sym}@{account_id(name, c)}",
                    "connection": name, "id": account_id(name, c), "real": is_real(c),
                    "venue": venue_word(c)}
        if not on:
            raise Refused(f"{strat} on {sym} is not trading on any account, so there is nothing to switch off")
        venues = sorted({str(d.get("venue")) for d in on})
        return {**base, "scope": "all_live", "key": f"{strat}:{sym}@*", "connection": None, "id": None,
                "real": None, "all": venues}
    # the money actions on one connection: turn_on_ask, turn_on_auto, take_live
    if not conns:
        raise Refused("no account is connected. The user connects one in the dashboard first.")
    if name:
        c = _named(conns, name)
    else:
        venues = sorted({str(d.get("venue")) for d in live})
        if len(venues) > 1:
            raise Refused(f"{strat} on {sym} is on more than one account ({', '.join(venues)}). Name one connection.")
        if len(venues) == 1:
            name = venues[0]
        elif len(conns) == 1:
            name = next(iter(conns))
        else:
            raise Refused(f"name a connection: {', '.join(sorted(conns))}")
        if name not in conns:
            raise Refused(f"{strat} on {sym} is on {name!r}, which is not connected now. Nothing was done.")
        c = conns[name]
    if kind in ("turn_on_ask", "turn_on_auto") and not any(d.get("venue") == name for d in live):
        raise Refused(f"{strat} on {sym} is not live on {name} yet. Ask for take_live first, which "
                      "checks the practice run.")
    aid = account_id(name, c)
    # every live run of it that its own switch-off rule stopped, on any account: see resolve()
    stopped = [{"venue": d.get("venue"), "at": (d["switched_off"] or {}).get("at"), "reason": (d["switched_off"] or {}).get("reason")}
               for d in live if d.get("switched_off")]
    return {**base, "scope": "connection", "key": f"{strat}:{sym}@{aid}", "connection": name, "stopped": stopped,
            "id": aid, "real": is_real(c), "venue": venue_word(c), "named": bool(fields.get("connection")),
            "money": a["money"]}


#: the actions that start something, so the exact rules that would run are part of what is asked
RUNS_RULES = ("start_paper", "turn_on_ask", "turn_on_auto", "take_live")


def rules(kind: str, fields: Dict[str, Any], target: Dict[str, Any], deps: Any,
          cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The version of the strategy this action would run, and its settings: the files for a paper
    start, the locked copy of the live row, or of the paper row a new live row starts from. None for
    an action that starts nothing. Refused when that version cannot be read."""
    if kind not in RUNS_RULES:
        return None
    from . import versions
    strat, sym = fields.get("strategy"), fields.get("symbol")
    if kind == "start_paper":
        fp, s, err = versions.current(strat)
    else:
        items = deps if isinstance(deps, list) else []
        row = versions.row_for(strat, sym, "live", (target or {}).get("connection"), items=items)
        if row is None and kind == "take_live":
            row = versions.row_for(strat, sym, "paper", items=items)
            if row is None:
                raise Refused(f"{strat} has not run on paper on {sym} yet. Ask for start_paper first "
                              "and let it run.")
        r = versions.for_row(row, cfg) if row else {}
        fp, s, err = r.get("fingerprint"), r.get("strategy"), r.get("problem")
    if s is None or not fp:
        raise Refused(f"the rules of {strat} could not be read ({err or 'no version was found'}), so nothing was done")
    return {"id": fp, "version": s.version, "risk_per_trade_pct": (s.risk or {}).get("risk_per_trade_pct")}


#: EVERYTHING A YES IS BOUND TO, in the order it is compared, with the words for "this is not what it
#: was". A yes is an answer in the box, or an "always allow" at the moment the action is asked for.
#: :func:`bound_to` reads it from the disk, :func:`changed` compares it, and :func:`_last_look` does
#: both once more under the engine's lock, right before anything is written. Two more parts are added
#: when the action is asked for (``chat.request``): ``until``, when a yes ends, and ``run``, the record
#: that lets it be used once.
BOUND = (
    ("kind", "the action is not the one that was allowed"),
    ("strategy", "the strategy is not the one that was allowed"),
    ("market", "the market is not the one that was allowed"),
    ("connection", "the connection is not the one that was allowed"),
    ("account", "the account changed"),                 # its name, practice or real money, when it was
                                                        # connected, and which account trades behind it
    ("accounts", "the accounts it trades on changed"),  # for "switch trading off" with no account named
    ("mode", "the mode is not the one that was allowed"),        # paper, ask, auto, off
    ("asked", "the values are not the ones that were allowed"),  # for a limit: which one, and to what
    ("stopped", "its switch-off rule stopped it, or its live runs changed"),   # every live row, by account
    ("row", "it was switched on, off or removed"),      # the one row this starts or switches
    ("version", "the strategy's rules changed"),        # the exact copy that would run
    ("risk", "the risk per trade changed"),
    ("limits", "the limits changed"),
)
_MODE = {"start_paper": "paper", "stop_paper": "no paper", "trading_off": "off", "turn_on_ask": "ask",
         "turn_on_auto": "auto", "take_live": "ask", "tighten_limit": "limits", "raise_limit": "limits"}


def bound_to(kind: str, fields: Dict[str, Any], target: Dict[str, Any], deps: Any, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """What a yes to this action is bound to (``BOUND``), as it stands now."""
    f, t = fields or {}, target or {}
    out: Dict[str, Any] = {
        "kind": kind, "strategy": f.get("strategy"), "market": f.get("symbol"), "connection": t.get("connection"),
        "account": t.get("id"), "accounts": t.get("all"), "mode": _MODE.get(kind), "asked": f.get("limits"),
        "limits": numeric_limits(cfg.get("limits")), "stopped": None, "row": None, "version": None, "risk": None}
    if kind in RUNS_RULES:
        r = rules(kind, f, t, deps, cfg) or {}
        out.update(version=r.get("id"), risk=r.get("risk_per_trade_pct"))
    if kind in RUNS_RULES and kind != "start_paper":
        live = _live_rows(deps if isinstance(deps, list) else [], f.get("strategy"), f.get("symbol"))
        out["stopped"] = sorted([str(d.get("venue")), str(d.get("account") or ""), (d.get("switched_off") or {}).get("at") or 0]
                                for d in live)
        row = next((d for d in live if d.get("venue") == t.get("connection")), None)
        out["row"] = row and {"approval": row.get("approval"), "since": row.get("since")}
    return out


def changed(approved: Any, now: Any) -> Optional[str]:
    """The first thing of ``BOUND`` that is not as it was, in plain words, or None when all of it is."""
    if not isinstance(approved, dict) or not isinstance(now, dict):
        return "the account changed, or what was allowed could not be read"
    for key, words in BOUND:
        if approved.get(key) != now.get(key):
            if key == "stopped" and _newly_stopped(approved.get(key), now.get(key)):
                return "its switch-off rule stopped it meanwhile"
            return words
    return None


def _newly_stopped(was: Any, now: Any) -> bool:
    before = {(v, a): at for v, a, at in was or []}
    return any(at and at != before.get((v, a)) for v, a, at in now or [])


#: a version as strategy.md writes it.#: a version as strategy.md writes it. It is text from a file, so only a plain one is shown
_VER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,15}$")


def _rules_word(info: Dict[str, Any]) -> str:
    ver, fp = str(info.get("version") or ""), str(info.get("id") or "")
    return (f" v{ver}" if _VER.match(ver) else "") + (f" ({fp[:8]})" if fp else "")


def numeric_limits(limits: Any) -> Dict[str, Any]:
    """The limits block as it matters for a snapshot: every value, so a change to any is seen."""
    return dict(limits) if isinstance(limits, dict) else {}


# ---------------------------------------------------------------- the decision

def resolve(perms: Any, grants: Any, kind: str, target: Optional[Dict[str, Any]]) -> str:
    """For one action on one target, one of "run", "ask" or "refuse".

    A "Never" row refuses. A row that cannot use money runs on "Always allow" and asks on "Ask each
    time" (a lowering action included: the user's choice is respected). A money action runs with
    no box only on an account the user allowed by name, and never when the strategy's own
    switch-off rule stopped it on that market; everything else asks."""
    if kind not in BY_KIND:
        return "refuse"
    row = clean_perms(perms)[kind]
    if row == NEVER:
        return "refuse"
    a = BY_KIND[kind]
    if not a["money"]:
        return "run" if row == ALLOW else "ask"
    if (target or {}).get("stopped"):
        return "ask"     # its own rule switched it off: only the user, asked now, starts it again
    aid = (target or {}).get("id")
    if a["grantable"] and aid and aid in clean_grants(grants).get(kind, {}):
        return "run"
    return "ask"


def group_state(perms: Any, grants: Any) -> str:
    """The group control: "allow", "ask" or "never" when the rows agree, else "custom".

    "Always allow" for the group means every row that cannot use money is Always allow, every money
    row asks, and the money actions are allowed on the same accounts (at least one). "Ask each
    time" means every row asks and no account is allowed."""
    p, g = clean_perms(perms), clean_grants(grants)
    modes = set(p.values())
    if modes == {NEVER}:
        return NEVER
    if modes == {ASK} and not g:
        return ASK
    plain = [a["kind"] for a in ACTIONS if not a["money"]]
    money = [a["kind"] for a in ACTIONS if a["money"]]
    sets = [frozenset(g.get(k, {})) for k in GRANTABLE]
    if all(p[k] == ALLOW for k in plain) and all(p[k] == ASK for k in money) \
            and sets and sets[0] and all(s == sets[0] for s in sets):
        return ALLOW
    return "custom"


def group_covers() -> Dict[str, List[str]]:
    """What the group "Always allow" covers, by name, for its one confirmation."""
    return {"plain": [a["label"] for a in ACTIONS if not a["money"]],
            "per_account": [a["label"] for a in ACTIONS if a["grantable"]],
            "always_asks": [a["label"] for a in ACTIONS if a["money"] and not a["grantable"]]}


def needs_real_confirm(kind: str, choice: str, real: Optional[bool]) -> bool:
    """One more confirmation on real money: for Auto and for taking live, and for any per-account
    "Always allow" on real money."""
    if real is not True or choice not in ("allow_once", "always"):
        return False
    a = BY_KIND.get(kind) or {}
    return bool(a.get("real_confirm")) or (choice == "always" and bool(a.get("grantable")))


# ---------------------------------------------------------------- the box

def _when(at: Any) -> str:
    return time.strftime("%d %b %Y %H:%M UTC", time.gmtime(at)) if _is_num(at) and 0 < at < 1e11 else "at an unknown time"


def _plain(text: Any) -> str:
    """One short line of text from a file, for a row of the box."""
    return " ".join(_CTRL.sub(" ", str(text or "")).split())[:160].rstrip(".")


def _money(v) -> str:
    if not _is_num(v):
        return "not set"
    return f"${v:,.0f}" if float(v) == int(v) else f"${v:,.2f}"


def _limit_text(k: str, v: Any) -> str:
    if v is None:
        return "off"
    if k.endswith("_usd"):
        return _money(v)
    return f"{v:g}" if _is_num(v) else str(v)


def _limits_rows(limits: Dict[str, Any]) -> List[List[str]]:
    rows = []
    for k in ("max_total_loss_usd", "max_daily_loss_usd", "max_risk_per_trade_usd",
              "max_open_positions", "max_notional_usd"):
        if limits.get(k) is not None:
            rows.append([LIMIT_WORDS[k], _limit_text(k, limits.get(k)), ""])
    return rows


def _now_on(deps, strat, sym, name) -> str:
    paper = _paper_row(deps, strat, sym) is not None
    live = [d for d in _live_rows(deps, strat, sym) if name is None or d.get("venue") == name]
    words = {"ask": "Ask first", "auto": "Auto", "off": "off"}
    parts = ["paper on" if paper else "paper off"]
    if live:
        parts += [f"live {words.get(d.get('approval'), str(d.get('approval')))} on {d.get('venue')}" for d in live]
    else:
        parts.append("not live" + (f" on {name}" if name else ""))
    return ", ".join(parts)


def box_view(p: Dict[str, Any], conns: Any, deps: Any, limits: Dict[str, Any],
             rules_now: Optional[Dict[str, Any]] = None,
             ready: Optional[Dict[str, Any]] = None, cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The box the user sees, built from the dashboard's own data, never from the agent's text
    beyond which strategy, market, account and limit it named. ``blocked`` says why the stored
    request can no longer run as it was asked (the account or the limits changed, or it no longer
    applies); a blocked box offers only "Don't allow"."""
    kind = p.get("kind")
    a = BY_KIND.get(kind) or {}
    f = p.get("fields") or {}
    t = p.get("target") or {}
    snap = p.get("snapshot") or {}
    rows: List[List[str]] = []
    blocked = None
    try:
        cur = resolve_target(kind, f, conns, deps)
        try:
            why = changed(snap, bound_to(kind, f, cur, deps, {"limits": limits} if cfg is None else cfg))
        except Refused as e:
            why = str(e)
        if why:
            blocked = f"This cannot run any more: {why} since your agent asked. Ask again."
    except Refused as e:
        blocked = f"This can no longer run as asked: {e}"
    strat, sym = f.get("strategy"), f.get("symbol")
    rows.append(["Mode", a.get("mode_word", ""), ""])
    if t.get("scope") == "connection":
        rows.append(["Account", f"{t.get('connection')} ({'real money' if t.get('real') else 'practice'})",
                     "real" if t.get("real") else ""])
        rows.append(["Venue", str(t.get("venue") or "unknown"), ""])
        if a.get("money") and not t.get("named"):
            rows.append(["Picked", "your agent named no account; this is the one it would use", "warn"])
    elif t.get("scope") == "all_live":
        rows.append(["Accounts", ", ".join(t.get("all") or []), ""])
    elif t.get("scope") == "paper":
        rows.append(["Account", "none: paper only", ""])
    if strat:
        info = rules_now or {}
        rows.append(["Strategy", strat + _rules_word(info), ""])
        rows.append(["Market", str(sym), ""])
        rows.append(["Now", _now_on(deps if isinstance(deps, list) else [], strat, sym, t.get("connection")), ""])
        for off in t.get("stopped") or []:
            here = off.get("venue") == t.get("connection")   # a yes starts its count again (switchoff.rearm)
            rows.append(["Switched off", f"by its own rule on {off.get('venue')}, {_when(off.get('at'))}: "
                         f"{_plain(off.get('reason')) or 'no reason was saved'}. " + (
                             "Allowing this lets it trade again and starts that rule's count from now" if here else
                             f"Allowing this lets it trade on {t.get('connection')} all the same"), "warn"])
        if a.get("money"):
            pct = info.get("risk_per_trade_pct")
            cap = (limits or {}).get("max_risk_per_trade_usd")
            risk = (f"{pct:g}% of the account" if _is_num(pct) else "not known")
            if cap is not None:
                risk += f", at most {_money(cap)}"
            rows.append(["Risk per trade", risk, ""])
    if kind in ("tighten_limit", "raise_limit"):
        for k, v in (f.get("limits") or {}).items():
            old = (limits or {}).get(k)
            rows.append([LIMIT_WORDS.get(k, k), f"{_limit_text(k, old)} to {_limit_text(k, v)}",
                         "warn" if kind == "raise_limit" else ""])
        rows.append(["Applies to", "all accounts", "warn" if kind == "raise_limit" else ""])
        again = _counts_again(kind, f.get("limits") or {}, deps)
        if again:
            rows.append(["Switch-off count", f"starts again from now for {again}", "warn"])
    elif a.get("money") or kind == "trading_off":
        for r in _limits_rows(limits or {}):
            rows.append(["Limit: " + r[0], r[1], ""])
    needs_tick = False
    if kind == "take_live":
        if ready is None:
            rows.append(["Practice run", "not checked yet", "warn"])
            needs_tick = True
        elif ready.get("error"):
            rows.append(["Practice run", f"could not be checked: {ready['error']}", "warn"])
            needs_tick = True
        elif ready.get("ready"):
            rows.append(["Practice run", ready.get("says") or "Ready for real money.", "ok"])
        else:
            rows.append(["Practice run", ready.get("says") or "not ready", "warn"])
            needs_tick = True
    real = t.get("real") is True
    confirm = None
    if kind == "raise_limit":
        confirm = "loosen"
    elif real and a.get("real_confirm"):
        confirm = "real"
    return {"id": p.get("id"), "kind": kind, "label": a.get("label"), "money": a.get("money"),
            "real": real, "practice": t.get("real") is False, "grantable": a.get("grantable"),
            "can_always": a.get("can_always") and not t.get("stopped"), "account": t.get("connection"), "rows": rows,
            "blocked": blocked, "needs_tick": needs_tick, "confirm": confirm,
            "always_word": ((f"Always allow on {t.get('connection')}" if t.get("connection") else None)
                            if a.get("grantable") else "Always allow"),
            "state": p.get("state")}


def _counts_again(kind: Optional[str], limits: Dict[str, Any], deps: Any) -> str:
    """The live strategies whose switch-off count a looser default rule starts again, by name. A
    tighter one keeps the count (switchoff.keeps_window), and a row with its own rule is not touched."""
    from . import switchoff
    if kind != "raise_limit" or not any(k in switchoff.CONFIG_KEYS for k in limits):
        return ""
    return ", ".join(sorted({f"{d.get('strategy')} on {d.get('symbol')}" for d in (deps if isinstance(deps, list) else [])
                             if isinstance(d, dict) and d.get("mode") == "live" and not d.get("switch_off")}))


# ---------------------------------------------------------------- running

def _last_look(kind: str, fields: Dict[str, Any], approved: Optional[Dict[str, Any]]):
    """The one check of a yes, handed to the engine, which calls it under its own lock right before it
    writes. All of ``BOUND`` is read again from the disk and compared, the version is also compared with
    the one the engine is about to save, and then the yes is ended (it runs once). Any difference
    refuses, says what it is, and that yes is used up."""
    if not isinstance(approved, dict) or not approved.get("run"):
        raise Refused("what was allowed is not on record, so nothing was done")

    def look(fingerprint: Optional[str] = None) -> None:
        from . import chat, deployments, state, trader
        try:
            conns, deps, cfg = trader.Trader.__new__(trader.Trader).connections(), deployments.load(), state.load_config()
        except Exception:  # noqa: BLE001 - fail closed
            raise Refused("what this acts on could not be read, so nothing was done")
        t = resolve_target(kind, fields, conns, deps)
        why = changed(approved, bound_to(kind, fields, t, deps, cfg))
        if why is None and kind in RUNS_RULES and fingerprint != approved.get("version"):
            why = "the strategy's rules changed"
        if why is None and not (_is_num(approved.get("until")) and time.time() <= approved["until"]):
            why = "the time to do it is over"
        if why:
            raise Refused(f"{why} since this was allowed, so nothing was done. Ask again")
        if t.get("connection") and BY_KIND[kind]["money"]:
            _entries_open(t["connection"])
        chat.use(approved["run"])
    return look


def execute(kind: str, fields: Dict[str, Any], target: Dict[str, Any], tags: Dict[str, Any], *,
            approved: Optional[Dict[str, Any]] = None, allow_loosen: bool = False,
            anyway: bool = False) -> Dict[str, Any]:
    """Run one action through the engine function it maps to, with that function's own checks,
    on exactly the target that was resolved and shown. ``approved`` is what the yes was
    for (``BOUND``, ``until`` and ``run``); nothing runs without it. ``allow_loosen`` is set only on the
    dashboard path for "Raise a limit"; ``anyway`` only from the user's own tick in the box."""
    f = fields or {}
    t = target or {}
    strat, sym = f.get("strategy"), f.get("symbol")
    if kind == "start_paper":
        from . import deployments as dep
        return {"result": dep.send_to_paper(strat, sym, tags=tags, still=_last_look(kind, f, approved))}
    if kind == "stop_paper":
        from . import deployments as dep
        return {"result": dep.discard_paper(strat, sym, tags=tags, still=_last_look(kind, f, approved))}
    if kind == "trading_off":
        from . import dashboard as dash
        return {"result": dash.set_trade_settings(strat, sym, t.get("connection"), "off",
                                                  still=_last_look(kind, f, approved), **tags)}
    if kind in ("turn_on_ask", "turn_on_auto"):
        from . import dashboard as dash
        if not t.get("connection"):
            raise Refused("no connection was resolved, so nothing was done")
        _entries_open(t["connection"])
        return {"result": dash.set_trade_settings(strat, sym, t["connection"],
                                                  "ask" if kind == "turn_on_ask" else "auto",
                                                  still=_last_look(kind, f, approved), **tags)}
    if kind == "take_live":
        from . import deployments as dep, paper, state
        if not t.get("connection"):
            raise Refused("no connection was resolved, so nothing was done")
        _entries_open(t["connection"])
        still = _last_look(kind, f, approved)
        ready = paper.check_ready(strat, sym, state.load_config(), bool(anyway), venue=t["connection"])
        # the version the practice record is of: one switched meanwhile is refused by go_live
        checked = ((ready or {}).get("track") or {}).get("fingerprint")
        return {"result": dep.go_live(strat, sym, t["connection"], None, "ask", tags=tags, checked=checked,
                                      still=still)}
    if kind in ("tighten_limit", "raise_limit"):
        return {"result": _set_limits(f.get("limits") or {}, loosen=(kind == "raise_limit" and allow_loosen),
                                      tags=tags, still=_last_look(kind, f, approved))}
    raise Refused(f"unknown action {kind!r}")


def _entries_open(connection: str) -> None:
    """Refuse an action that would let new trades open while they cannot: the kill switch is on,
    new trades are stopped, or the account on this connection ended, changed or is waiting for
    the user. The engine blocks the orders anyway; this says so before anything is switched on,
    so the chat never looks like a way around them. Fail closed: a state that cannot be read
    refuses."""
    from . import accounts, trader
    try:
        t = trader.Trader.__new__(trader.Trader)
        killed = t.kill_on()
        stopped = t._effective(t._stop_entries_raw(), time.time())[0]   # read only: nothing is journalled
        why = accounts.entry_block(connection)
    except Exception:  # noqa: BLE001
        raise Refused("the trading state could not be read, so nothing was done")
    if killed:
        raise Refused("Stop all trading is on. Only the user can turn it off, on the dashboard page")
    if stopped:
        raise Refused("new trades are stopped. Only the user can allow them again")
    if why:
        raise Refused(f"nothing new may open on {connection} now: {why}")


def _set_limits(limits: Dict[str, Any], *, loosen: bool, tags: Dict[str, Any],
                still=None) -> Dict[str, Any]:
    """Tighten (or, only on the dashboard raise path, loosen) one or more limits, with the engine's
    own value checks and its tighten-only rule. The loss floor is never loosened or first set here;
    tightening it keeps the engine's own rule (it can only be lowered once it is set)."""
    from . import risk, state, switchoff
    if not isinstance(limits, dict) or not limits:
        raise Refused("no limit was given to change")
    if loosen and FLOOR in limits:
        raise Refused("the total loss floor is never set or loosened from the chat")
    current = state.load_config().get("limits") or {}
    new = {k: risk.validate_limit(k, v) for k, v in limits.items()}
    reason = state.limits_loosening_reason(new, current)
    if reason and not loosen:
        raise Refused(reason)
    if FLOOR in new and current.get(FLOOR) is None:
        raise Refused("the total loss floor is set for the first time in the dashboard, not here")
    switchoff.validate_limits({**current, **new})   # all of them are checked before any is written

    def judge(now_limits: Dict[str, Any]) -> Optional[str]:
        # Run under the config lock, right before the write (state.set_limits), so the box is checked
        # again here and a tighten is held to the limit as it stands at the write, never to the copy
        # read above: a limit the user tightened a moment ago is not put back by this.
        if still:
            still()
        if not loosen:
            reason = state.limits_loosening_reason(new, now_limits or {})
            if reason:
                raise Refused(reason)
        return None

    state.set_limits(new, judge=judge)   # all or none, atomic with the tighten-only check
    try:
        from . import trader
        trader._journal("limits_set", changed=new, **tags)
    except Exception:  # noqa: BLE001 - the limit is set; journalling is best effort
        pass
    if any(k in switchoff.CONFIG_KEYS for k in new):
        # Never as the user's own edit, also after a yes in the box: the agent wrote the change, so a
        # tighter rule keeps the losses it has counted. A looser one starts again, and the box said so.
        switchoff.sync_defaults("agent")
    return {"changed": new}
