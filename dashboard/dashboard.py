"""Live dashboard: the strategies the user is running, watched in real time.

What is watched comes from ``deployments`` -- a strategy on paper IS a strategy being
watched, since running it on paper and watching it decide are the same act. Only
those pairs are streamed, over one Binance WebSocket connection.

On every candle update the page gets the live price; when a candle CLOSES the strategy's
signal is computed immediately and new signals are logged and pushed to the page.

    opentradingagents dashboard [--open]          # http://127.0.0.1:8765
    opentradingagents promote donchian-breakout --symbol BTCUSDT --to paper
"""
import ipaddress
import json
import random
import re
import queue
import socket
import secrets as pysecrets
import statistics
import sys
import hashlib
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import inputs as inputs_mod
from . import (accounts, adapters, after_entry, agent_models, alerts, backtest, book_check, book_record, certs, chat, chat_actions, costs, data, deployments, desk_stats,
               effective_bets as effbets, events,
               exits, floor_odds, late_entry, leadtime, lessons, library, live_accounts, live_check, logchain,
               losing_streak, news_sources, newsgate, odds, orderbook, paper, paper_account, paper_group,
               review, risk, sceptic, sessions, signals, size_rule, sources,
               spec, state, strategy_page, switchoff, testplan, trader, variants, versions, whatif)
from .providers import cftc, hyperliquid, sec_13f, sec_edgar, sec_form4, treasury
from . import auto_ideas, busy, first_run, ideas, kept, late_signal, locked_code, market_alerts, plain_words, second_build, secrets, weights
from .busy import ThreadingHTTPServer
from .wsclient import WebSocket

HTML = Path(__file__).with_name("dashboard.html")
STATIC = Path(__file__).with_name("static")


def _static_stamp() -> str:
    """The newest module's mtime. One number for the whole folder: a module that imports a
    changed one must be re-fetched too, and it is cheaper to re-fetch ten small files than
    to work out which."""
    return str(max((int(p.stat().st_mtime) for p in STATIC.glob("*.js")), default=0))


def _stamp_imports(src: str) -> bytes:
    """Stamp every relative import, ``import {x} from "./m.js"`` and the bare ``import "./m.js"``
    alike. A module reached under two URLs (one stamped, one not) is loaded twice, as two copies
    with their own state that both answer every click, so both forms must carry the stamp."""
    stamp = _static_stamp()
    # the path may reach into a subfolder (``./assets/manifest.js``), so allow ``/`` too, or that
    # import loads unstamped: the module then loads twice, as two copies with their own state.
    return re.sub(r'((?:from|import)\s+"\./[\w./-]+)"', r'\1?v=%s"' % stamp, src).encode()
#: App icon: a candle with its wick, which is what the whole thing watches.
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="14" fill="#0b0b0c"/>'
        '<rect x="29.5" y="10" width="5" height="44" rx="2.5" fill="#3fb950"/>'
        '<rect x="21" y="22" width="22" height="22" rx="4" fill="#3fb950"/>'
        '</svg>')
SIGNALS = "signals.jsonl"
BACKTEST_FIELDS = ("metrics", "out_of_sample", "equity_curve", "trades", "bars", "from_ts", "to_ts")
BARS = 1500
POLL_BACKOFF_BASE = 60.0        # first retry wait for a failing polled pair, seconds
POLL_BACKOFF_MAX = 1800.0       # capped at 30 min, so a down source keeps a slow heartbeat
POLL_START_JITTER = 30.0        # spread new pairs' first poll so a restart is not a burst
POLL_IDLE_PRICE = 150.0         # price cadence (2.5 min) for a pair with nothing open; a pair
#                                 with an open position keeps the tight cadence below
WS_BASE = "wss://data-stream.binance.vision/stream?streams="
_fetch_lock = threading.Lock()
_loops_fetch_lock = threading.Lock()   # the trading loops' own: a page that waits for prices never holds them up


# ----------------------------------------------------------------- the watched set

def watched() -> List[Dict]:
    """Every pair being watched, projected from the deployments. Derived, never stored, so
    the loop and the deployments cannot disagree about what is running."""
    return deployments.watched()


def activate(strategy: str, symbol: str, tags: Optional[Dict] = None) -> Dict:
    """The old name for sending a strategy to paper. Kept so that an agent working from
    older instructions, or the page before it is replaced, still does the right thing."""
    return deployments.send_to_paper(strategy, symbol, tags=tags or deployments.DASHBOARD)


def deactivate(strategy: str, symbol: str, tags: Optional[Dict] = None) -> Dict:
    """The old name for discarding. Stopping watching was always the same as giving up on a
    strategy; a position it holds is left to its stop-loss at the exchange."""
    return {"discarded": deployments.discard(strategy, symbol, tags=tags or deployments.DASHBOARD)}


def trades_more(strategy: str, symbol: str, connection: Optional[str], mode: str) -> bool:
    """Whether ``set_trade_settings`` with these values lets the strategy trade more than it does
    now, in the order off, ask, auto. The row it would change is the one looked at."""
    live = [d for d in deployments.for_strategy(strategy, symbol.upper()) if d["mode"] == "live"]
    venue = connection or (live[0]["venue"] if live else None)
    now = next((d.get("approval") for d in live if d["venue"] == venue and not d.get("account")), None) or "off"
    return mode in trader.MODES and trader.MODES.index(mode) > trader.MODES.index(now)


def set_trade_settings(strategy: str, symbol: str, connection: Optional[str], mode: str, source: str, model: str = "",
                       still: Optional[deployments.Still] = None) -> Dict:
    """Choose where and how a running strategy trades: the old spelling of promoting to
    live or switching it off.

    Kept because the page still posts to it and the trade command still offers it. It is one
    door onto the same deployments, not a second way of storing the answer, so there is
    nothing here that can drift from what step 4 shows.
    """
    if mode not in trader.MODES:
        raise ValueError(f"mode must be one of: {', '.join(trader.MODES)}")
    # The caller already resolved who is acting (the CLI its agent tags, the dashboard route
    # "dashboard"); carry it onto the deployment entry too, not just the trade_settings entry.
    tags = {"source": source, **({"model": model} if model else {})}
    symbol = symbol.upper()
    if not deployments.for_strategy(strategy, symbol):
        raise ValueError(f"{strategy} on {symbol} is not running. Send it to paper first.")
    if mode == "off":
        # Off for one named connection stops only that one (the rest keep trading); off with
        # no connection stops every live venue, as before. Either way the venue stays on
        # record, which is what lets a held position's exit still reach the exchange.
        live = [d for d in deployments.for_strategy(strategy, symbol)
                if d["mode"] == "live" and d.get("approval") != "off"
                and (connection is None or d["venue"] == connection)]
        if live:
            deployments.stop_live(strategy, symbol, venue=connection, tags=tags, still=still)
    else:
        conns = trader.Trader.__new__(trader.Trader).connections()
        if connection is None:   # keep the venue it already had, or the only one there is
            existing = next((d for d in deployments.for_strategy(strategy, symbol)
                             if d["mode"] == "live"), None)
            connection = (existing or {}).get("venue") or (next(iter(conns)) if len(conns) == 1 else None)
        if not conns:
            raise ValueError("no exchange is connected. Connect one in the dashboard (Trading tab) first.")
        if connection not in conns:
            raise ValueError(f"choose a connection: {', '.join(conns)}")
        deployments.go_live(strategy, symbol, connection, approval=mode, tags=tags, still=still)
    w = next((x for x in watched() if x["strategy"] == strategy and x["symbol"] == symbol), None)
    t = (w or {}).get("trade") or {}
    conn = trader.Trader.__new__(trader.Trader).connections().get(t.get("connection")) or {}
    trader._journal("trade_settings", strategy=strategy, symbol=symbol, connection=t.get("connection"),
                    mode=t.get("mode"), source=source, testnet=conn.get("testnet"),
                    **({"model": model} if model else {}))
    return {"ok": True, "strategy": strategy, "symbol": symbol, "connection": t.get("connection"),
            "mode": t.get("mode"), "trades": (w or {}).get("trades", []),
            "exchange": conn.get("exchange"), "real_money": (not conn.get("testnet")) if conn else None}


# ----------------------------------------------------------------- signal log

def _log_signal(entry: Dict) -> bool:
    """Append a signal once per (strategy, symbol, bar, action). True if it was new."""
    path = state.home() / SIGNALS
    key = (entry["strategy"], entry["symbol"], entry["bar_ts"], entry["action"])
    if any(tuple(e.get(k) for k in ("strategy", "symbol", "bar_ts", "action")) == key for e in _signal_rows(1000)):
        return False
    kept.line(path, entry)   # a full disk keeps it in memory: an exit never waits for a log
    return True


def _signal_rows(last: int) -> List[Dict]:
    """The newest signals on record, oldest first, with those only in memory yet (kept.py). A line that
    cannot be read is left out: this is read on the way to every order."""
    path, out = state.home() / SIGNALS, []
    if path.exists():
        for line in path.read_text(errors="replace").splitlines()[-last:]:
            try:
                e = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(e, dict) and e.get("strategy"):
                out.append(e)
    return (out + kept.lines(path))[-last:]


# A practice run touches venue credentials through the adapter (reads only), so repeated clicks
# must not flood a venue: at most one run at a time per (connection, strategy, market), a short
# gap between runs, and a hard time limit so a slow venue read cannot hold a request open.
_practice_lock = threading.Lock()
_practice_busy: set = set()
_practice_last: Dict[tuple, float] = {}
PRACTICE_MIN_GAP = 2.0       # seconds between two runs of the same pair
PRACTICE_TIME_LIMIT = 20.0   # seconds a single run may take before it is given up on


def _run_practice(strategy: str, symbol: str, connection, cfg, tr) -> Dict:
    """One practice run, under the per-pair guard and the time limit. Raises TimeoutError when
    the run (a data fetch and a few venue reads) does not finish in time."""
    from . import practice
    # key on the RESOLVED connection (a single connection used when none was named), so two clicks
    # that resolve to the same account are guarded as one pair, not treated as different.
    conns = tr.connections()
    resolved = connection if connection else (next(iter(conns)) if len(conns) == 1 else "")
    key = (resolved or "", strategy, symbol.upper())
    now = time.time()
    with _practice_lock:
        if key in _practice_busy:
            raise RuntimeError("a practice run for this strategy and market is already going; one at a time")
        if now - _practice_last.get(key, 0.0) < PRACTICE_MIN_GAP:
            raise RuntimeError("that just ran; give it a moment before running it again")
        _practice_busy.add(key)
        _practice_last[key] = now
    box: Dict = {}

    def work():
        # free the busy mark only when the thread actually ends: if the venue is slow and we stop
        # waiting below, the mark stays until this finishes, so clicks cannot pile threads up.
        try:
            box["res"] = practice.run(strategy, symbol, connection, cfg, tr)
        except Exception as e:  # noqa: BLE001 - carried back to the caller thread
            box["err"] = e
        finally:
            with _practice_lock:
                _practice_busy.discard(key)

    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(PRACTICE_TIME_LIMIT)
    if th.is_alive():
        raise TimeoutError("the practice run took too long; the venue may be slow. Nothing was sent.")
    if "err" in box:
        raise box["err"]
    return box["res"]


def signal_log(limit: int = 200) -> List[Dict]:
    return _signal_rows(limit)[::-1]


#: more rows than any log holds: "all of it"
WHOLE_LOG = 1_000_000


def _with_agent_actions(rows: List[Dict], limit: int) -> List[Dict]:
    """Trade journal ``rows`` with the agents' own actions (builds, backtests, deployments) merged in,
    newest first. Those are written to the STATE journal, not the trade journal: the trade journal must
    stay trades only, because the risk gate counts today's closes and this hour's opens from its last
    rows."""
    extra = [e for e in state.read_journal() if e.get("event") == "deployment" or e.get("source")]
    if not extra:
        return rows
    return sorted(rows + extra, key=lambda e: e.get("at") or 0, reverse=True)[:limit]


def activity_record() -> Dict[str, List[Dict]]:
    """Every signal and journal row on record, newest first, in the shape the state snapshot sends its
    newest ones in (the same accounts, the same rows left out), so the Activity and Agents pages can
    page back to the first event. Local files only; asked for by an open page, never in the snapshot."""
    return {"signals": signal_log(WHOLE_LOG),
            "journal": _with_agent_actions(accounts.attribute(trader.journal(WHOLE_LOG)), WHOLE_LOG)}


#: The chat's top-bar dot, as last worked out: (file stamps, time bucket, answer).
_chat_dot_cache: List[Any] = [None, None, None]
_chat_dot_lock = threading.Lock()
#: how long one answer is kept when the chat files did not change (the listening state ages)
CHAT_DOT_EVERY = 2.0


def _chat_dot() -> Optional[Dict[str, Any]]:
    """The chat dot for the state read. That read runs every couple of seconds and must answer at
    once, so the chat log is read again only when one of its files changed or the answer is a
    couple of seconds old, and a failure only leaves the dot out. Local files only, no network."""
    try:
        h = chat.home()
        stamps = []
        for name in (chat.LOG, chat.META):
            try:
                st = (h / name).stat()
                stamps.append((st.st_mtime_ns, st.st_size))
            except OSError:
                stamps.append(None)
        key, bucket = tuple(stamps), int(time.time() // CHAT_DOT_EVERY)
        with _chat_dot_lock:
            if _chat_dot_cache[0] == key and _chat_dot_cache[1] == bucket:
                return _chat_dot_cache[2]
        out = chat.dot(h)
        with _chat_dot_lock:
            _chat_dot_cache[:] = [key, bucket, out]
        return out
    except Exception:  # noqa: BLE001 - a nicety; never fail the snapshot for it
        return None


# ----------------------------------------------------------------- evaluation

_candle_cache: Dict[Tuple[str, str], Tuple[float, List[dict]]] = {}


#: Venues that also publish candles. Trading on one of these should read its prices, not
#: another venue's: a stop is an absolute price, and the venue you trade on is the one that
#: has to fill it.
VENUE_SOURCE = {"fortell": "fortell", "binance": "binance", "binanceusdm": "binance",
                "hyperliquid": "hyperliquid", "phoenix": "phoenix", "pacifica": "pacifica",
                # Imperial has no public candles of its own, and its markets ARE Phoenix markets
                # (same symbols -- BTC, AAPL, XAU, EURUSD, ... -- and "phoenix" is one of its own
                # hedge venues), so a strategy trading on Imperial reads Phoenix candles. For a
                # market not listed on Phoenix the author can still pin ``data: hyperliquid``.
                "imperial": "phoenix"}


def _conn_price_source(conn: Optional[Dict]) -> Optional[str]:
    """The candle source of a connection (dex-aware), or None if the venue has none."""
    if not conn:
        return None
    if conn.get("dex"):   # a Hyperliquid connection that trades one HIP-3 dex, e.g. xyz = tradexyz
        return next((src for src, dex in hyperliquid.DEXES.items() if dex == conn["dex"]), None)
    return VENUE_SOURCE.get(conn.get("kind")) or VENUE_SOURCE.get(conn.get("exchange") or "")


def venue_source(entry: Optional[Dict]) -> Optional[str]:
    """The data source of the primary exchange this strategy is set to trade on, if any. Used
    for the single-source view (the strategy card, the mismatch warning); routing uses the
    per-connection ``source_for_conn`` below so each venue trades on its own candles."""
    settings = (entry or {}).get("trade") or {}
    if settings.get("mode", "off") == "off" or not settings.get("connection"):
        return None
    return _conn_price_source(state.read_json(trader.CONNECTIONS, {}).get(settings["connection"]))


def entry_trades(entry: Optional[Dict]) -> List[Dict]:
    """The connections this entry trades on, as a list, whatever shape it was stored in.

    New entries carry ``trades: [{connection, mode, ...}, ...]``; an older entry carries a
    single ``trade``, read here as a one-element list so both keep working unchanged."""
    entry = entry or {}
    if entry.get("trades") is not None:
        return [t for t in entry["trades"] if t and t.get("connection")]
    t = entry.get("trade") or {}
    return [t] if t.get("connection") else []


def source_for_conn(s: "spec.Strategy", name: Optional[str], cfg: Dict) -> str:
    """Where a connection's candles come from. A strategy that pins ``data:`` keeps that for
    every connection (the author chose it); otherwise the connection's own venue supplies the
    prices, falling back to the config default when the venue publishes none."""
    if s.data:
        return s.data
    conn = state.read_json(trader.CONNECTIONS, {}).get(name) if name else None
    return _conn_price_source(conn) or cfg["data"]["source"]


def entry_sources(s: "spec.Strategy", cfg: Dict, entry: Optional[Dict]) -> set:
    """Every distinct candle source this entry needs watched: one per venue among its
    connections, or the single default source when nothing is traded yet (pure paper)."""
    srcs = {source_for_conn(s, t["connection"], cfg) for t in entry_trades(entry)}
    if not srcs:
        srcs.add(strategy_source(s, cfg, entry))
    return srcs


def _runs_by_strategy() -> Dict[str, List[Dict]]:
    """Every saved run, grouped by its strategy, from a single read of the whole history.
    The history is tens of megabytes and parsing it once per strategy (233 of them) took
    minutes; callers that need the runs of many strategies read it once here instead. Each
    strategy's runs keep the order ``read_runs`` gives them, so the grouped rows judge
    exactly as a per-strategy read would. The rows are the same objects the read returned,
    so this holds no more in memory than a single ``read_runs()`` call."""
    grouped: Dict[str, List[Dict]] = {}
    for r in state.read_runs():
        grouped.setdefault(r["strategy"], []).append(r)
    return grouped


def reevaluate(rules: Dict) -> List[Dict]:
    """Re-decide the latest run of every strategy that has one. Shared by the page and the
    CLI so a rule change reads the same in the dashboard and in the chat."""
    out = []
    for name, runs in sorted(_runs_by_strategy().items()):
        latest = max(runs, key=lambda r: r["n"])
        out.append({"strategy": name, "run": latest["n"], "was": latest.get("verdict"),
                    **testplan.keep_missed(latest, backtest.verdict(latest.get("metrics") or {}, rules))})
    return out


def conn_source(conn: Optional[Dict]) -> Optional[str]:
    """The price source of a connection itself (not of a strategy trading on it): the venue
    whose candles a strategy would be judged on if it traded here."""
    if not conn:
        return None
    return VENUE_SOURCE.get(conn.get("kind")) or VENUE_SOURCE.get(conn.get("exchange") or "")


def strategies_on_source(source: Optional[str], rules: Dict) -> List[Dict]:
    """Strategies whose latest backtest ON THIS VENUE'S PRICES clears the current pass
    rules. Judged with ``backtest.verdict`` against ``rules`` right now, not the verdict
    stored at the time, so moving a rule changes this list the same as it changes the Desk.
    Empty when nothing has passed here yet -- the caller then offers the active strategies
    instead."""
    if not source:
        return []
    out = []
    for name, runs in sorted(_runs_by_strategy().items()):
        # the latest run per market: a strategy that passed on ETH is still a candidate
        # after a later run on SOL failed
        latest: Dict[Tuple, Dict] = {}
        for r in runs:
            if r.get("data_source") != source:
                continue
            k = tuple(r.get("symbols") or [])
            if k not in latest or r["n"] > latest[k]["n"]:
                latest[k] = r
        for syms, run in sorted(latest.items()):
            metrics = run.get("metrics") or {}
            if testplan.keep_missed(run, backtest.verdict(metrics, rules))["verdict"] != "pass":
                continue
            out.append({"strategy": name, "run": run["n"], "symbol": (syms[0] if syms else None),
                        "symbols": list(syms),
                        "metrics": {k: metrics.get(k) for k in ("sharpe", "profit_factor", "trades",
                                                                "max_drawdown_pct")}})
    return out


def _stored_values(name: str) -> List[str]:
    """A connection's stored key values, only to hide them in error text. Never returned."""
    try:
        return [str(v) for v in (secrets.load(name) or {}).values()]
    except Exception:  # noqa: BLE001 - an unreadable store has nothing to hide
        return []


#: Long reads started from the page (a screen run, a 13F build) run off the request thread, one
#: of each at a time; the GET of the same route says whether one is running and how it ended.
_JOBS: Dict[str, Dict] = {}
_JOBS_LOCK = threading.Lock()


def _start_job(kind: str, fn: Callable[..., Any], steps: bool = False) -> Dict:
    """``steps``: a job that says how far it is and can be stopped. It is called with
    ``progress(done, total, what)``, kept in the job's status, and ``should_stop()``."""
    with _JOBS_LOCK:
        cur = _JOBS.get(kind) or {}
        if cur.get("running"):
            return {"started": False, "running": True, "says": "One is already running; wait for it."}
        _JOBS[kind] = {"running": True, "started_at": int(time.time()), "error": None, "result": None}

    def progress(done: int, total: int, what: Optional[str]) -> None:
        with _JOBS_LOCK:
            _JOBS[kind].update({"done": done, "total": total, "now": what})

    def should_stop() -> bool:
        with _JOBS_LOCK:
            return bool(_JOBS[kind].get("stopping"))

    def run():
        try:
            res = fn(progress=progress, should_stop=should_stop) if steps else fn()
            with _JOBS_LOCK:
                _JOBS[kind].update({"running": False, "result": res, "ended_at": int(time.time())})
        except Exception as e:  # noqa: BLE001 - a data job never breaks the dashboard
            with _JOBS_LOCK:
                _JOBS[kind].update({"running": False, "error": certs.say(e, limit=300), "ended_at": int(time.time())})

    threading.Thread(target=run, daemon=True).start()
    return {"started": True, "running": True}


def _stop_job(kind: str) -> Dict:
    """Ask a job started with ``steps`` to end after the step it is on."""
    with _JOBS_LOCK:
        j = _JOBS.get(kind) or {}
        if not j.get("running"):
            return {"stopping": False, "running": False, "says": "Nothing is running."}
        j["stopping"] = True
    return {"stopping": True, "running": True}


def job_status(kind: str) -> Dict:
    with _JOBS_LOCK:
        j = dict(_JOBS.get(kind) or {})
    j.pop("result", None)
    return j or {"running": False}


def funds_view(symbol: str) -> Dict:
    """GET /api/funds: what is built on this computer for one stock (or, with no symbol, which
    quarters are built). Local files only, never a request."""
    built = [{"period": w["period"], "window": w["window"]["id"], "known_at_ms": w["known_at_ms"],
              "first_seen_ms": w.get("first_seen_ms"), "focus": sorted((w.get("focus") or {}))}
             for w in sec_13f.windows_built()]
    out: Dict[str, Any] = {"on": sources.is_on(sec_13f.SOURCE), "quarters_built": built,
                           "job": job_status("funds")}
    if symbol:
        out.update(sec_13f.summary(symbol))
    else:
        out["says"] = (f"{len(built)} quarter(s) built here." if built else
                       "No 13F data is built yet. Build it for a stock with funds TICKER --build.")
    return out


def finish_setup(T: "trader.Trader", name: str, cfg: Dict) -> Dict:
    """Everything the "Finish setup" step needs for one connection, in one read: the
    account(s) behind it with a recommended set of limits for each, what the user could set
    it to trade (strategies that passed here, else the ones already running), and the limits
    as they stand now. The adapter call that reads the account is mocked in the tests; it is
    a balance read, never an order."""
    conns = T.connections()
    conn = conns.get(name)
    if not conn:
        raise trader.TradeError(f"no connection called {name!r}")
    source = conn_source(conn)
    accounts: List[Dict] = []
    account_error, account_told = None, {}
    try:
        rows = T.adapter(name).accounts()
        for a in rows:
            if not a:
                continue
            accounts.append({**a, "recommended": risk.recommend_limits(a)})
    except Exception as e:  # noqa: BLE001 - a venue that cannot answer leaves the card empty
        said = certs.fields(e, _stored_values(name), key=True)
        account_error, account_told = said.pop("error"), said
    rules = cfg["rules"]
    passed = strategies_on_source(source, rules)
    active = [{"strategy": a["strategy"], "symbol": a["symbol"],
               "mode": (a.get("trade") or {}).get("mode", "off"),
               "connection": (a.get("trade") or {}).get("connection")} for a in watched()]
    testnet = bool(conn.get("testnet"))
    # What the user actually has at stake, which is NOT the same as testnet-or-not. A prop
    # evaluation holds paper money but was paid for with real money and ends when its loss
    # room is gone, so it has real stakes and must never read as "practice". Three kinds:
    #   real       -- a direct account with the user's own capital
    #   evaluation -- a paid evaluation: paper balance, real stakes
    #   practice   -- a testnet / demo: fake money, nothing at risk
    from .adapters import NATIVE_EXCHANGES
    venue_meta = next((e for e in NATIVE_EXCHANGES if e.get("id") == conn.get("exchange")), None)
    is_eval = (venue_meta or {}).get("practice") == "evaluation" or any(
        isinstance((a or {}).get("loss_room_usd"), (int, float)) for a in accounts)
    # An evaluation is decided by what the account IS, before the testnet flag: Fortell
    # connections are saved with testnet off, and a paid evaluation is not "real money".
    stakes = "evaluation" if is_eval else ("real" if not testnet else "practice")
    return {"connection": name, "exchange": conn.get("exchange") or conn.get("adapter"),
            "testnet": testnet, "real_money": not testnet, "stakes": stakes,
            "leverage": conn.get("leverage"), "kind": conn.get("kind"),
            "source": source,
            "accounts": accounts, "account": accounts[0] if accounts else None,
            "account_error": account_error,
            **{f"account_{k}": v for k, v in account_told.items()},   # account_technical, account_steps (certs.py)
            "limits": state.load_config()["limits"], "limits_chosen_by_you": not state.limits_are_default(),
            "strategies": {"passed": passed, "active": active}}


def apply_limits(chosen: Dict, engine: Optional["Live"] = None, source: str = "dashboard",
                 by_user: Optional[bool] = None, tighten_only: bool = False) -> Dict:
    """Write the limits the user kept, through the very path ``opentradingagents limits
    --set`` uses, so the floor rules keep working and ``chosen_by_you`` becomes true. Only
    the known hard limits may be set; anything else is a mistake worth naming. ``by_user``: whether the
    user did it, on the page or in a browser unlocked over the remote link (default: ``source`` says so).
    ``tighten_only``: the caller is not the page, so a value looser than the limit in force at the moment
    of the write is refused, and nothing is written."""
    unknown = [k for k in chosen if k not in state.DEFAULT_CONFIG["limits"]]
    if unknown:
        raise ValueError(f"unknown limit {unknown[0]!r}. Known: {', '.join(state.DEFAULT_CONFIG['limits'])}")
    chosen = {k: risk.validate_limit(k, v) for k, v in chosen.items()}

    def judge(now: Dict) -> Optional[str]:
        switchoff.validate_limits({**now, **chosen})
        return state.limits_loosening_reason(chosen, now) if tighten_only else None
    cfg = state.set_limits(chosen, judge) if chosen else state.load_config()
    # Whether this write is the user on the page (or a browser unlocked over the remote link),
    # rather than a tighten-only program such as the CLI. A latch is released, and the per-trade
    # loss counts as chosen, only from the page.
    page = (source == switchoff.USER_SOURCE) if by_user is None else by_user
    if chosen:
        trader._journal("limits_set", source=source, changed=dict(chosen))
        # Choosing the per-trade loss on the page (Finish setup / Connections / Settings) is the
        # user's own choice, so live may start on it. A tighten-only program call does not unlock
        # live, the same rule the CLI follows.
        if page and "max_risk_per_trade_usd" in chosen:
            state.mark_per_trade_chosen()
        if any(k in switchoff.CONFIG_KEYS for k in chosen):
            switchoff.sync_defaults(source)


    if page:
        release_raised_floor(chosen.get("max_total_loss_usd"), engine, cfg)
    if engine is not None:
        # The running engine sizes and checks every order from the config it loaded at
        # start. Hand it the new limits now: a number saved on screen but enforced only
        # after a restart is a limit the user believes in and does not have.
        for c in {id(engine.cfg): engine.cfg, id(engine.trader.cfg): engine.trader.cfg}.values():
            c["limits"] = dict(cfg["limits"])
    return {"limits": cfg["limits"], "chosen_by_you": not state.limits_are_default()}


def release_raised_floor(floor, engine: Optional["Live"] = None, cfg: Optional[Dict] = None) -> None:
    """The user raised the loss floor here, in the dashboard: a connection latched at a lower
    floor may trade again. Lowering it, or anything from the CLI, never clears a latch."""
    if not trader._finite(floor):
        return
    t = engine.trader if engine is not None else trader.Trader(cfg or state.load_config())
    for name in list(t.floor_latches()):
        t.release_floor(name, f"you raised the loss floor to ${abs(float(floor)):,.2f} in the dashboard",
                        floor_above=abs(float(floor)))


def strategy_source(s: spec.Strategy, cfg: Dict, entry: Optional[Dict] = None) -> str:
    """Where this strategy's candles come from.

    An explicit `data:` in strategy.md wins, because the author chose it deliberately.
    Otherwise, once the strategy is trading somewhere, the venue it trades on supplies the
    prices; only when nothing else applies does the config default decide.
    """
    return s.data or venue_source(entry) or cfg["data"]["source"]


def source_mismatch(s: spec.Strategy, entry: Optional[Dict]) -> Optional[str]:
    """A warning when a strategy pins one venue's data but places orders on another."""
    venue = venue_source(entry)
    if s.data and venue and s.data != venue:
        return (f"prices come from {s.data} but orders go to {venue}: a stop is an absolute "
                f"price, so the two venues must agree for it to mean what the backtest meant")
    return None


def _load_candles(source: str, symbol: str, timeframe: str, max_age: float = 30.0, loop: bool = False) -> List[dict]:
    """Closed candles, re-fetched at most every ``max_age`` seconds (or when a new candle is due).
    ``loop``: for a trading loop, which never waits behind what a page is loading."""
    key = (source, symbol.upper(), timeframe)
    with _loops_fetch_lock if loop else _fetch_lock:
        hit = _candle_cache.get(key)
        now = time.time()
        if hit and now - hit[0] < max_age:
            next_close_ms = hit[1][-1]["ts"] + 2 * data.timeframe_ms(timeframe)
            if now * 1000 < next_close_ms:
                return list(hit[1])
        candles = data.load(source, symbol, timeframe, BARS)
        _candle_cache[key] = (now, candles)
        return list(candles)


# Live-vs-backtest, computed on demand and cached by (last journal row, bar). Keyed by the
# query so each pair caches on its own. The "bar" term is a coarse wall-clock slot: a new
# journal row OR the next slot recomputes, so the detail page is fresh without ever riding
# the 2-second state poll. Replays run under this lock one after another, never in parallel,
# and never touch a trading lock.
_live_check_cache: Dict = {}
_live_check_lock = threading.Lock()
#: How long one live-vs-backtest result is reused when no new trade has landed (seconds).
_LIVE_CHECK_TTL = 30.0


def _journal_signature() -> Tuple[int, Optional[int]]:
    """A cheap fingerprint of the trade journal: its size in bytes and last-modified time, so a
    new row recomputes the comparison without re-reading every line here."""
    p = state.home() / trader.JOURNAL
    try:
        st = p.stat()
        return (st.st_size, int(st.st_mtime))
    except OSError:
        return (0, None)


def _live_check_cached(cfg: Dict, strategy: Optional[str], symbol: Optional[str],
                       connection: Optional[str]) -> Dict:
    now = time.time()
    sig = _journal_signature()
    slot = int(now // _LIVE_CHECK_TTL)
    key = (strategy, (symbol or "").upper() or None, connection, sig, slot)
    with _live_check_lock:
        hit = _live_check_cache.get(key)
        if hit is not None:
            return hit
        result = live_check.report(cfg, strategy, symbol, connection, now=now)
        _live_check_cache.clear()   # one pair in flight at a time; keep only the newest
        _live_check_cache[key] = result
        return result


# Effective-number-of-independent-bets, report only. Computed from the same candle providers
# and caches the dashboard already uses, at most once every few minutes, keyed by the exact
# set of open positions so a changed book recomputes at once.
_bets_cache: Dict = {"key": None, "at": 0.0, "value": None}
_bets_candle_cache: Dict[Tuple[str, str], Tuple[float, List[dict]]] = {}


def _bets_daily_returns(source: str, symbol: str) -> Dict[int, float]:
    """Daily log returns for one market, over a short window, reusing data.py's providers and
    on-disk caches. A light, separately memoised read so it never rides on the 1500-bar
    strategy fetch and never blocks on a repeat within the few-minute window."""
    key = (source, symbol.upper())
    now = time.time()
    hit = _bets_candle_cache.get(key)
    if hit and now - hit[0] < effbets.CACHE_TTL:
        candles = hit[1]
    else:
        candles = data.load(source, symbol, effbets.DEFAULT_TIMEFRAME, effbets.DEFAULT_BARS)
        _bets_candle_cache[key] = (now, candles)
    return effbets.returns_by_ts(candles)


def _position_source(pos: Dict, cfg: Dict, strategies: Dict[str, "spec.Strategy"],
                     conns: Dict) -> str:
    """Where this position's candles come from: the strategy's pinned ``data:`` if any, else
    the venue it trades on, else the config default. Mirrors ``source_for_conn``."""
    s = strategies.get((pos.get("connection"), pos.get("symbol")))
    if s is not None and s.data:
        return s.data
    return _conn_price_source(conns.get(pos.get("connection"))) or cfg["data"]["source"]


def add_market_hours(cfg: Dict, positions: List[Dict]) -> None:
    """Put ``market_hours`` on each open trade in a stock that trades around the clock: whether the
    real market is open now and when it next opens or closes (``sessions.for_position``). A trade in
    any other market is left as it is. Local files only; never raises."""
    conns = state.read_json(trader.CONNECTIONS, {}) if positions else {}
    for p in positions:
        try:
            src = _conn_price_source(conns.get(p.get("connection")))
            if src is None:   # a venue with no candles of its own: the strategy's own price source
                src = versions.for_position(p, cfg).data or cfg["data"]["source"]
            hours = sessions.for_position([src], p.get("symbol") or "")
        except Exception:  # noqa: BLE001 - a nicety beside a trade must never break the snapshot
            hours = None
        if hours:
            p["market_hours"] = hours


def effective_bets_for(cfg: Dict, positions: List[Dict], *, force: bool = False) -> Dict:
    """Report-only summary of how many independent bets ``positions`` are. Cached for a few
    minutes per position set. Degrades to ``missing`` entries when a market has no data; never
    raises."""
    key = tuple(sorted((p.get("connection"), p.get("symbol"), p.get("side")) for p in positions))
    now = time.time()
    cached = _bets_cache["value"]
    if (not force and _bets_cache["key"] == key and cached is not None
            and now - _bets_cache["at"] < effbets.CACHE_TTL):
        return cached
    strategies = {}
    for p in positions:   # each position's own version: the data source is one of its rules
        try:
            strategies[(p.get("connection"), p.get("symbol"))] = versions.for_position(p, cfg)
        except Exception:  # noqa: BLE001 - a nicety here, not required
            pass
    conns = state.read_json(trader.CONNECTIONS, {})

    def load_returns(p: Dict) -> Tuple[Optional[Dict[int, float]], Optional[str]]:
        source = _position_source(p, cfg, strategies, conns)
        try:
            return _bets_daily_returns(source, p["symbol"]), source
        except Exception:  # noqa: BLE001 - a missing / unreachable market degrades gracefully
            return None, source

    value = effbets.summarize(positions, load_returns)
    _bets_cache.update(key=key, at=now, value=value)
    return value


def _entry_for(strategy: str, symbol: str) -> Optional[Dict]:
    return next((a for a in watched() if a["strategy"] == strategy and a["symbol"] == symbol), None)


def evaluate(s: spec.Strategy, symbol: str, candles: List[dict], cfg: Dict, log: bool = True,
             source: Optional[str] = None, held: Tuple[str, ...] = ()) -> Tuple[Dict, Optional[Dict]]:
    """Backtest + current signal for one strategy x market. Returns (item, new_signal_or_None).

    ``held``: the sides of real positions this strategy decides the exit of. The strategy is asked
    with its simulated position, and that one can be flat while a real one is still open (stopped
    out on other prices). Each such side gets a question of its own on the same candles, and the
    answer (or the error) is in the item's ``held``. Not when the candle brings a fresh signal:
    that one reaches the real position the usual way.

    A strategy with ``inputs:`` gets them here, through the same ``inputs.attach`` the
    backtest uses, in its live form: it never raises for a slow or failed read, and a value it
    cannot read turns ``None``, so the strategy holds rather than opening on it."""
    used_inputs = None
    if s.inputs:
        src = source or strategy_source(s, cfg, _entry_for(s.name, symbol))
        candles, used_inputs = inputs_mod.attach(s, src, symbol, candles, live=True)
    charged = costs.charge(cfg, s.name, symbol)   # the same fee and slippage a backtest and paper charge
    bt = backtest.run(s, candles, fee_bps=charged["fee_bps"], slippage_bps=charged["slippage_bps"],
                      exits=exits.effective(s, cfg),
                      # the event pause as it stood at each decision, so the card mirrors live
                      entry_gate=events.gate_on_record(s, symbol),
                      # moves no signal and no exit time, only what a stop at the US open cost
                      open_stop=sessions.open_stop_shown(
                          cfg, source or strategy_source(s, cfg, _entry_for(s.name, symbol)), symbol, s.timeframe))
    if "open_stop" in bt["costs"]:
        charged = {**charged, "open_stop": bt["costs"]["open_stop"]}
    trades = bt["trades"]
    open_trade = trades[-1] if trades and trades[-1]["exit_reason"] == "end" else None
    position = open_trade["side"] if open_trade else "flat"
    last = candles[-1]
    sig = s.generate(candles[-s.lookback:], position)
    sig["bar_ts"] = last["ts"]
    if sig["action"] in ("long", "short") and sig["action"] != position:
        label = f"{sig['action'].upper()} signal"
    elif sig["action"] == "flat" and position != "flat":
        label = "EXIT signal"
    elif position != "flat":
        label = f"In {position.upper()}"
    else:
        label = "Waiting"
    fresh = label.endswith("signal")
    answers: Dict = {}
    for side in held:
        if not fresh and side != position:
            try:
                answers[side] = s.generate(candles[-s.lookback:], side)
            except Exception as e:  # noqa: BLE001 - the card above stands; the caller says it and asks again
                answers[side] = e
    new_signal = None
    if fresh and log:
        entry = {"strategy": s.name, "symbol": symbol, "timeframe": s.timeframe, "bar_ts": last["ts"],
                 "price": last["close"], "action": sig["action"], "stop": sig["stop"], "target": sig["target"],
                 "reason": sig["reason"], "logged_at": int(time.time())}
        if _log_signal(entry):
            new_signal = entry
    item = {
        "id": f"{s.name}:{symbol}", "strategy": s.name, "symbol": symbol, "timeframe": s.timeframe, "mode": s.mode,
        "data": source, "data_warning": source_mismatch(s, _entry_for(s.name, symbol)),
        "description": s.description, "params": s.params,
        "price": last["close"], "price_ts": last["ts"] + data.timeframe_ms(s.timeframe) - 1, "candle": None,
        "state": label, "fresh_signal": fresh, "signal": sig,
        "open_trade": None,
        "costs": costs.without_funding(charged, "The live card charges the fee and the slippage; a backtest "
                                                "and a paper record charge funding too."),
        "metrics": bt["all"], "out_of_sample": bt["out_of_sample"], "equity_curve": bt["equity_curve"],
        "trades": [t for t in trades if t["exit_reason"] != "end"][-100:][::-1],
        "bars": bt["bars"], "from_ts": bt["from_ts"], "to_ts": bt["to_ts"],
    }
    if answers:
        item["held"] = answers
    if used_inputs:
        item["inputs"] = {n: {"value": last.get(n), "known_pct": round(100 - used_inputs[n]["missing_pct"], 1),
                              **({"read_error": used_inputs[n]["read_error"]}
                                 if used_inputs[n].get("read_error") else {})}
                          for n in used_inputs["used"]}
    if open_trade:
        item["open_trade"] = {"side": open_trade["side"], "entry": open_trade["entry"],
                              "entry_ts": open_trade["entry_ts"], "unrealized_pct": None}
        _mark(item, last["close"])
    # A signal on the last closed candle fills at the NEXT candle's open. Until that candle's
    # first tick arrives the fill price is unknown, so the item carries a pending action.
    next_open = last["ts"] + data.timeframe_ms(s.timeframe)
    item["pending"] = None
    item["last_exit"] = None
    if label in ("LONG signal", "SHORT signal"):
        item["pending"] = {"kind": "entry", "side": sig["action"], "at_ts": next_open,
                           "stop": sig["stop"], "target": sig["target"]}
    elif label == "EXIT signal":
        item["pending"] = {"kind": "exit", "side": position, "at_ts": next_open}
    return item, new_signal


def _apply_pending(item: Dict, candle: Optional[Dict]) -> None:
    """Fill a pending simulated entry/exit at the open of the candle that follows the signal."""
    pend = item.get("pending")
    if not pend or not candle or candle.get("open_ts") != pend["at_ts"]:
        return
    price = candle["open"]
    if pend["kind"] == "entry":
        item["open_trade"] = {"side": pend["side"], "entry": price, "entry_ts": candle["open_ts"],
                              "unrealized_pct": None, "just_entered": True}
    else:
        ot = item.get("open_trade")
        if ot:
            d = 1 if ot["side"] == "long" else -1
            item["last_exit"] = {"side": ot["side"], "entry": ot["entry"], "exit": price, "exit_ts": candle["open_ts"],
                                 "pnl_pct": round((price - ot["entry"]) / ot["entry"] * 100 * d, 2)}
        item["open_trade"] = None
    item["pending"] = None
    _mark(item, candle["close"])


def _mark(item: Dict, price: float) -> None:
    item["price"] = price
    ot = item.get("open_trade")
    if ot:
        d = 1 if ot["side"] == "long" else -1
        ot["unrealized_pct"] = round((price - ot["entry"]) / ot["entry"] * 100 * d, 2)


def _staggered(now: float) -> Dict:
    """Fresh poll state whose first price/candle fetch is spread over a short window, so a
    restart that re-adds many pairs does not fetch them all in the same instant."""
    jitter = random.uniform(0.0, POLL_START_JITTER)
    return {"next_price": now + jitter, "next_close": now + jitter, "fail": 0}


def scan_active(cfg: Dict) -> Dict:
    """One-off evaluation of every active pair (used by `opentradingagents scan`)."""
    rows, errors = [], []
    for a in watched():
        try:
            card = versions.plan(a, cfg, {})["card"]   # the paper row's own version, as the card
            if card is None or card["strategy"] is None:
                raise ValueError((card or {}).get("problem") or "it is not on paper")
            s = card["strategy"]
            src = strategy_source(s, cfg, a)
            item, _ = evaluate(s, a["symbol"], _load_candles(src, a["symbol"], s.timeframe), cfg, source=src)
            rows.append(item)
        except Exception as e:  # noqa: BLE001
            errors.append({"strategy": a["strategy"], "symbol": a["symbol"], **certs.fields(e)})
    return {"rows": rows, "errors": errors, "signal_log": signal_log(50)}


# ----------------------------------------------------------------- live engine


def _check_view(checks: Dict) -> Dict:
    """What the page shows of each connection's check, minus the time ticking on."""
    return {n: (c.get("ok"), c.get("error"), c.get("stale"), len(c.get("foreign") or []), bool(c.get("checked_at")))
            for n, c in (checks or {}).items()}

def strategy_side(item: Dict) -> Optional[str]:
    """The side the strategy is on now in its simulated history: a reversal or entry that fills
    at the next open counts already, an exit that fills there means none."""
    pend = item.get("pending") or {}
    if pend.get("kind") == "entry":
        return pend.get("side")
    if pend.get("kind") == "exit":
        return None
    return (item.get("open_trade") or {}).get("side")


_UI_FP: Dict[str, object] = {"at": 0.0, "fp": ""}


def _compute_ui_fingerprint(base: Path) -> str:
    """Hash the names, mtimes and sizes of the UI files under ``base``: the static assets, the page and
    the Python modules. No file is read, so it is cheap."""
    files = sorted(base.glob("static/*")) + [base / "dashboard.html"] + sorted(base.glob("*.py"))
    parts = []
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        if f.is_file():
            parts.append(f"{f.name}:{st.st_mtime_ns}:{st.st_size}")
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def ui_fingerprint() -> str:
    """The current UI build fingerprint, cached for a few seconds so polling is not a stat storm. When
    a deploy changes any UI file the fingerprint changes, which is how the page knows to offer a
    refresh."""
    now = time.time()
    if _UI_FP["fp"] and now - float(_UI_FP["at"]) < 3.0:
        return str(_UI_FP["fp"])
    fp = _compute_ui_fingerprint(Path(__file__).resolve().parent)
    _UI_FP["at"], _UI_FP["fp"] = now, fp
    return fp


class Live:
    def __init__(self, cfg: Dict):
        self.cfg = cfg
        # Only for the dicts below, for a moment: no file, no version, no JSON and no venue under it.
        # The loops that trade wait for it (busy.py).
        self.lock = threading.RLock()
        self._gate = busy.Gate()
        self._pusher: Optional[busy.Pusher] = None   # started with the loops
        self._acted = 0                              # after this no older state is shown
        self._round_done = time.monotonic()          # when the position check last finished a round
        self._late_told = False
        self.items: Dict[str, Dict] = {}
        self.candles: Dict[Tuple[str, str], List[dict]] = {}
        self.forming: Dict[Tuple[str, str], Dict] = {}
        self.subscribers: List[queue.Queue] = []
        self.ws = {"connected": False, "streams": [], "last_message_at": None, "polled_ok": None}
        self._sock: Optional[WebSocket] = None
        self._streams_key = ""
        self._poll: Dict[Tuple[str, str, str], Dict] = {}   # pairs whose source has no stream
        self._active_mtime = 0.0
        self._news_mtime = (0.0, 0)   # (mtime, size) of the news-checks file, watched for CLI changes
        self._market_seen: Tuple = ()   # the price watches' signature, watched for CLI changes
        self._remote_seen: Optional[Dict] = None   # the remote link as last told to the page
        self._last_tick: Dict[str, float] = {}
        # Which (connection, strategy, symbol, action) was last dispatched, and on which bar,
        # so a signal reaches each connection once per bar without depending on the display
        # signal log (which dedups per market, not per venue).
        self._dispatched: Dict[Tuple[str, str, str, str], int] = {}
        # position key -> the thread closing it for a missed exit, one at a time per position
        self._catchups: Dict[str, threading.Thread] = {}
        # position key -> (the position, the candle) its strategy was last asked on with the side held
        self._held_asked: Dict[str, Tuple] = {}
        self._held_failed: Dict[str, Tuple] = {}   # the same, for a question that gave no answer
        self.trader = trader.Trader(cfg, publish=self.publish)
        self.accounts = live_accounts.LiveAccountReader(self.trader)
        self.live_positions: List[Dict] = []
        # Auto ideas: off until the person turns it on. It has no way to the trader (auto_ideas.py).
        self.auto_ideas = auto_ideas.Engine(publish=self.publish)
        # the last cached read of each account, for the goal: never a new one
        auto_ideas.read_live = lambda: {n: {"equity_usd": (e or {}).get("balance"), "loss_room_usd": (e or {}).get("loss_room")}
                                        for n, e in self.accounts.public_snapshot().items()}
        self._bets: Optional[Dict] = None   # effective-independent-bets, warmed in the background
        self.ccxt_status = {"installing": False, "error": None}
        self._exchanges: Optional[List[Dict]] = None
        # Floor-hit odds are computed off the page, in a background thread, and read from here.
        # ``None`` means "not computed yet"; the page shows nothing rather than waiting.
        self._floor_odds: Optional[Dict] = None
        self._floors_read: Dict = {}   # the last ``Trader.floors()`` of the slow loop
        # Paper progress for the next step, worked out on its own thread (``_paper_progress``).
        self._paper_prog_lock = threading.Lock()
        self._paper_prog: Dict = {"rows": None, "at": 0.0, "busy": False}

    # ---- pub/sub
    def publish(self, event: str, payload) -> None:
        text = payload.text() if isinstance(payload, busy.State) else json.dumps(plain_words.payload(payload), default=str)
        msg = f"event: {event}\ndata: {text}\n\n"
        with self.lock:
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass

    #: how old the paper progress shown with the next step may get before it is worked out again.
    #: It counts whole days and closed trades, and one pass replays every paper track.
    PAPER_PROGRESS_EVERY = 300.0

    def _paper_progress(self) -> Optional[List[Dict]]:
        """How far each paper track is, from the last time it was worked out; None before the first.

        The state read runs every couple of seconds and must answer at once, while this replays
        every paper track and can wait for a venue's candles. So it is done on its own thread,
        one at a time, and a failure keeps the last answer."""
        with self._paper_prog_lock:
            p = self._paper_prog
            if not p["busy"] and time.time() - p["at"] >= self.PAPER_PROGRESS_EVERY:
                p["busy"] = True
                threading.Thread(target=self._refresh_paper_progress, daemon=True, name="paper-progress").start()
            return p["rows"]

    def _refresh_paper_progress(self) -> None:
        rows = None
        try:
            rows = [{"strategy": t["strategy"], "symbol": t["symbol"], "ready": r.get("ready"),
                     "trades": r.get("trades"), "trades_need": r.get("trades_need"),
                     "days": r.get("days"), "days_need": r.get("days_need")}
                    for t in paper.tracks(self.cfg) for r in [t.get("readiness")] if r]
        except Exception:  # noqa: BLE001 - a nicety; the last answer stays
            pass
        with self._paper_prog_lock:
            if rows is not None:
                self._paper_prog["rows"] = rows
            self._paper_prog.update(at=time.time(), busy=False)

    def snapshot(self) -> Dict:
        """The page's state, begun after this call. One is worked out at a time, for all who ask."""
        return self._gate.shared.get("state", self._build_state, keep=True)

    def state_for_page(self) -> Tuple[Dict, int]:
        """(state, 0), or on a computer too busy to make a new one in time the last one and how many
        seconds old it is: never one from before the last change made on the page."""
        shared = self._gate.shared
        try:
            return shared.get("state", self._build_state, keep=True, aside=True, wait=busy.STATE_WAIT), 0
        except busy.Late:
            old = shared.last("state", after=self._acted)
            if old is None:
                raise
            return old[0], max(1, int(old[1]))

    def push_state(self, wait: float = 0.0) -> None:
        """Tell every open page the state as it is from now. The loops only ask for it: it is worked out
        on another thread. ``wait``: for an action on the page, whose result is then sent before its answer."""
        if self._pusher is None:   # nothing runs yet
            return self.publish("state", self.snapshot())
        self._pusher.ask(wait)

    def _build_state(self) -> Dict:
        begun, at = time.monotonic(), int(time.time())   # its clock is when it was begun: its age counts from there
        watching = watched()     # files: never under the lock
        with self.lock:
            items = {k: {f: (dict(v) if isinstance(v, dict) else v) for f, v in item.items()
                         if f not in BACKTEST_FIELDS}  # backtest lives in the Library
                     for k, item in self.items.items()}
            ws = dict(self.ws)
        active = []
        for a in watching:
            key = f"{a['strategy']}:{a['symbol']}"
            live = items.get(key) or {
                "id": key, "strategy": a["strategy"], "symbol": a["symbol"], "state": "Loading",
                "timeframe": None, "mode": None, "price": None, "candle": None, "fresh_signal": False,
                "signal": None, "open_trade": None, "pending": None, "last_exit": None}
            trade = {"connection": None, "mode": "off", **(a.get("trade") or {})}
            # The per-connection list is named ``connections`` here, not ``trades``: the
            # snapshot item strips the backtest ``trades`` field, and the two must not clash.
            active.append({**live, "activated_at": a.get("activated_at"), "trade": trade,
                           "connections": a.get("trades") or entry_trades(a)})
        ws["phoenix_rpm"] = round(data.phoenix.requests_per_minute(), 1)
        from . import __version__, next_step, remote
        try:
            # for this computer's own page: is the remote link on, what may it do, who is in.
            # The remote listener takes this key out before it answers.
            link = remote.link_info()
        except Exception:  # noqa: BLE001 - the banner must never break the page
            link = None
        summ = versions.annotate(deployments.summary(), self.cfg)
        # "What is next": the one derivation of where the user is on the path, so the Overview
        # and the Desk cannot disagree with the CLI. Read-only; the post-Live journeys come from
        # the last cached account read, never a fresh venue call (see live_accounts).
        try:
            acct = self.accounts.public_snapshot()
            journeys = [{"connection": name, "steps": e["journey"]}
                        for name, e in acct.items() if e.get("journey")]
            conns = self.trader.connections()
            positions = list(self.trader.positions().values())
            stgs = deployments.stages()
            # Paper readiness feeds the Paper step (days, trades). Never worked out here: it
            # replays every paper track and may wait for a venue (``_paper_progress``). A track
            # stopped since the kept answer was worked out is left out.
            on_paper = {(r["strategy"], r["symbol"]) for r in summ if r.get("stage") == "paper"}
            paper_rows = [p for p in (self._paper_progress() or []) if (p["strategy"], p["symbol"]) in on_paper] \
                if on_paper else None
            # Live attention: what needs the user before anything is quiet. All from the last
            # cached reads, never a fresh venue call.
            attention = None
            if any(r.get("stage") == "live" for r in summ):
                floored = [name for name, e in acct.items()
                           if isinstance((e or {}).get("loss_room"), (int, float)) and e["loss_room"] <= 0]
                attention = {"approvals": len(self.trader.approvals(pending_only=True)),
                             "floored": floored, "killed": bool(self.trader.kill_on())}
            nxt = next_step.compute(state.onboarding(), stgs, summ,
                                    conns, positions, journeys, paper_rows, attention, first_run.for_next())
            # Any goal chips the connected venues' catalog entries carry (dormant until a venue
            # populates them). Shown in the goal box when that exchange is connected.
            from . import adapters as _adapters
            vg = []
            for name, c in conns.items():
                g = _adapters.catalog_goals_for_kind(c.get("kind"))
                if g:
                    vg.append({"venue": name, "goals": g})
            nxt["venue_goals"] = vg
        except Exception:  # noqa: BLE001 - the next hint is a nicety; never fail the snapshot for it
            nxt = None
        snap = busy.State({
            "server_time": at, "ws": ws, "active": active, "version": __version__,
            "ui_build": ui_fingerprint(),
            "deployments": summ, "next": nxt,
            "signal_log": signal_log(), "trading": self.trading_snapshot(),
            "remote_link": link, "chat": _chat_dot()})
        took = time.monotonic() - begun
        if took > busy.STATE_WAIT:     # so slow that parts of it are old already: it says so
            snap["behind_s"] = int(took)
        return snap

    # ---- evaluation
    def _refresh_pair(self, source: str, symbol: str, timeframe: str, known_is_done: bool = False) -> None:
        """Read a market's closed candles again and decide on them. ``known_is_done``: nothing is worked out
        again when the newest closed candle is the one that was decided on already, unless a position is open
        there (an exit it owes is tried again)."""
        pair = (source, symbol, timeframe)
        candles = _load_candles(source, symbol, timeframe, loop=True)
        with self.lock:
            old = self.candles.get(pair) or []
            if candles:     # one that closed while these were read came in through the stream already
                candles += [c for c in old if c["ts"] > candles[-1]["ts"]]
            self.candles[pair] = candles
            same = bool(old and candles and old[-1]["ts"] == candles[-1]["ts"])
        if known_is_done and same and not self._pair_has_open(*pair):
            return
        self._recompute(source, symbol, timeframe)

    #: seconds until markets that could not be read after a reconnect are tried again
    CATCH_UP_AGAIN = 10.0

    def _catch_up_stream(self, key: str, sock: WebSocket) -> None:
        """Candles that closed while the stream was away, read beside the stream. The venue ends a stream
        that gets no answer to its ping for a minute, and with many markets this takes longer: read first,
        the stream would drop again and again. Ends with the connection it was started for."""
        left = sorted({tuple(s.split("@kline_")) for s in key.split("/")})
        while left:
            failed = []
            for sym, tf in left:
                if self._sock is not sock:
                    return
                try:
                    self._refresh_pair("binance", sym.upper(), tf, known_is_done=True)
                except Exception:  # noqa: BLE001 - network errors: once more in a moment
                    failed.append((sym, tf))
            self.push_state()
            left = failed
            if left:
                time.sleep(self.CATCH_UP_AGAIN)

    def _recompute(self, source: str, symbol: str, timeframe: str, only: Optional[str] = None) -> None:
        """Every strategy watched on this market, decided on its candles. Those of Auto ideas run in a
        locked process (``locked_code``) and may be slow to answer, so each is done beside this, on a
        thread of its own that comes back here with ``only`` its name."""
        with self.lock:
            candles = list(self.candles.get((source, symbol, timeframe), []))
            forming = self.forming.get((source, symbol, timeframe))
        if not candles:
            return
        held: Optional[Dict] = None
        for a in watched():
            if a["symbol"] != symbol:
                continue
            if held is None:
                held = self.trader.positions()
            # Each row from its own locked version (versions.py): the card and the paper record
            # from the paper row's, each connection from its live row's, and a position opened
            # under an older version from that one, for its exits only. One evaluation per version.
            if only is not None and a["strategy"] != only:
                continue
            p = versions.plan(a, self.cfg, held)
            if only is None and any(map(locked_code.runs_locked, versions.strategies_in(p))):
                self._beside(a["strategy"], (source, symbol, timeframe))
                continue
            done: Dict = {}
            try:
                asks = self._to_ask(p, candles, source, timeframe)
            except Exception:  # noqa: BLE001 - a question more must never hold up the usual exits
                traceback.print_exc()
                asks = {}
            answers: Dict = {}

            def run(s: spec.Strategy, log: bool) -> Dict:
                k = s.fingerprint or id(s)
                if k not in done:
                    sides = tuple(sorted({side for side, _ in asks.get(k, {}).values()}))
                    try:
                        item, new_sig = evaluate(s, symbol, candles, self.cfg, log=log, source=source,
                                                 **({"held": sides} if sides else {}))
                        answers[k] = item.pop("held", {})   # for the engine, never for the page
                    except Exception as e:  # noqa: BLE001
                        item, new_sig = {"id": f"{s.name}:{symbol}", "strategy": s.name, "symbol": symbol,
                                         "timeframe": timeframe, "state": "Error", **certs.fields(e)}, None
                    if forming:
                        item["candle"] = forming
                        _mark(item, forming["close"])
                        item["price_ts"] = forming.get("price_ts")
                        _apply_pending(item, forming)
                    done[k] = (item, new_sig)
                return done[k][0]

            card = p["card"]
            cs = card["strategy"] if card else None
            if card and cs is None:
                with self.lock:
                    self.items[f"{a['strategy']}:{symbol}"] = {
                        "id": f"{a['strategy']}:{symbol}", "strategy": a["strategy"], "symbol": symbol,
                        "timeframe": None, "state": "Error", "error": f"Opens nothing: {card['problem']}.",
                        "version_problem": card["problem"], "signal": None, "open_trade": None,
                        "pending": None, "last_exit": None, "fresh_signal": False}
            elif cs is not None and cs.timeframe == timeframe and source in entry_sources(cs, self.cfg, a):
                item = run(cs, True)
                item["sources"] = sorted(entry_sources(cs, self.cfg, a))
                with self.lock:
                    self.items[item["id"]] = item
                new_sig = done[cs.fingerprint or id(cs)][1]
                if new_sig:
                    self.publish("signal", new_sig)
            groups: Dict = {}
            for c in p["conns"]:
                s = c["strategy"]
                if s is None or s.timeframe != timeframe or source_for_conn(s, c["connection"], self.cfg) != source:
                    continue
                g = groups.setdefault(s.fingerprint or id(s), (s, {}, {}))
                (g[2] if c["exits_only"] else g[1])[c["connection"]] = c
            for s, full, exit_only in groups.values():
                item = run(s, False)
                if full:
                    self._maybe_dispatch(s, a, item, candles, source, conns=full)
                if exit_only:
                    self._maybe_dispatch(s, a, item, candles, source, conns=exit_only, exits_only=True)
                both = {**full, **exit_only}
                self._catch_up_exits(s, a, item, candles, source, conns=both)
                k = s.fingerprint or id(s)
                try:
                    self._held_exits(s, a, answers.get(k) or {}, asks.get(k) or {}, candles, source, both)
                except Exception:  # noqa: BLE001 - the same
                    traceback.print_exc()
                self._manage_exits(s, a, candles, source, conns=both)

    #: how often a locked strategy that gave no answer is asked again for the same candle
    LOCKED_TRIES = 5

    def _beside(self, name: str, pair: Tuple[str, str, str]) -> None:
        """Decide one locked strategy on a thread of its own. One at a time per market: asked again
        while it is busy, it looks once more after. With no answer (its process died or hung) nothing
        opens, and it is tried again once it has rested, so an exit it owed is late, not lost."""
        key = (name, *pair)
        with self.lock:
            busy = self.__dict__.setdefault("_locked_busy", {})
            if key in busy:
                busy[key] = True
                return
            busy[key] = False

        def work() -> None:
            tries = 0
            while True:
                try:
                    self._recompute(*pair, only=name)
                    self.push_state()
                except Exception:  # noqa: BLE001 - never ends the thread before it is off the list
                    traceback.print_exc()
                wait, tries = locked_code.retry_in(name), tries + 1
                with self.lock:
                    more, busy[key] = busy[key], False
                    if not more and (wait is None or tries >= self.LOCKED_TRIES):
                        del busy[key]
                        return
                if more:
                    tries = 0
                if wait is not None:
                    time.sleep(wait + 0.2)
        threading.Thread(target=work, daemon=True, name="locked-strategy").start()

    # ---- trading
    def _maybe_dispatch(self, s: spec.Strategy, entry: Dict, item: Dict,
                        candles: List[dict], source: str, conns: Optional[Dict] = None,
                        exits_only: bool = False) -> None:
        """A fresh signal computed on ``source``'s candles, routed to the connections that
        trade on ``source`` -- and only those, so a stop computed on one venue's prices is
        never placed on another's. Built from the item's own signal (not the shared log) so
        two venues sharing a candle time each still get it."""
        if not item.get("fresh_signal") or not candles:
            return
        sd = item.get("signal") or {}
        if sd.get("action") not in ("long", "short", "flat"):
            return
        last = candles[-1]
        sig = {"strategy": s.name, "symbol": item["symbol"], "bar_ts": last["ts"],
               "action": sd["action"], "price": last["close"], "stop": sd.get("stop"),
               "target": sd.get("target"), "reason": sd.get("reason")}
        self._dispatch(s, entry, sig, source, conns=conns, exits_only=exits_only)

    def _dispatch(self, s: spec.Strategy, entry: Dict, sig: Dict, source: str,
                  conns: Optional[Dict] = None, exits_only: bool = False) -> None:
        """Send one signal to every connection on ``source``, each in its own mode. Each is
        sized, checked (same hard limits, counted across all connections) and approved by the
        trader on its own; an exit reaches a connection whatever its mode, including off.

        ``conns`` limits it to the connections this version decides for (``versions.plan``).
        ``exits_only`` is for a position opened under another version than its row runs now, or
        a row whose copy cannot be used: only a way out reaches it (a flat, or a turn to the other
        side read as a flat), never an entry."""
        held = self.trader.positions() if exits_only else None
        for t in entry_trades(entry):
            conn = t["connection"]
            if conns is not None and conn not in conns:
                continue
            if source_for_conn(s, conn, self.cfg) != source:
                continue
            mode = t.get("mode", "off")
            info = (conns or {}).get(conn) or {}
            send = dict(sig)
            if exits_only:
                pos = (held or {}).get(f"{conn}:{sig['symbol']}")
                if not pos or pos.get("strategy") != s.name:
                    continue
                if not (sig["action"] == "flat" or (sig["action"] in ("long", "short")
                                                    and sig["action"] != pos.get("side"))):
                    continue
                send.update(action="flat", stop=None, target=None,
                            fingerprint=pos.get("fingerprint"), any_version=False)
            else:
                send.update(fingerprint=s.fingerprint,
                            any_version=bool((info.get("row") or {}).get("follows")))
            dk = (conn, s.name, sig["symbol"], send["action"])
            with self.lock:
                if self._dispatched.get(dk) == sig["bar_ts"]:
                    continue
                self._dispatched[dk] = sig["bar_ts"]
            self._run_signal(s, conn, mode, send)

    def _catch_up_exits(self, s: spec.Strategy, entry: Dict, item: Dict, candles: List[dict],
                        source: str, conns: Optional[Dict] = None) -> None:
        """Close a live position whose own trade the strategy has since left by an exit signal
        the engine never sent (asleep or stopped on the exit bar: by the next bar the simulated
        position is flat, so no exit signal comes again). Reaches the same connections a normal
        exit reaches, whatever their mode, on the same price source. ``trader.missed_exit``
        decides, strictly; when it is not certain nothing happens."""
        trades = item.get("trades")
        if not isinstance(trades, list) or not candles or item.get("state") == "Error":
            return
        candle_ts = [c["ts"] for c in candles]
        now_side = strategy_side(item)
        held = self.trader.positions()
        for t in entry_trades(entry):
            conn = t["connection"]
            if conns is not None and conn not in conns:
                continue
            if source_for_conn(s, conn, self.cfg) != source:
                continue
            key = f"{conn}:{item['symbol']}"
            pos = held.get(key)
            if not pos or pos.get("pending_close"):
                continue   # nothing held, or a refused close already retried on its own schedule
            sim, why = trader.missed_exit(pos, s.name, item["symbol"], s.timeframe, candle_ts, trades, now_side)
            if sim is None:
                continue
            with self.lock:
                running = self._catchups.get(key)
                if running is not None and running.is_alive():
                    continue
                th = threading.Thread(target=self._run_catch_up, args=(key, pos, sim, why), daemon=True)
                self._catchups[key] = th
            th.start()

    def _to_ask(self, p: Dict, candles: List[dict], source: str, timeframe: str) -> Dict:
        """The real positions whose strategy may have to be asked with the side really held, per
        version: {version: {connection: (side, mark)}}. Once per position and closed candle, and
        never on a candle that had closed when the position opened."""
        out: Dict = {}
        last = candles[-1]["ts"]
        for c in p["conns"]:
            s, pos = c["strategy"], c.get("position")
            if s is None or not pos or s.timeframe != timeframe or \
                    source_for_conn(s, c["connection"], self.cfg) != source:
                continue
            if pos.get("provisional") or pos.get("pending_close") \
                    or pos.get("side") not in ("long", "short") \
                    or (pos.get("timeframe") and pos["timeframe"] != timeframe) \
                    or not trader.opened_before_close(pos, last, data.timeframe_ms(timeframe)):
                continue
            mark = (pos.get("order_id"), pos.get("opened_at"), last)
            if self._held_asked.get(f"{c['connection']}:{pos['symbol']}") != mark:
                out.setdefault(s.fingerprint or id(s), {})[c["connection"]] = (pos["side"], mark)
        return out

    def _held_exits(self, s: spec.Strategy, entry: Dict, answers: Dict, asks: Dict, candles: List[dict],
                    source: str, conns: Dict) -> None:
        """Act on what the strategy answered for the side really held (``evaluate``'s ``held``): a
        flat, or a turn to the other side, closes that position through the usual exit path. It
        opens nothing, and a position the catch-up is closing now is left to it."""
        last = candles[-1]
        for conn, (side, mark) in asks.items():
            if conn not in conns or side not in answers:
                continue   # not asked: the simulation holds the same side, or the candle brought a signal
            key, got = f"{conn}:{entry['symbol']}", answers[side]
            if isinstance(got, Exception):   # asked again with the next look at this candle
                if self._held_failed.get(key) != mark:
                    self._held_failed[key] = mark
                    self.publish("trade", trader._journal(
                        "failed", connection=conn, strategy=s.name, symbol=entry["symbol"], action="exits",
                        error=f"the strategy gave no answer for the open {side} position ({got}); it is asked "
                              f"again, and its stop stays at the venue"))
                continue
            self._held_asked[key] = mark
            running = self._catchups.get(key)
            if got["action"] not in ("long", "short", "flat") or got["action"] == side \
                    or (running is not None and running.is_alive()):
                continue
            pos = self.trader.positions().get(key)
            if not pos or (pos.get("order_id"), pos.get("opened_at")) != mark[:2]:
                continue
            self._dispatch(s, entry, {
                "strategy": s.name, "symbol": entry["symbol"], "bar_ts": last["ts"], "action": "flat",
                "price": last["close"], "stop": None, "target": None, "reason": got.get("reason")},
                source, conns={conn: conns[conn]}, exits_only=True)

    def _run_catch_up(self, key: str, pos: Dict, sim: Dict, why: str) -> None:
        try:
            self.trader.catch_up_exit(key, pos, sim, why)
        except Exception as e:  # noqa: BLE001 - never let a trading error kill the live loop
            self.publish("trade", trader._journal("failed", connection=pos.get("connection"),
                                                  symbol=pos.get("symbol"), action="close", error=str(e)))
        self.push_state()

    def _run_signal(self, s: spec.Strategy, connection: str, mode: str, sig: Dict) -> None:
        try:
            v1 = signals.make(s.name, s.version, sig["symbol"], data.timeframe_ms(s.timeframe),
                              s.timeframe, sig["bar_ts"], sig["action"], sig["price"],
                              sig["stop"], sig["target"], sig["reason"])
        except ValueError:
            return  # not a tradable action
        # The version it comes from, stored on the position it opens; ``any_version`` only for a
        # row that follows the files (the lock is off), as before versions were kept.
        fp = sig.get("fingerprint", s.fingerprint)
        if fp:
            v1["fingerprint"] = fp
        if sig.get("any_version"):
            v1["any_version"] = True
        events.carry(v1, s)   # this version's own event pause, when it opts in
        # ``deployed``: a live row is behind it, so the trader reads that row again before an entry
        settings = {"connection": connection, "mode": mode, "deployed": True}

        def run():
            try:
                self.trader.handle_signal(v1, settings, s.risk)
            except Exception as e:  # noqa: BLE001 - never let a trading error kill the live loop
                self.publish("trade", trader._journal("failed", signal=v1["id"], error=str(e)))
            self.push_state()

        threading.Thread(target=run, daemon=True).start()

    def _manage_exits(self, s: spec.Strategy, entry: Dict, candles: List[dict], source: str,
                      conns: Optional[Dict] = None) -> None:
        """At a candle close, apply the strategy's extra exits (time limit) to each position it
        holds on a connection that trades on ``source``'s prices -- the same candles the
        backtest of it runs on. Only a connection that holds a position of this strategy gets a
        thread; the trader itself checks each closed bar once."""
        rules = exits.effective(s, self.cfg)
        if not rules or not candles:
            return
        held = self.trader.positions()
        for t in entry_trades(entry):
            conn = t["connection"]
            if conns is not None and conn not in conns:
                continue
            pos = held.get(f"{conn}:{entry['symbol']}")
            if not pos or pos.get("strategy") != s.name or source_for_conn(s, conn, self.cfg) != source:
                continue

            def run(conn=conn):
                try:
                    if self.trader.manage_exits(s.name, entry["symbol"], conn, candles, s.timeframe, rules):
                        self.push_state()
                except Exception as e:  # noqa: BLE001 - never let a trading error kill the live loop
                    self.publish("trade", trader._journal("failed", connection=conn, strategy=s.name,
                                                          symbol=entry["symbol"], error=str(e), action="exits"))

            threading.Thread(target=run, daemon=True).start()

    def trading_snapshot(self) -> Dict:
        summ = self.trader.summary()
        live = {f"{p['connection']}:{p['symbol']}": p.get("live") for p in self.live_positions}
        for pos in summ["positions"]:
            pos["live"] = live.get(f"{pos['connection']}:{pos['symbol']}")
        add_market_hours(self.cfg, summ["positions"])
        for a in summ.get("approvals", []):   # a fresh re-price so each card shows the real trade
            try:
                a["quote"] = self.trader.approval_quote(a)
            except Exception:  # noqa: BLE001 - a quote is a nicety; never break the snapshot
                a["quote"] = None
        from .adapters import ccxt_connector, local_adapters
        summ["ccxt"] = {"installed": ccxt_connector.ccxt_available(), **self.ccxt_status}
        summ["local_adapters"] = local_adapters()
        # The live account read for each connection: real balance, the venue's own loss room,
        # the read time and any error. Cached and rate-limited; see live_accounts.py.
        summ["live_accounts"] = self.accounts.public_snapshot()
        # a loss floor to suggest for an account waiting to start, from its own loss room (the
        # same rule as Finish setup). Only a suggestion: the user types or picks it themselves.
        for name, c in ((summ.get("accounts") or {}).get("connections") or {}).items():
            if c.get("hold") and c["hold"].get("kind") == "changed":
                live = (summ["live_accounts"].get(name) or {}).get("summary")
                c["hold"]["suggested_floor"] = risk.recommend_limits(live)["limits"].get("max_total_loss_usd") \
                    if live else None
        summ["position_check"] = busy.position_check(summ["checks"], self.trader.positions(), self._round_done)
        summ["effective_bets"] = self._bets   # warmed by reconcile_loop; never fetched here
        # Read-only, non-blocking: whatever the background thread last computed, or None.
        summ["floor_odds"] = self._floor_odds
        try:   # masked forms only: an alert's address or token never leaves alerts.py
            summ["alerts"] = alerts.status()
        except Exception:  # noqa: BLE001 - a status card is never worth breaking the snapshot
            summ["alerts"] = None
        try:   # the "tell me when" price watches: names and state only, no address, no key
            summ["market_alerts"] = market_alerts.status()
            market_alerts.start_if_needed()   # pick up a watch the command line just added
        except Exception:  # noqa: BLE001 - a status card is never worth breaking the snapshot
            summ["market_alerts"] = None
        # The agent's own actions (builds, backtests, deployments) are written to the STATE journal, not
        # the trade journal -- the trade journal must stay trades only, because the risk gate counts
        # today's closes and this hour's opens from its last rows. Merge those agent actions in here,
        # newest first, so the Agents feed shows every one with its own fields.
        extra = [e for e in state.read_journal() if e.get("event") == "deployment" or e.get("source")]
        if extra:
            summ["journal"] = sorted((summ.get("journal") or []) + extra,
                                     key=lambda e: e.get("at") or 0, reverse=True)[:500]
        # The three delay buckets and price move for each trade that carries timing marks, computed
        # once here so the trade detail reads one tested shape. Rows without marks (old, or a paper
        # trade that has no order) get nothing, never zeros. A bad row never breaks the snapshot.
        for row in summ.get("journal") or []:
            if row.get("timing"):
                try:
                    row["delay"] = leadtime.buckets(row)
                except Exception:  # noqa: BLE001
                    pass
        return summ

    def _refresh_bets(self) -> None:
        """Warm the effective-bets summary off the request path. ``effective_bets_for`` caches
        for a few minutes per position set, so this is cheap on most ticks and never blocks the
        page: ``trading_snapshot`` only reads ``self._bets``."""
        try:
            self._bets = effective_bets_for(self.cfg, list(self.trader.positions().values()))
        except Exception:  # noqa: BLE001 - a report-only extra must never break reconciliation
            traceback.print_exc()
    def floor_odds_loop(self) -> None:
        """Recompute the floor-hit odds off the page. It reads account balances, so it is kept
        slow and off the hot path: the page always reads the last cached result and never waits
        on this. A failure here must never take a thread or the page down."""
        while True:
            try:
                if self.trader.connections():
                    # read once, used by both when it is long enough: what the page adds makes no
                    # venue call of its own
                    pool = floor_odds.collect_r_multiples(self.cfg, self.trader)
                    room = self._floors_read = self.trader.floors()   # /api/size-rule reads it too
                    self._floor_odds = {"at": int(time.time()),
                                        **floor_odds.reports(self.cfg, self.trader, pool=pool, floors=room),
                                        "odds": odds.reports(self.cfg, room, odds.collect(self.cfg, self.trader, pool),
                                                             self.accounts.public_snapshot(),
                                                             paths=odds.PAGE_PATHS)["connections"]}
                    self.push_state()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(120)

    def review_loop(self) -> None:
        """Run the scheduled journal review when it is due. Read-only: ``review.run_scheduled``
        only reads the recorded files and writes a report; it never touches an order, mode,
        limit or connection. A failure here must never take a thread or the page down, and the
        cadence defaults to off, so this loop does nothing until the user turns it on."""
        while True:
            try:
                # read the schedule fresh each tick, so `review --schedule` from the CLI
                # takes effect without restarting the dashboard
                res = review.run_scheduled(state.load_config(), publish=self.publish)
                if res:
                    self.push_state()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(60)

    WHATIF_POOLS_EVERY = 300.0

    def whatif_pools(self) -> Optional[Dict]:
        """The paper and past-test pools of the What if page, from the last time they were worked
        out; None before the first. Only an open page asks for them. Replaying every paper track
        takes many seconds, so it has its own thread, one at a time, and never holds a request."""
        with self._paper_prog_lock:
            p = self.__dict__.setdefault("_wi_pools", {"ready": None, "at": 0.0, "busy": False})
            if not p["busy"] and time.time() - p["at"] >= self.WHATIF_POOLS_EVERY:
                p["busy"] = True
                threading.Thread(target=self._refresh_whatif_pools, daemon=True, name="whatif-pools").start()
            return p["ready"]

    def _refresh_whatif_pools(self) -> None:
        from . import whatif_scenario
        ready = None
        try:
            ready = whatif_scenario.replayed(self.cfg)
        except Exception:  # noqa: BLE001 - the last answer stays; the first failure shows no pool
            traceback.print_exc()
        with self._paper_prog_lock:
            p = self._wi_pools
            p.update(ready=ready or p["ready"] or {"paper": [], "backtest": []}, at=time.time(), busy=False)

    def whatif_loop(self) -> None:
        """Fill the What-if outcome cache in the background, one market at a time. Read-only:
        it reads the journal, the signal log and price history and writes an outcome cache; it
        never touches an order, mode, limit or connection, and a failure here must never take a
        thread or the page down. It runs on its own slow cadence, not on any page poll and not
        from the trading loop, so a price-fetch error here cannot disturb trading. A refresh
        that found new finished outcomes pushes a fresh snapshot so the page updates. Trading
        keeps priority: only a few markets are touched per round, with a pause between each, and
        a source whose venue is busy with trading is skipped (``refresh`` checks the limiter).
        When every signal is already judged, the round does nothing."""
        time.sleep(180)   # wait a few minutes so the first reconcile and trading settle first
        while True:
            try:
                res = whatif.refresh(cfg=state.load_config(), max_markets=4, pause=2.0)
                if res.get("computed"):
                    self.push_state()
                # finished faster when there is nothing left to do; slower while catching up
                nap = 600 if res.get("done") else 300
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                nap = 300
            time.sleep(nap)

    def after_entry_loop(self) -> None:
        """After the entry (after_entry.py): read the prices after each entry, a few markets a round, on a thread of its own like the
        What-if one. Read-only to trading: it holds no lock of the trader, sends nothing, and a source that trading needs
        goes first. A page that finds something missing asks for a round (``after_entry.asked``); it never waits for it."""
        time.sleep(240)   # after the first reconcile, and after the What-if round has begun
        while True:
            nap = 1800
            try:
                after_entry.asked.clear()
                if not after_entry.refresh(cfg=state.load_config(), max_markets=3, pause=2.0)["done"]:
                    nap = 300
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(60)
            after_entry.asked.wait(nap)

    def reconcile_loop(self) -> None:
        """Check positions at the venues. The first round runs as the dashboard starts and reads
        every connection at once; after that each connection is read at its venue's own pace
        (``Trader.reconcile``). Every connection's last check, or why it failed, goes out in
        ``trading.checks``."""
        unsaved = False
        self._round_done = time.monotonic()
        while True:
            try:
                # the user's switch-off rules, also after a restart or a change of default
                if self.trader.check_switch_off():
                    self.push_state()
                before = len(self.trader.positions())
                checks = self.trader.checks()
                self.live_positions = self.trader.reconcile()
                if self.live_positions or before:
                    self.publish("positions", {"positions": self.live_positions})
                    self._refresh_bets()
                    if len(self.trader.positions()) != before or _check_view(self.trader.checks()) != _check_view(checks):
                        self.push_state()
                else:
                    self.live_positions = []
                    self._bets = None
                if bool(kept.status()) != unsaved:   # the notice about the disk comes and goes with it
                    unsaved = not unsaved
                    self.push_state()
                # a round that really finished: the still-alive ping goes only while these come
                alerts.beat("reconcile")
                self._round_done = time.monotonic()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(15)

    def entry_retry_loop(self) -> None:
        """Try again the entries that failed for a passing reason and are due (entry_retry.py)."""
        while True:
            try:
                if self.trader.run_entry_retries():
                    self.push_state()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(5)

    def accounts_loop(self) -> None:
        """Read each connection's live account on a slow cadence. The reader itself enforces
        the per-connection interval (never more often than 60s), so this loop just wakes often
        enough to pick up a newly added connection and to refresh what is due. A changed state
        is published so the page updates without waiting for the next event."""
        while True:
            try:
                before = self.accounts.public_snapshot()
                self.accounts.refresh_due()
                if self.accounts.public_snapshot() != before:
                    self.push_state()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(15)

    def install_ccxt(self) -> None:
        from .adapters import ccxt_connector
        self.ccxt_status = {"installing": True, "error": None}
        self.push_state()
        try:
            ccxt_connector.ensure_ccxt()
            self.ccxt_status = {"installing": False, "error": None}
        except Exception as e:  # noqa: BLE001
            self.ccxt_status = {"installing": False, "error": str(e)}
        self._exchanges = None
        self.push_state()

    def exchanges(self) -> Dict:
        from .adapters import NATIVE_EXCHANGES, ccxt_connector, local_adapters
        installed = ccxt_connector.ccxt_available()
        if installed and self._exchanges is None:
            self._exchanges = ccxt_connector.futures_exchanges()
        return {"ccxt_installed": installed, **self.ccxt_status, "costs_known": costs.venues(),
                "exchanges": NATIVE_EXCHANGES + (self._exchanges or []),
                "local_adapters": local_adapters()}

    def set_trade_settings(self, strategy: str, symbol: str, connection: Optional[str], mode: str,
                           source: str = "dashboard") -> Dict:
        return set_trade_settings(strategy, symbol, connection, mode, source=source)

    def sync_active(self) -> None:
        """(Re)load the active set: fetch history for new pairs, drop removed ones, restart the stream."""
        try:   # rows from before versions were kept are locked to their files as they are now
            versions.ensure_locked(tags=deployments.DASHBOARD)
            versions.cleanup()
        except Exception:  # noqa: BLE001 - they run as before, and are tried again at the next sync
            traceback.print_exc()
        act = watched()
        pairs = set()
        held = self.trader.positions()
        for a in act:
            # every version in play subscribes its own timeframe and source: the paper row's, each
            # live row's, and that of a position still open under an older one
            for s in versions.strategies_in(versions.plan(a, self.cfg, held)):
                for src in entry_sources(s, self.cfg, a):
                    pairs.add((src, a["symbol"], s.timeframe))
        ids = {f"{a['strategy']}:{a['symbol']}" for a in act}
        with self.lock:
            for k in list(self.items):
                if k not in ids:
                    del self.items[k]
            known = set(self.candles)
        self.push_state()
        for pair in sorted(pairs):
            try:
                self._refresh_pair(*pair) if pair not in known else self._recompute(*pair)
            except Exception:  # noqa: BLE001
                traceback.print_exc()

        streamed = {p for p in pairs if p[0] == "binance"}
        now = time.time()
        with self.lock:
            # New pairs get a small random first-poll time so a restart does not fire every
            # pair's price and candle fetch in one burst against the same source.
            self._poll = {p: self._poll.get(p) or _staggered(now) for p in pairs - streamed}
            self.ws["sources"] = sorted({p[0] for p in pairs})
            self.ws["polled"] = sorted(f"{sym} {tf} ({src})" for src, sym, tf in pairs - streamed)
        streams = sorted(f"{sym.lower()}@kline_{tf}" for _, sym, tf in streamed)
        key = "/".join(streams)
        if key != self._streams_key:
            self._streams_key = key
            with self.lock:
                self.ws["streams"] = streams
            if self._sock:
                self._sock.close()  # the stream loop reconnects with the new streams
        self.push_state()

    def _ids_for(self, source: str, symbol: str, timeframe: str) -> List[str]:
        """Active items watching this pair. It may read files, so the caller does not hold the lock."""
        out = []
        with self.lock:
            here = [(i, it.get("sources"), it.get("strategy")) for i, it in self.items.items()
                    if it.get("symbol") == symbol and it.get("timeframe") == timeframe]
        for i, srcs, name in here:
            if srcs is not None:   # set by _recompute from the card's own version
                if source in srcs:
                    out.append(i)
                continue
            try:
                if source in entry_sources(spec.get(name), self.cfg, _entry_for(name, symbol)):
                    out.append(i)
            except spec.SpecError:
                pass
        return out

    def _price_tick(self, source: str, symbol: str, tf: str, candle: Dict) -> None:
        """A new price for a pair: update the forming candle, fill simulated orders, push a tick."""
        now = time.time()
        filled: List[str] = []
        ids = self._ids_for(source, symbol, tf)
        with self.lock:
            self.forming[(source, symbol, tf)] = candle
            ids = [i for i in ids if i in self.items]   # stopped meanwhile
            for i in ids:
                self.items[i]["candle"] = candle
                self.items[i]["price_ts"] = candle.get("price_ts")
                was_pending = self.items[i].get("pending")
                _mark(self.items[i], candle["close"])
                _apply_pending(self.items[i], candle)
                if was_pending and not self.items[i].get("pending"):
                    filled.append(i)
        if filled:
            self.push_state()
            return
        for i in ids:
            if now - self._last_tick.get(i, 0) >= 0.5:
                self._last_tick[i] = now
                with self.lock:
                    it = self.items.get(i)
                    if it is None:
                        continue
                    payload = {"id": i, "symbol": symbol, "price": it["price"],
                               "price_ts": candle.get("price_ts"), "candle": candle,
                               "open_trade": it.get("open_trade")}
                self.publish("tick", payload)

    def poll_loop(self) -> None:
        """Live prices for sources with no WebSocket (Fortell, most user-written ones).

        Two different clocks: the forming candle is re-read every few seconds for the price,
        and the closed candles are re-fetched once, just after each candle closes.
        """
        while True:
            with self.lock:
                pairs = list(self._poll.items())
            now = time.time()
            for pair, st in pairs:
                st = self._poll_pair(pair, st, now)
                with self.lock:
                    if pair in self._poll:
                        self._poll[pair] = st
            alerts.beat("poll")   # this round's reads finished (none hung)
            time.sleep(2)

    def _pair_has_open(self, source: str, symbol: str, tf: str) -> bool:
        """True if any strategy on this (source, symbol, timeframe) holds an open position,
        on paper or live. Paper shows up as an item's ``open_trade``; a live position shows up
        in the trader's book under a connection that trades on this source."""
        ids = self._ids_for(source, symbol, tf)
        with self.lock:
            for i in ids:
                it = self.items.get(i) or {}
                if it.get("open_trade") and it.get("timeframe") == tf:
                    return True
        try:
            held = self.trader.positions()
        except Exception:  # noqa: BLE001 - a read error must not pin the cadence either way
            return False
        for key, pos in held.items():
            conn, _, psym = key.partition(":")
            if psym != symbol:
                continue
            try:
                s = versions.for_position(pos, self.cfg)   # the version it opened under
            except Exception:  # noqa: BLE001
                s = None
            if s is None:
                continue
            if s.timeframe == tf and source_for_conn(s, conn, self.cfg) == source:
                return True
        return False

    def _poll_pair(self, pair, st: Dict, now: float) -> Dict:
        """Poll one pair once, returning its next schedule. A clean poll resets the failure
        count to the normal cadence; a failure backs it off exponentially (capped) rather
        than retrying every 60s, so one rate-limited source cannot hold its own limit down."""
        source, symbol, tf = pair
        tf_s = data.timeframe_ms(tf) / 1000
        try:
            did_work = False
            if now >= st.get("next_close", 0):
                did_work = True
                self._refresh_pair(source, symbol, tf)
                with self.lock:
                    buf = self.candles.get(pair) or []
                last = buf[-1]["ts"] / 1000 if buf else now
                st["next_close"] = last + 2 * tf_s + 2   # the bar after the last closed one
                self.push_state()
            if now >= st.get("next_price", 0):
                did_work = True
                tight = max(15.0, min(tf_s / 20, 60.0))
                # A pair with an open position (paper or live) keeps the tight cadence so
                # fills and stops see prices often; a pair with nothing open relaxes to a few
                # minutes, which is where most of the saved requests come from.
                st["next_price"] = now + (tight if self._pair_has_open(source, symbol, tf)
                                          else POLL_IDLE_PRICE)
                c = data.forming(source, symbol, tf)
                with self.lock:
                    self.ws["polled_ok"] = True
                if c:
                    self._price_tick(source, symbol, tf,
                                     {"open_ts": c["ts"], "close_ts": c["ts"] + data.timeframe_ms(tf),
                                      "open": c["open"], "high": c["high"], "low": c["low"],
                                      "close": c["close"], "price_ts": int(now * 1000)})
            if did_work:                        # an actual poll succeeded: back to the normal cadence
                st["fail"] = 0
        except Exception:  # noqa: BLE001 - one bad source must not stop the others
            fails = st.get("fail", 0) + 1
            st["fail"] = fails
            delay = min(POLL_BACKOFF_BASE * 2 ** (fails - 1), POLL_BACKOFF_MAX)
            st["next_price"] = now + delay
            st["next_close"] = now + delay
            with self.lock:
                self.ws["polled_ok"] = False
            traceback.print_exc()
        return st

    def watch_active_file(self) -> None:
        while True:
            try:
                self._poll_watched_files()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(2)

    def _poll_watched_files(self) -> None:
        """One pass over the files an open page must hear about: the deployments file (what is
        watched) and the news-checks file (a check recorded from the command line). A change to the
        news file publishes a fresh snapshot, so the Activity feed, the waiting count and the alert
        all appear without a reload; the page re-reads the stages from that snapshot's news events."""
        dep = state.home() / deployments.FILE
        m = dep.stat().st_mtime if dep.exists() else 0.0
        if m != self._active_mtime:
            self._active_mtime = m
            self.sync_active()
        news = state.home() / newsgate.FILE
        try:
            st = news.stat()
            nm = (st.st_mtime, st.st_size)   # size too: two appends in one second still differ
        except OSError:
            nm = (0.0, 0)
        if nm != self._news_mtime:
            self._news_mtime = nm
            self.push_state()
        try:   # a price watch the command line added, or one that was just told
            seen = market_alerts.signature()
        except Exception:  # noqa: BLE001 - a damaged file costs this notice only
            seen = self._market_seen
        if seen != self._market_seen:
            self._market_seen = seen
            market_alerts.start_if_needed()
            self.push_state()
        self._watch_remote()

    def _watch_remote(self) -> None:
        """A sign-in over the link, or a changed right (also from the command line), must reach
        this computer's page within seconds: the banner is how the user notices someone got in."""
        from . import remote
        try:
            link = remote.link_info()
        except Exception:  # noqa: BLE001 - the same reading that the snapshot guards
            return
        before, self._remote_seen = self._remote_seen, link
        if before is not None and before != link:
            self.push_state()

    def stream_loop(self) -> None:
        backoff = 1
        while True:
            key = self._streams_key
            if not key:
                time.sleep(1)
                continue
            try:
                self._sock = WebSocket(WS_BASE + key)
                with self.lock:
                    self.ws["connected"] = True
                self.publish("ws", {"connected": True})
                backoff = 1
                threading.Thread(target=self._catch_up_stream, args=(key, self._sock), daemon=True,
                                 name="stream-catch-up").start()
                for msg in self._sock.messages():
                    if key != self._streams_key:
                        break
                    self._on_message(msg)
            except Exception:  # noqa: BLE001 - network errors: reconnect
                pass
            finally:
                if self._sock:
                    self._sock.close()
                self._sock = None
                with self.lock:
                    self.ws["connected"] = False
                self.publish("ws", {"connected": False})
            if key == self._streams_key:  # dropped, not a deliberate restart
                time.sleep(backoff)
                backoff = min(backoff * 2, 30)

    def _on_message(self, msg: str) -> None:
        d = json.loads(msg).get("data", {})
        k = d.get("k")
        if not k:
            return
        symbol, tf, source = k["s"].upper(), k["i"], "binance"
        now = time.time()
        candle = {"open_ts": k["t"], "close_ts": k["T"] + 1, "open": float(k["o"]), "high": float(k["h"]),
                  "low": float(k["l"]), "close": float(k["c"]), "price_ts": d.get("E", int(now * 1000))}
        with self.lock:
            self.ws["last_message_at"] = int(now)
        if k.get("x"):  # candle closed: append it and evaluate immediately
            closed = {"ts": k["t"], "open": float(k["o"]), "high": float(k["h"]), "low": float(k["l"]),
                      "close": float(k["c"]), "volume": float(k["v"])}
            with self.lock:
                buf = self.candles.get((source, symbol, tf)) or []
                gap = not buf or buf[-1]["ts"] + data.timeframe_ms(tf) < closed["ts"]
            if gap:     # candles before this one are still missing (the catch-up is not here yet): never decide on a hole
                before = _load_candles(source, symbol, tf, loop=True)
                with self.lock:
                    self.candles[(source, symbol, tf)] = before
            with self.lock:
                buf = self.candles.setdefault((source, symbol, tf), [])
                if not buf or buf[-1]["ts"] < closed["ts"]:
                    buf.append(closed)
                    del buf[:-BARS]
                self.forming.pop((source, symbol, tf), None)
            self._recompute(source, symbol, tf)
            self.push_state()
            return
        self._price_tick(source, symbol, tf, candle)

    def auto_ideas_loop(self) -> None:
        """Auto ideas looks whether a run is due (auto_ideas.py). The run itself is on a thread of its own,
        its work in other processes, and nothing of it ever holds a lock while it waits."""
        self.auto_ideas.loop()

    def awake_loop(self) -> None:
        """Write every few seconds that the app is awake (late_signal.beat): after a long gap, a laptop
        asleep, a candle that closed in it counts as missed. Never stops anything."""
        while True:
            try:
                late_signal.beat()
            except Exception:  # noqa: BLE001 - a missed beat only makes a signal look missed, never sent
                pass
            self._watch_position_check()
            time.sleep(late_signal.BEAT_SECONDS)

    def _watch_position_check(self) -> None:
        """From a loop that waits for no lock: when the position check is late, or on time again, say so."""
        try:
            c = busy.position_check(self.trader.checks(), self.trader.positions(), self._round_done)
            if c["late"] != self._late_told:
                self._late_told = c["late"]
                print(json.dumps({"position_check": c["says"] or "on time again"}), flush=True)
                self.push_state()
        except Exception:  # noqa: BLE001 - only a notice
            pass

    def start(self) -> None:
        try:   # the book check's budget room, set before the first candle close (book_check.py)
            book_check.load()
        except Exception:  # noqa: BLE001 - never stops the dashboard
            pass
        # Before any loop can hand a signal on: a candle that closed before now was missed while the app
        # was off (late_signal.py). Never in the way of the start: when it cannot be written (a full
        # disk) late signals are entered as usual, and every loop below, exits included, still starts.
        try:
            late_signal.mark_run()
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"late_signal": f"the start of this run could not be written ({e}); late signals are "
                                             f"entered as usual"}), flush=True)
        self._pusher = busy.Pusher(lambda: self.publish("state", self.snapshot()))
        threading.Thread(target=self.awake_loop, daemon=True).start()
        threading.Thread(target=self.watch_active_file, daemon=True).start()
        threading.Thread(target=self.stream_loop, daemon=True).start()
        threading.Thread(target=self.poll_loop, daemon=True).start()
        threading.Thread(target=self.reconcile_loop, daemon=True).start()
        threading.Thread(target=self.accounts_loop, daemon=True).start()
        threading.Thread(target=self.entry_retry_loop, daemon=True).start()
        threading.Thread(target=self.floor_odds_loop, daemon=True).start()
        threading.Thread(target=self.review_loop, daemon=True).start()
        threading.Thread(target=self.auto_ideas_loop, daemon=True, name="auto-ideas-clock").start()
        alerts.start_if_needed()   # away alerts: no thread at all unless the user set one up
        market_alerts.start_if_needed()   # price watches: no thread unless at least one is armed
        threading.Thread(target=self.whatif_loop, daemon=True).start()
        # paper accounts under a rule set: played again as their bars close, never on a page request
        threading.Thread(target=paper_account.Refresher().loop, daemon=True, name="paper-accounts").start()
        threading.Thread(target=self.after_entry_loop, daemon=True, name="after-entry").start()
        threading.Thread(target=self.book_record_loop, daemon=True, name="book-record").start()

    def _book_markets(self) -> List[Tuple[str, str]]:
        """The (source, market) books the user's strategies run on: the markets this loop watches
        on a source with a book, and each live deployment's market on a connection that fills on
        one (from its adapter class: no keys, no network)."""
        out = set()
        for key in list(self.candles):
            src, sym = key[0], key[1]
            if orderbook.has_book(src):
                out.add((src, orderbook.market_of(src, sym)))
        conns = state.read_json(trader.CONNECTIONS, {}) or {}
        for d in deployments.load():
            c = conns.get(d.get("venue")) if d.get("mode") == "live" else None
            if not c or c.get("kind") == "local":
                continue
            try:
                m = orderbook.for_adapter_class(adapters.adapter_class(c), d.get("symbol") or "")
            except Exception:  # noqa: BLE001
                m = None
            if m:
                out.add(m)
        return sorted(out)

    def book_record_loop(self) -> None:
        """The book recorder (book_record.py). Off by default: then it only reads its small setting
        file once a minute and makes no request. A failure here never touches trading."""
        rec = book_record.Recorder()
        time.sleep(20)
        while True:
            try:
                nap = rec.tick(self._book_markets)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                nap = 60.0
            time.sleep(nap)


# ----------------------------------------------------------------- HTTP

def _book_refusals(limit: int = 20) -> List[Dict]:
    """The latest entries the order book check refused, from the trade journal (local file only)."""
    rows, _ = trader._journal_rows()
    out = [{k: r.get(k) for k in ("at", "strategy", "symbol", "connection", "signal", "reasons", "book_check")}
           for r in rows if r.get("event") == "rejected" and r.get("book_check")]
    return out[-limit:]


def _usual_order() -> Optional[float]:
    """The user's usual order in dollars: the middle one of their last 20 real entries, for the plain
    example on the page. From the trade journal alone; None before the first entry."""
    rows, _ = trader._journal_rows()
    sizes = [r["qty"] * r["entry"] for r in rows if r.get("event") == "opened"
             and isinstance(r.get("qty"), (int, float)) and isinstance(r.get("entry"), (int, float))][-20:]
    return round(statistics.median(sizes), 2) if sizes else None


def _book_checks(limit: int = 20) -> List[Dict]:
    """The latest entries the order book check looked at and let through (opened rows that carry a
    book_check: a pass, or a watch note that would have refused). These hold both the expected cost
    and the real fill cost, so the check can be read as right or wrong. Local journal only."""
    rows, _ = trader._journal_rows()
    out = [{"at": r.get("at"), "strategy": r.get("strategy"), "symbol": r.get("symbol"),
            "connection": r.get("connection"), "book_check": r.get("book_check")}
           for r in rows if r.get("event") == "opened" and r.get("book_check")]
    return out[-limit:]


#: seconds an action on the page waits for its new state to be sent before it is answered anyway
PUSH_WAIT = 1.5
#: The answer when a second build is asked for without saying that the person said yes.
SECOND_BUILD_UNCONFIRMED = "Ask the user first: a second build uses their own AI plan. After their yes, send yes: true."


class _Handler(BaseHTTPRequestHandler):
    live: Live
    token: str = ""
    port: int = 0
    protocol_version = "HTTP/1.1"
    remote = False
    #: who acts, for both journals: "dashboard" here, "remote" on the remote listener (remote.py)
    source = "dashboard"

    def _tags(self) -> Dict[str, str]:
        return {"source": self.source}

    def _link_full(self) -> bool:
        """Whether this request is from a remote browser with full control unlocked. Never here: this
        is this computer's own page. The remote listener answers for its own sessions (remote.py)."""
        return False

    def _remote_route(self, fn, body: Dict, browser: bool = False):
        """The remote link's own settings. On this computer's page and over the link alike: the
        page token and host checks already passed. Errors are fixed sentences, never an input.
        With ``--host 0.0.0.0`` this page answers other computers too: those are not "here"."""
        from . import remote
        if browser and not self._from_page():
            return self._json(403, {"error": remote.BROWSER_ONLY})
        here = not self.remote and ipaddress.ip_address(self.client_address[0]).is_loopback
        try:
            return self._json(200, fn(body if isinstance(body, dict) else {}, nonce=getattr(self, "_nonce", None),
                                      source=self.source, local=here))
        except remote.RemoteError as e:
            return self._json(e.status, {"error": str(e), **e.extra})

    def _host_ok(self) -> bool:
        """Only answer requests addressed to this machine (blocks DNS-rebinding attacks).

        Bound to loopback (the default), that means exactly 127.0.0.1 or localhost. Bound
        wider on purpose (``--host 0.0.0.0``), any IP ADDRESS is accepted but no hostname
        is: a rebinding attack needs a name it controls, and a bare IP cannot be rebound.
        """
        host = (self.headers.get("Host") or "").lower()
        name, _, port = host.rpartition(":")
        name = name.strip("[]")
        if port != str(self.port):
            return False
        if name in ("127.0.0.1", "localhost", "::1"):
            return True
        if self.bind_host in ("127.0.0.1", "localhost", "::1"):
            return False
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return False

    def _token_ok(self) -> bool:
        """POSTs must carry the per-run token embedded in the page. Other websites cannot read it,
        and the custom header cannot be sent cross-site without a CORS preflight we never answer."""
        return pysecrets.compare_digest(self.headers.get("X-Opentradingagents-Token") or "", self.token)

    def _from_page(self) -> bool:
        """A browser always sends one of these headers with a POST, a script does not. It stops an
        agent doing it by habit; a program that forges a browser is beyond any local check."""
        return bool(self.headers.get("Origin") or self._fetch_site())

    def _fetch_site(self) -> Optional[str]:
        """Where the browser says a request comes from. No web page can set this header itself."""
        return self.headers.get("Sec-Fetch-Site")

    def _not_the_page(self, why: Optional[str]) -> bool:
        """The one check for what only the user may do. ``why`` says what is refused and where the
        user does it; None means this call loosens nothing, so anyone with the token may make it.
        Answers 403 and returns True when the call must stop here."""
        if why is None or self._from_page():
            return False
        self._json(403, {"error": why})
        return True

    def _page_origin_ok(self) -> bool:
        """A real same-origin browser request. Not presence alone: a Sec-Fetch-Site, if sent, must
        say same-origin or none, and an Origin, if sent, must name this very page's host. One of the
        two must be present (a browser always sends one; a plain script does not)."""
        site = self._fetch_site()
        if site is not None and site not in ("same-origin", "none"):
            return False
        origin = self.headers.get("Origin")
        if origin:
            try:
                netloc = urllib.parse.urlparse(origin).netloc.lower()
            except ValueError:
                return False
            if netloc != (self.headers.get("Host") or "").lower():
                return False
        return bool(origin or site)

    def _peer_loopback(self) -> bool:
        """True only when the TCP peer is this same computer. With --host 0.0.0.0 anyone on the
        network can load the page and read its token, so this, not the token, gates the chat.
        Forwarded headers are ignored on purpose. A proxy or tunnel that runs on this computer
        looks like this computer: do not put one in front of the dashboard. The remote link's own
        listener (remote.py) is always another computer: its tunnel ends here, its visitor does not."""
        if self.remote:
            return False
        ip = self.client_address[0] if self.client_address else ""
        return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    #: the chat is private to the computer running the dashboard
    _REMOTE_CHAT = {"error": "Chat works only on the computer that runs the dashboard.", "remote": True}

    def _chat_world(self):
        """The dashboard's own view of what a chat action would act on, read fresh from disk:
        the connections, the running strategies and the limits. Any part that cannot be read is
        None, which makes the box refuse to run (fail closed), never guess."""
        try:
            conns = self.live.trader.connections()
            conns = conns if isinstance(conns, dict) else None
        except Exception:  # noqa: BLE001
            conns = None
        try:
            deps = deployments.load()
            deps = deps if isinstance(deps, list) else None
        except Exception:  # noqa: BLE001
            deps = None
        try:
            limits = dict(state.load_config().get("limits") or {})
        except Exception:  # noqa: BLE001
            limits = None
        return conns, deps, limits

    def _chat_accounts(self, conns=None) -> List[Dict[str, Any]]:
        """The connected accounts with their ids and real-money flags (a missing practice flag
        counts as real money). This is the source of truth for permissions, never the agent's text."""
        if conns is None:
            conns = self._chat_world()[0]
        return chat_actions.accounts(conns) if isinstance(conns, dict) else []

    def _chat_ready(self, p) -> Optional[Dict[str, Any]]:
        """For taking a strategy live: the practice run's readiness, checked once per box (it reads
        prices) and kept for that box only. A check that fails says why and counts as not ready."""
        if p.get("kind") != "take_live":
            return None
        cache = getattr(self.live, "_chat_ready_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self.live._chat_ready_cache = cache
        if p["id"] not in cache:
            f = p.get("fields") or {}
            try:
                cfg = state.load_config()
                r = paper.readiness(paper.track(f.get("strategy"), f.get("symbol"), cfg), cfg)
                cache.clear()
                cache[p["id"]] = {"ready": bool(r.get("ready")), "says": r.get("says")}
            except Exception as e:  # noqa: BLE001 - shown in the box, and it counts as not ready
                cache.clear()
                cache[p["id"]] = {"ready": False, "error": str(e)[:200]}
        return cache[p["id"]]

    def _chat_box(self, world=None):
        """The open permission box, built from the dashboard's own data: the account, practice or
        real money, the venue, the market, what is on now, the risk per trade, the limits that apply
        and, for taking live, the practice run's readiness."""
        p = chat.current_proposal()
        if not p:
            return None
        conns, deps, limits = world or self._chat_world()
        return chat_actions.box_view(p, conns, deps, limits, self._chat_rules(p, deps), self._chat_ready(p),
                                     cfg=self._chat_cfg(limits))

    @staticmethod
    def _chat_cfg(limits) -> Dict[str, Any]:
        try:
            return state.load_config()
        except Exception:  # noqa: BLE001 - unreadable limits match nothing that was shown
            return {"limits": limits}

    def _chat_rules(self, p, deps) -> Optional[Dict[str, Any]]:
        """The version that would run now. One that cannot be read is no version, which never matches
        what the box showed, so the box blocks."""
        try:
            return chat_actions.rules(p["kind"], p.get("fields") or {}, p.get("target") or {}, deps, state.load_config())
        except Exception:  # noqa: BLE001 - fail closed
            return {"id": "unreadable"}

    def _chat_decide(self, body) -> Dict[str, Any]:
        """The user's answer to the box they saw, by its id. The target is resolved again from the
        dashboard's own data and compared with what the box showed, under the chat lock; then
        exactly the stored proposal returned by chat.decide is run here, with the engine's own
        checks. Real money needs its one extra confirmation, a raise its loosening confirmation,
        and going past a not-ready practice run the user's own tick."""
        pid = str(body.get("id") or "")
        choice = body.get("choice")
        if choice not in ("allow_once", "always", "deny"):
            return {"outcome": "error", "error": "bad choice"}
        p = chat.current_proposal()
        if not p:
            return {"outcome": "none"}       # no box is open: nothing to answer
        if p.get("id") != pid:
            return {"outcome": "stale"}      # the click was on a box that is no longer the open one
        kind = p["kind"]
        world = self._chat_world()
        conns, deps, limits = world
        try:
            f = p.get("fields") or {}
            cur = chat_actions.bound_to(kind, f, chat_actions.resolve_target(kind, f, conns, deps), deps,
                                        self._chat_cfg(limits))
        except Exception:  # noqa: BLE001 - what cannot be read matches nothing that was shown
            cur = None
        anyway = False
        if choice != "deny":
            t = p.get("target") or {}
            if chat_actions.needs_real_confirm(kind, choice, t.get("real")) and not body.get("confirm_real"):
                return {"outcome": "confirm_real", "id": pid}
            if kind == "raise_limit" and not body.get("confirm_loosen"):
                return {"outcome": "confirm_loosen", "id": pid}
            if kind == "take_live":
                ready = self._chat_ready(p) or {}
                if not ready.get("ready"):
                    if not body.get("anyway"):
                        return {"outcome": "needs_tick", "id": pid}
                    anyway = True
        dec = chat.decide(pid, choice, cur)
        if dec.get("outcome") != "run":
            return dec
        run = dec["proposal"]
        try:
            res = chat_actions.execute(run["kind"], run.get("fields") or {}, run.get("target") or {},
                                       {"source": "dashboard"}, approved=run.get("snapshot"),
                                       allow_loosen=(run["kind"] == "raise_limit"),
                                       anyway=anyway)
        except Exception as e:  # noqa: BLE001 - the engine's own check refused or failed
            text = chat.scrub_secrets(str(e))
            try:
                chat.record_outcome(run["id"], False, error=text)
            except OSError:
                pass   # it stays "running" and is reported as unclear, never run again
            return {"outcome": "error", "error": text}
        out = {"outcome": "ran", "id": run["id"]}
        try:   # it ran: a failure from here on is about the record, and must never read as "it did not run"
            chat.record_outcome(run["id"], True, result=res.get("result"))
        except Exception as e:  # noqa: BLE001
            out["warning"] = (f"It was done, but that could not be written in the chat ({e}). "
                              "Check the page before you ask again.")
        try:
            self.live.publish("state", self.live.snapshot())
        except Exception:  # noqa: BLE001 - the page asks for the state again by itself
            traceback.print_exc()
        return out

    def _chat_perm(self, body) -> Dict[str, Any]:
        """A change to the permissions, from the settings view. Returns the settings view, or an
        ``outcome`` asking for the one extra real-money confirmation."""
        accts = self._chat_accounts()
        out = {"outcome": "ok"}
        if body.get("group"):
            out = chat.set_group(body["group"], accts, body.get("accounts") or [], bool(body.get("confirm_real")))
        elif body.get("add_grant"):
            g = body["add_grant"]
            out = chat.add_grant(g["kind"], g["id"], accts, bool(body.get("confirm_real")))
        elif body.get("remove_grant"):
            g = body["remove_grant"]
            out = chat.remove_grant(g["kind"], g["id"])
        else:
            chat.set_permission(body["kind"], body["mode"])
        if out.get("outcome") != "ok":
            return out
        return {"outcome": "ok", **chat.settings_view(accts)}

    def _chat_write_ok(self) -> bool:
        """A chat message, clearing, a permission change or a box click: only from a peer on this
        computer (the token is readable by anyone the page is served to), with a real same-origin
        browser POST. On refusal it writes the 403 and returns False."""
        if not self._peer_loopback():
            self._json(403, self._REMOTE_CHAT)
            return False
        if not self._page_origin_ok():
            self._json(403, {"error": "this is the user's own step: do it on the dashboard page"})
            return False
        return True

    def log_message(self, *args):
        pass

    def _page_html(self) -> bytes:
        """The dashboard page, with this listener's action token in it."""
        page = HTML.read_text().replace(
            "</head>", f'<meta name="opentradingagents-token" content="{self.token}">\n</head>', 1)
        page = page.replace('src="/static/app.js"', f'src="/static/app.js?v={_static_stamp()}"')
        return page.encode()

    def _body_bytes(self) -> bytes:
        """A POST's body. The remote listener reads and checks it first, then hands it here."""
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _bytes(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _bytes_cached(self, code: int, body: bytes, ctype: str, cache: str) -> None:
        # Like _bytes but with a real Cache-Control, for immutable assets (ticker brand marks).
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._text(code, json.dumps(plain_words.payload(obj), default=str).encode())

    _in_gate = False                 # while this request holds a place among those that work at once (busy.py)
    _kept: Optional[List] = None     # set while an answer is worked out for all who wait for it (busy.py)

    def _text(self, code: int, body: bytes) -> None:
        if self._kept is not None:
            self._kept.append((code, body))
        else:
            self._bytes(code, body, "application/json")

    def _state_text(self) -> str:
        """The state as text. An old one says so: ``behind_s``."""
        snap, old = self.live.state_for_page()
        return json.dumps(plain_words.payload({**snap, "behind_s": old}), default=str) if old else snap.text()

    @busy.reads
    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden"})
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path in ("/", "/index.html"):
            self._bytes(200, self._page_html(), "text/html; charset=utf-8")
        elif u.path == "/manifest.webmanifest":
            # lets a browser install this as a desktop app: its own window, its own icon in
            # the Dock, and the desktop alerts it already sends stop depending on a tab
            self._bytes(200, json.dumps({
                "name": "Open Trading Agents", "short_name": "Open Trading Agents",
                "start_url": "/", "scope": "/", "display": "standalone",
                "background_color": "#0b0b0c", "theme_color": "#0b0b0c",
                "description": "Live trading signals from strategies watched on your own machine.",
                "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml",
                           "purpose": "any maskable"}],
            }).encode(), "application/manifest+json")
        elif u.path.startswith("/static/"):
            # The page is ES modules now, served from dashboard/static. No build step: the
            # browser does the importing, so a missing symbol is a named error in the
            # console instead of a dead frame.
            name = u.path[len("/static/"):]
            f = STATIC / name
            # top-level files, the venues/ logo subfolder (venue brand marks), and the assets/
            # tree: its manifest at assets/manifest.js, and a per-class folder of ticker marks
            # (assets/<class>/<file>). Only these shapes, and no "..", so nothing else is reached.
            ok_name = bool(re.fullmatch(r"[\w.-]+", name) or re.fullmatch(r"venues/[\w.-]+", name)
                           or re.fullmatch(r"assets/[\w.-]+", name)
                           or re.fullmatch(r"assets/[\w.-]+/[\w.-]+", name))
            if not name or ".." in name or not ok_name or not f.is_file():
                return self._json(404, {"error": "not found"})
            types = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                     ".svg": "image/svg+xml", ".png": "image/png"}
            body = f.read_bytes()
            if f.suffix == ".js":
                # Every relative import carries the newest file's stamp, so one edited module
                # changes the URL of every module that reaches it. no-store should be enough
                # on its own; this makes "did it reload?" a question nobody has to ask.
                body = _stamp_imports(body.decode())
            if name.startswith("assets/") and f.suffix in (".svg", ".png"):
                # A ticker's brand mark is immutable: its name does not change, and a replacement
                # gets a new name. So it may be cached, unlike the page's code (no-store, above).
                return self._bytes_cached(200, body, types[f.suffix], "public, max-age=86400")
            self._bytes(200, body, types.get(f.suffix, "application/octet-stream"))
        elif u.path == "/icon.svg":
            self._bytes(200, ICON.encode(), "image/svg+xml")
        elif u.path == "/api/state":
            self._text(200, self._state_text().encode())
        elif u.path == "/api/deployments":
            self._json(200, {"deployments": versions.annotate(switchoff.annotate(deployments.summary()), self.live.cfg)})
        elif u.path == "/api/version":
            # One running row's version against its files now, with the difference line by line.
            # Local files only. Names and code come from files: the page escapes all of it.
            try:
                self._json(200, versions.diff(q.get("strategy", ""), q.get("symbol", ""),
                                              q.get("mode") or "paper", q.get("venue") or None, self.live.cfg))
            except Exception as e:  # noqa: BLE001
                self._json(404, {"error": str(e)})
        elif u.path == "/api/library":
            self._json(200, library.search(
                kind=q.get("kind", "indicators"), q=q.get("q", ""), family=q.get("family") or None,
                sort=q.get("sort", "popular"), limit=min(int(q.get("limit", 50)), 200),
                offset=int(q.get("offset", 0)),
                min_implementations=int(q.get("min_implementations", 0)),
                source=q.get("source") or None))
        elif u.path == "/api/library/item":
            # an unknown slug (or kind) is a 404 the page can word as "not found", kept apart
            # from a real server fault so the page never blames the server for a missing item
            try:
                self._json(200, library.get(q.get("kind", "indicators"), q["slug"]))
            except ValueError as e:
                self._json(404, {"error": str(e)})
        elif u.path == "/api/library/families":
            self._json(200, library.summary())
        elif u.path == "/api/library/image":
            # Fetched from luxalgo.com on first view and cached outside the repository, so
            # 50MB of screenshots are not in everyone's install.
            try:
                self._bytes(200, library.image_path(q.get("kind", "indicators"), q["slug"]).read_bytes(),
                            "image/png")
            except Exception as e:  # noqa: BLE001 - a missing picture must not break a page
                self._json(404, {"error": str(e)})
        elif u.path == "/api/profile":
            self._json(200, {**state.onboarding(), "goal_targets": auto_ideas.view().get("accounts") or []})
        elif u.path == "/api/desk/scorecards":
            # Read-only: per-strategy realised P&L / win% and the account equity series,
            # aggregated from the closed trades the journal already records. Nothing here
            # opens, closes or changes a trade.
            # ?account= scopes it: "current" (each connection's account now), a key, or all
            rows = trader.journal(1_000_000)
            if q.get("account") and q["account"] != "all":
                rows = accounts.scope(accounts.attribute(rows), q["account"])
            self._json(200, desk_stats.scorecards(rows))
        elif u.path == "/api/activity":
            # the whole activity record, for the pages of older events: the snapshot has the newest only
            self._json(200, activity_record())
        elif u.path == "/api/accounts":
            self._json(200, self.live.trader.accounts_view())
        elif u.path == "/api/paper":
            self._json(200, {"paper": paper.tracks(self.live.cfg)})
        elif u.path == "/api/paper/detail":
            self._json(200, paper.detail(q["strategy"], q["symbol"], self.live.cfg))
        elif u.path == "/api/paper-account":
            # Paper accounts, saved replays and (``?group=ID``) one paper group, from their saved files
            # only: no price is read, nothing is played and no order can come from here.
            if q.get("group"):
                self._json(200, paper_group.page(q))
            else:
                self._json(200, {**paper_account.view(), "groups": paper_group.summaries()})
        elif u.path == "/api/live-check":
            # Live vs backtest, computed ON DEMAND when the detail page opens, never on the
            # 2-second state poll. Cached by (last journal row, bar) so a page reopen is free
            # and a new trade or candle recomputes. It reads the journal file and the shared
            # candle cache; it never holds a trading lock or blocks the trading threads.
            try:
                self._json(200, _live_check_cached(self.live.cfg, q.get("strategy") or None,
                                                   q.get("symbol") or None, q.get("connection") or None))
            except Exception as e:  # noqa: BLE001 - a replay fault is the page's error state, not a 500 page
                self._json(400, {"error": str(e)})
        elif u.path == "/api/streak":
            # How long a losing streak is normal for one strategy, report-only. The live page
            # asks for this with no exchange call: journal and saved runs only (include_paper
            # off), and the Monte Carlo is cached by the trades it used.
            self._json(200, losing_streak.for_strategy(
                q["strategy"], q.get("symbol") or None, self.live.cfg, include_paper=False))
        elif u.path == "/api/review/latest":
            # The most recent stored journal review, or an empty marker. Read-only.
            self._json(200, review.latest() or {"review": None})
        elif u.path == "/api/whatif-size":
            # "A different trade size": the basis pool sizes and the loss-limit chance at two risk
            # sizes, taken straight from floor_odds (never a new formula). Computed on request, off
            # the trading loop, with a short cache; it makes no venue call in this path.
            try:
                from . import whatif_scenario
                risk = round(float(q.get("risk") or 0), 4)
                basis = q.get("basis") or None
                ready = self.live.whatif_pools()
                if ready is None:   # being worked out: the page asks again in a moment
                    return self._json(200, {"loading": True})
                pool = whatif_scenario.pools(self.live.cfg, self.live.trader, q.get("account") or "current", ready)
                # room to the loss limit of the account IN VIEW: the connection asked for, else the
                # connection of the current account; not the first one that happens to have a room.
                fo = (self.live._floor_odds or {}).get("connections") or {}
                conn = q.get("connection")
                if not conn:
                    try:
                        data = accounts.load(strict=False)
                        conns = (data.get("connections") or {})
                        conn = next((cn for cn, c in conns.items() if c.get("current")), None)
                    except Exception:  # noqa: BLE001
                        conn = None
                rep = fo.get(conn) if conn else None
                room = (rep or {}).get("room_left_usd")
                # When the live venue room is not on hand (offline, or before the first floor loop),
                # fall back to the local account record.
                if room is None:
                    room = whatif_scenario.account_room(self.live.cfg, "current")
                if (q.get("account") or "current") != "current":
                    room = None   # an ended account, or all of them: today's room says nothing about it
                # "now" risk is the risk the real trades carried; the cap is only a labelled fallback
                real_now = pool.get("now_risk_real")
                cap = (self.live.cfg.get("limits") or {}).get("max_risk_per_trade_usd")
                now_risk = real_now if real_now is not None else cap
                self._json(200, whatif_scenario.size_report(
                    risk_usd=risk, now_risk_usd=now_risk, now_risk_is_cap=(real_now is None),
                    room_left_usd=room, room_known=(room is not None),
                    pools_dated=pool, basis=basis))
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/whatif":
            # How the signals that were NOT traded would have ended. Read-only, from the
            # journal and the signal log plus the background price cache; it never calls a
            # venue in this path, so it cannot disturb trading.
            try:
                got = whatif.build(
                    strategy=q.get("strategy"), symbol=q.get("symbol"),
                    connection=q.get("connection"), since=q.get("since"), rule=q.get("rule"),
                    account=q.get("account"),
                    extra_slots=int(q.get("extra_slots") or 0), cfg=self.live.cfg)
                # beside it, how the parked ideas of Auto ideas would have done: from its stored view
                self._json(200, {**got, "parked_ideas": auto_ideas.learned().get("forward")})
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/after-entry":
            # Where the price went after each entry, live and paper apart. From the journal and what the slow thread kept
            # (after_entry.py), never a venue; something missing asks that thread for a round.
            try:
                kinds = (q["kind"],) if q.get("kind") in after_entry.KINDS else after_entry.KINDS
                got = after_entry.build(q.get("strategy"), q.get("symbol"), kinds, q.get("account") or "current")
                if got["catching_up"]:
                    after_entry.asked.set()
                self._json(200, got)
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/late-entry":
            # The last "If you enter late" of a strategy and market, and whether one is being worked out: files only.
            name, symbol = q.get("strategy", ""), q.get("symbol", "").upper()
            try:
                spec.get(name)          # a name that is no strategy never reaches the file
                self._json(200, {"strategy": name, "symbol": symbol, "result": late_entry.saved(name, symbol),
                                 "job": job_status(f"late-entry {name} {symbol}")})
            except spec.SpecError as e:
                self._json(404, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/strategy":
            # The strategy's own page: local files only, never a venue. An unknown name (or a
            # path-traversal attempt, which is never a discovered strategy) is a 404.
            try:
                self._json(200, strategy_page.info(q.get("name", "")))
            except spec.SpecError as e:
                self._json(404, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/alerts":
            self._json(200, alerts.status())
        elif u.path == "/api/market-alerts":
            # The "tell me when" price watches: names and state only, local file. No venue call.
            self._json(200, market_alerts.status())
        elif u.path == "/api/market-alerts/price":
            # One read of a market's latest price, for the add dialog to show while the user types.
            # This reaches a public source, so it carries the page token the way the POSTs do: a
            # GET has no such check by default here, and another website open in the user's browser
            # must not be able to drive price reads on this computer. The page already sends it.
            if not self._token_ok():
                return self._json(403, {"ok": False, "says": "forbidden"})
            # The source is checked the same way, so this cannot be used to read a local file.
            q = dict(urllib.parse.parse_qsl(u.query))
            try:
                self._json(200, market_alerts.price_now(q.get("market"), q.get("source")))
            except market_alerts.AlertError as e:
                self._json(400, {"ok": False, "says": str(e)})
        elif u.path == "/api/screen":
            # The last screen run on this computer, and whether one is running: never a request.
            from . import screen as screen_mod
            last, job = screen_mod.last(), job_status("screen")
            if q.get("plan"):
                # how long a run with these choices would take, from what is kept here: never a request
                try:
                    kw = screen_mod.check_page_input({
                        k: v for k, v in {"source": q.get("source"), "universe": q.get("universe"),
                                          "candles": q.get("candles"),
                                          "symbols": [x.strip() for x in q.get("symbols", "").split(",") if x.strip()],
                                          "classes": [x for x in q.get("classes", "").split(",") if x]}.items() if v})
                    return self._json(200, {"plan": {**screen_mod.plan(**kw),
                                                     "order_usd": screen_mod.order_size(state.load_config())[0]}})
                except Exception as e:  # noqa: BLE001 - a line of help, never an error on the page
                    return self._json(200, {"plan": {"known": False}, "says": str(e)[:200]})
            self._json(200, {"last": last, "job": job, "part": screen_mod.part(bool(job.get("running"))),
                             "presets": {k: v for k, v in screen_mod.PRESETS.items()},
                             "measures": screen_mod.MEASURES, "classes": list(screen_mod.CLASSES),
                             "warnings": screen_mod.WARNINGS,
                             "says": (last or {}).get("says") or "No screen has been run here yet."})
        elif u.path == "/api/log-check":
            # Is the activity log as it was written (logchain.py). Local files only.
            self._json(200, logchain.check())
        elif u.path == "/api/funds":
            # Big fund holdings for one stock, from what is built here: never a request.
            try:
                self._json(200, funds_view(str(q.get("symbol", ""))[:12]))
            except Exception as e:  # noqa: BLE001 - a data source can never break a page
                self._json(200, {"error": str(e)[:200], "says": "Could not read the 13F data built here."})
        elif u.path == "/api/mood":
            # News and crypto mood from what is stored here: never a request.
            try:
                from . import mood as mood_mod
                self._json(200, mood_mod.read(str(q.get("symbol", ""))[:24] or None,
                                              str(q.get("phrase", ""))[:120] or None, fetch=False))
            except ValueError as e:
                self._json(400, {"error": str(e)[:200]})
            except Exception as e:  # noqa: BLE001
                self._json(200, {"error": str(e)[:200], "says": "Could not read the stored mood."})
        elif u.path == "/api/news-checks":
            # what was held back, and what it would have done since. Reads prices, so on request only
            try:
                self._json(200, {"held_back": newsgate.held_back(self.live.cfg)})
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/stages":
            self._json(200, {"stages": deployments.stages(), "steps": list(deployments.STAGES)})
        elif u.path == "/api/runs":
            strat, want_n = q.get("strategy") or None, q.get("n")
            # The whole list (no strategy, no n) is polled on every Desk load, and the equity curve is
            # the bulk of it: on a long history it is megabytes a minute for a list that shows a few
            # numbers a row. It comes from the cached light copy (no trades, no curve) with a small
            # thinned curve put back on each row for the card's sparkline, so the card still draws from
            # the list with no extra request. A strategy or a single run is still read in full: the
            # strategy view draws the whole curve and one run shows its trades. The light rows and the
            # shared thinned curves are the cache's, so the variants and marks added below, and the
            # curve put back here, go only on the route's own top-level copies.
            whole = not strat and not want_n
            full = state.runs_light() if whole else state.read_runs(strat)
            # Variant counts ("best of N tried on this market") are read off the whole history
            # per strategy, before any filter below narrows what is returned.
            by_strat = {}
            for r in full:
                by_strat.setdefault(r.get("strategy"), []).append(r)
            # Every run asked for by number keeps its trades; the strategy list keeps everything
            # but the trades (the full curve stays). The whole list is already light.
            if want_n:
                runs = [r for r in full if str(r.get("n")) == want_n]
            elif strat:
                runs = [{k: v for k, v in r.items() if k != "trades"} for r in full]
            else:
                runs = full
                curves = state.runs_light_curves()
                for r in runs:
                    c = curves.get((r.get("strategy"), r.get("n")))
                    if c is not None:
                        r["equity_curve"] = c   # the thinned curve, shared and read-only
            for r in runs:
                r["variants"] = variants.for_run(by_strat.get(r.get("strategy")) or [r], r)
            sessions.mark_older_runs(runs)
            self._json(200, {"runs": runs, "rules": state.load_config()["rules"],
                             "rules_chosen_by_you": not state.rules_are_default()})
        elif u.path == "/api/late-signal":
            self._json(200, late_signal.status())
        elif u.path == "/api/news-sources":
            self._json(200, news_sources.status())
        elif u.path == "/api/test-plan":
            self._json(200, testplan.setting())
        elif u.path == "/api/agent-models":
            # The preferred model per kind of work, the model each kind last used (from the journal),
            # and the plain truth about who runs a model. Local files only, read-only.
            self._json(200, {"agent_models": agent_models.status()})
        elif u.path == "/api/model-list":
            # The list the picker offers, from a public source and cached on disk (model_list.py).
            # ``refresh`` renews the saved copy. The outbound read happens on this computer only; no
            # part of the person is sent, and a failed read keeps the saved copy (see model_list.py).
            from . import model_list
            # ``program`` limits it to the models that program can run.
            here = self.source != "remote"   # over the link only the saved copy is read, also when asked to renew
            self._json(200, {"model_list": model_list.catalog(force=here and bool(q.get("refresh")), allow_fetch=here,
                                                              program_filter=str(q.get("program") or "") or None)})
        elif u.path == "/api/book-check":
            # The order book check: the setting with the reasons for its defaults, its changes, the
            # entries it refused and the ones it looked at (the trade journal), and which connected
            # venues have an order book. No venue or network call: the book flag is read from the
            # adapter class alone, and each venue is named by the user's own connection name.
            venues = []
            for name, conn in (self.live.trader.connections() or {}).items():
                src = None
                try:
                    cls = adapters.adapter_class(conn)
                    bs = getattr(cls, "BOOK_SOURCE", None)
                    if bs and orderbook.has_book(bs):
                        src = str(bs)
                except Exception:  # noqa: BLE001 - an unknown adapter simply has no book here
                    src = None
                venues.append({"name": name, "has_book": src is not None, "source": src})
            self._json(200, {"book_check": book_check.status(), "history": book_check.history(),
                             "refused_recently": _book_refusals(), "checked_recently": _book_checks(),
                             "venues": venues, "usual_order_usd": _usual_order()})
        elif u.path == "/api/book-record":
            # The book recorder: on or off, its markets, requests a day, size on disk. No network call.
            self._json(200, {"book_record": book_record.status()})
        elif u.path == "/api/event-calendar":
            # The event calendar: local files only (the shipped dates and any refreshed copy).
            try:
                n_next = max(0, min(int(q.get("next") or 10), 200))
                n_past = max(0, min(int(q.get("past") or 0), 500))
            except ValueError:
                return self._json(400, {"error": "next and past must be whole numbers"})
            try:
                out = events.listing(kinds=[k for k in (q.get("kind") or "").split(",") if k] or None,
                                     upcoming=n_next, past=n_past)
            except (KeyError, ValueError, OSError) as e:
                return self._json(500, {"error": f"the event calendar could not be read ({str(e)[:120]})"})
            out["sources"] = [sources.status(sid) for sid in ("us-events-fed", "us-events-bls")]
            self._json(200, out)
        elif u.path == "/api/event-pause":
            # The event pause: the setting, whether it holds entries now, the next window, and the
            # latest entries it held (the trade journal), with no venue or network call.
            self._json(200, {"event_pause": events.status(), "now": events.now_status(),
                             "held_recently": events.held_recently()})
        elif u.path == "/api/sceptic":
            self._json(200, {"setting": sceptic.setting_status()})
        elif u.path == "/api/sceptic/detail":
            # One strategy and market: its facts from the record (never a rerun here) and its reviews.
            try:
                s, symbol = spec.get(q.get("strategy", "")), (q.get("symbol") or "").upper()
                if symbol not in sceptic.markets_of(s):   # the page builds text to copy from it
                    raise ValueError(f"{s.name} has no such market")
                fp = sceptic.files_fingerprint(s)
                self._json(200, {"status": {st: sceptic.status(s.name, symbol, fp, st) for st in sceptic.STEPS},
                                 "history": sceptic.read(s.name, symbol)[-20:],
                                 "facts": sceptic.facts_for_page(s, symbol), "setting": sceptic.setting_status()})
            except spec.SpecError as e:
                self._json(404, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                self._json(400, {"error": str(e)})
        elif u.path == "/api/size-rule":
            # what happens to the size while losing, and where each account stands (from the slow
            # floor read, so a poll of this asks no venue)
            self._json(200, {"size_while_losing": size_rule.status(),
                             "now": size_rule.now_for(self.live._floors_read)})
        elif u.path in ("/api/ideas", "/api/ideas/next"):
            # Which kinds of ideas pass, from the runs, deployments, journal and lessons on file. Read
            # only; paper results are not read here (they need prices). next: a suggestion, seedable.
            rep = ideas.report(cfg=self.live.cfg)
            if u.path == "/api/ideas":
                self._json(200, rep)
            else:
                try:
                    seed = int(q["seed"]) if q.get("seed") else None
                    n = max(1, min(int(q.get("n") or 1), 5))
                except ValueError:
                    return self._json(400, {"error": "seed and n must be whole numbers"})
                self._json(200, ideas.suggest(rep, seed=seed, n=n,
                                              exclude=[x for x in (q.get("exclude") or "").split(",") if x]))
        elif u.path == "/api/lessons":
            # Cheap and read-only: no run log is touched on a poll. The page escapes everything,
            # and the notice travels with the list so a reader is reminded these are notes, not rules.
            self._json(200, lessons.load())
        elif u.path == "/api/auto-ideas":
            # Auto ideas: the settings, the run going on and the last ideas. Local files only.
            self._json(200, auto_ideas.status())
        elif u.path == "/api/auto-ideas/list":
            try:
                self._json(200, auto_ideas.listing(int(q["before"]) if q.get("before") else None, int(q.get("limit") or 50)))
            except ValueError:
                self._json(400, {"error": "before and limit must be whole numbers"})
        elif u.path == "/api/auto-ideas/code":
            # The exact text of one version in use, by the hash "auto_code" gave: what the person reads
            # before they say so. Only of a strategy Auto ideas wrote. Local files, nothing runs.
            try:
                self._json(200, locked_code.text_of(q.get("strategy", ""), q.get("code")))
            except locked_code.CodeChanged as e:
                self._json(409, {"error": str(e)})
            except ValueError as e:
                self._json(404, {"error": str(e)})
        elif u.path == "/api/auto-ideas/second-build":
            # Whether the code does what its words say (second_build.py): ?strategy= for all of one strategy, ?id= for one
            # with its code as text. Local files only, nothing runs.
            try:
                if q.get("id"):
                    self._json(200, second_build.one(q["id"]))
                else:
                    self._json(200, second_build.of(q.get("strategy", "")))
            except ValueError as e:
                self._json(404, {"error": str(e)})
        elif u.path == "/api/auto-ideas/how":
            self._json(200, auto_ideas.HOW)
        elif u.path == "/api/auto-ideas/learned":
            # The lessons, the parked ideas and whether it is getting better. Stored files only.
            self._json(200, auto_ideas.learned())
        elif u.path == "/api/auto-ideas/blocks":
            try:
                self._json(200, auto_ideas.find_blocks(q.get("q"), q.get("kind"), q.get("limit")))
            except ValueError as e:
                self._json(400, {"error": str(e)})
        elif u.path == "/api/goal":
            # How much to make and how much can still be lost, per account. The kind and words of the goal are in the profile.
            try:
                self._json(200, auto_ideas.goal_of(q.get("connection") or None))
            except ValueError as e:
                self._json(400, {"error": str(e)})
        elif u.path == "/api/weights":
            # the setting and each live row's weight, from local files only
            self._json(200, weights.view(self.live.trader.positions().values()))
        elif u.path == "/api/exchanges":
            self._json(200, self.live.exchanges())
        elif u.path == "/api/connections/setup":
            try:
                self._json(200, finish_setup(self.live.trader, q["name"], self.live.cfg))
            except Exception as e:  # noqa: BLE001
                self._json(400, certs.fields(e, _stored_values(q.get("name", "")), key=True))
        elif u.path == "/api/chat":
            # The conversation is private to this computer, so a peer on the network may not read it,
            # and only the page (its token) may.
            if not self._token_ok():
                return self._json(403, {"error": "this page is out of date. Reload the dashboard page and try again"})
            if not self._peer_loopback():
                return self._json(403, self._REMOTE_CHAT)
            # The chat panel polls this only while it is open. Read-only: the recent messages, the
            # derived state, the permission settings, and the open permission box (built here from
            # the dashboard's OWN account and limit data, never from the agent's text).
            chat.sweep()   # an action left "running" by a stopped process is reported as unclear
            world = self._chat_world()
            self._json(200, {**chat.history(last=min(int(q.get("last", 100)), 500)),
                             "summary": chat.summary(), "given": chat.given(),
                             "perms": chat.settings_view(self._chat_accounts(world[0])),
                             "proposal": self._chat_box(world)})
        elif u.path == "/api/events":
            self._events()
        else:
            self._json(404, {"error": "not found"})

    @busy.changes
    def do_POST(self):
        if not (self._host_ok() and self._token_ok()):
            return self._json(403, {"error": "this page is out of date. Reload the dashboard page and try again"})
        u = urllib.parse.urlparse(self.path)
        T = self.live.trader
        # Who is acting. A script never acts with the user's rights, also when what it asks only
        # tightens: the engine then treats it as it treats the CLI (a losing streak stays counted, a
        # reached floor stays reached, a row its rule covers is not dropped).
        # Over the remote link everything carries "remote" (remote.py).
        who = self._tags() if self.remote or self._from_page() else {"source": "script"}
        # the user: on this computer's page, or in a browser unlocked over the link
        user = self._from_page() and (not self.remote or self._link_full())
        hide: List[str] = []
        try:
            body = json.loads(self._body_bytes() or b"{}")
            if u.path == "/api/activate":
                deployments.send_to_paper(body["strategy"], body["symbol"], tags=who)
            elif u.path == "/api/deactivate":
                deployments.discard(body["strategy"], body["symbol"], tags=who)
            elif u.path == "/api/connections/add":
                if self._not_the_page("connecting is the user's own step: do it on the dashboard page (Connections)"):
                    return
                secret = {k: body[k] for k in ("api_key", "secret", "password", "wallet_address", "private_key")
                          if body.get(k)}
                hide = list(secret.values())   # a venue's error text must never show them back
                res = T.add_connection(body.get("name", ""), body, secret, source=self.source)
                auto_ideas.ask_view()       # the goal said before there was an account goes to the first one
                floor = body.get("max_total_loss_usd")
                if floor is not None:   # chosen while connecting: the only moment the size is known
                    state.set_limit("max_total_loss_usd", float(floor))
                    res["max_total_loss_usd"] = float(floor)
                return self._json(200, res)
            elif u.path == "/api/connections/test":
                try:
                    return self._json(200, T.test_connection(body["name"]))
                except Exception:
                    try:
                        hide = list((secrets.load(body["name"]) or {}).values())
                    except Exception:  # noqa: BLE001 - the original error is the one to show
                        pass
                    raise
            elif u.path == "/api/connections/rebaseline":
                # Re-measure the loss floor's baseline from the account's equity now (after a
                # deposit or withdrawal, or to trade again after the floor was reached). The
                # user's own action, in the dashboard: it is how a reached floor is cleared.
                if self._not_the_page("measuring the loss floor again is the user's own step: press Re-measure "
                                      "on the dashboard page (Connections)"):
                    return
                return self._json(200, T.rebaseline(body["name"], source=self.source))
            elif u.path == "/api/connections/remove":
                # It also forgets a reached floor and today's loss. Stopping there is Off or the kill switch.
                if self._not_the_page("removing a connection is the user's own step: do it on the dashboard page "
                                      "(Connections)"):
                    return
                T.remove_connection(body["name"], source=self.source)
                return self._json(200, {"ok": True})
            elif u.path == "/api/connections/limits":
                # The limits the user kept in "Finish setup", written the same way the CLI
                # writes them so the floor rules and chosen_by_you stay correct.
                limits = body.get("limits") or {}
                if self._not_the_page(state.limits_loosening_reason(limits, state.load_config()["limits"])):
                    return
                return self._json(200, apply_limits(limits, self.live, source=who["source"], by_user=user,
                                                    tighten_only=not self._from_page()))
            elif u.path == "/api/sources":
                # The Data page's one door, token-checked like every other action: with no id it
                # returns the source list (which reveals settings, so it is not a plain GET); with
                # an id it switches a source on/off, sets a contact, or tests it. A key would be
                # entered only here and stored with dashboard.secrets; these sources need none.
                sid = body.get("id", "")
                if not sid:
                    return self._json(200, sources.list_sources())
                if body.get("test"):
                    return self._json(200, sources.test(sid))
                on = body.get("on")
                if on is not None and not isinstance(on, bool):
                    return self._json(400, {"error": "on must be true or false"})
                res = sources.change(sid, on=on, contact=body.get("contact"),
                                     says=body.get("says") or "dashboard", by="dashboard")
                return self._json(200, {"ok": True, "status": res})
            elif u.path == "/api/filings":
                # Recent SEC filings for one symbol. A POST, so the page's token is required: a
                # plain GET would let another web page trigger an outside request in the user's
                # name. Only on a user/agent action, never a poll; a failure is a plain error.
                try:
                    if not sources.is_on(sec_edgar.SOURCE):
                        return self._json(200, {"on": False, "says": "SEC EDGAR is off. Switch it on under Data."})
                    contact = sources.contact_of(sec_edgar.SOURCE)
                    if not contact:
                        return self._json(200, {"on": True, "ready": False,
                                                "says": "SEC EDGAR needs a contact under Data."})
                    days = max(1, min(int(body.get("days", 14)), 90))
                    return self._json(200, {"on": True, "ready": True,
                                            **sec_edgar.recent_filings(body.get("symbol", ""), contact, days)})
                except Exception as e:  # noqa: BLE001 - a data source can never break a page
                    return self._json(200, {"on": True, "ready": True, **certs.fields(e, limit=200),
                                            "says": "Could not reach SEC EDGAR this time."})
            elif u.path == "/api/screen":
                # Run a screen (POST, token-checked, never a poll), off the request thread.
                from . import screen as screen_mod
                if body.get("stop") is True:      # ends after the market being read, keeps what was found
                    return self._json(200, _stop_job("screen"))
                def _list(v):
                    return [x.strip() for x in v.split(",") if x.strip()] if isinstance(v, str) else v
                syms = _list(body.get("symbols"))
                kw = {"source": body.get("source") or None, "universe": body.get("universe") or None,
                      "symbols": syms or None, "candles": body.get("candles") or None,
                      "classes": _list(body.get("classes")) or None, "preset": body.get("preset") or None,
                      "rules": _list(body.get("rules")) or None, "drop": _list(body.get("drop")) or None,
                      "venue": body.get("venue") or None, "max_markets": body.get("max", screen_mod.DEFAULT_MAX),
                      "order_usd": body.get("order_usd")}
                try:
                    # names and symbols only: never "-", "csv:<path>" or a path (those are CLI only),
                    # so a request can never make the dashboard read a local file. No list is saved
                    # from here; saving one is the CLI's --save-universe.
                    kw = screen_mod.check_page_input(kw)
                except screen_mod.ScreenError as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, _start_job("screen", lambda **steps: screen_mod.run(**kw, **steps), steps=True))
            elif u.path == "/api/insiders":
                # Open-market insider purchases for one symbol, POST and token-checked like filings:
                # only on a user/agent action, never a poll; a failure is a plain error, never fatal.
                try:
                    if not sources.is_on(sec_form4.SOURCE):
                        return self._json(200, {"on": False, "says": "Insider buying is off. Switch it on under Data."})
                    contact = sources.contact_of(sec_form4.SOURCE)
                    if not contact:
                        return self._json(200, {"on": True, "ready": False,
                                                "says": "Insider buying needs the SEC contact under Data."})
                    days = max(1, min(int(body.get("days", 90)), 365))
                    return self._json(200, {"on": True, "ready": True,
                                            **sec_form4.insider_summary(body.get("symbol", ""), contact, days)})
                except Exception as e:  # noqa: BLE001 - a data source can never break a page
                    return self._json(200, {"on": True, "ready": True, "error": str(e)[:200],
                                            "says": "Could not reach SEC EDGAR this time."})
            elif u.path == "/api/positioning":
                # CFTC large-speculator positioning for one commodity, POST and token-checked like
                # filings: only on a user/agent action, never a poll; a failure is a plain error.
                try:
                    if not sources.is_on(cftc.SOURCE):
                        return self._json(200, {"on": False, "says": "Big traders' positions is off. Switch it on under Data."})
                    return self._json(200, {"on": True, "ready": True,
                                            **cftc.positioning_summary(body.get("symbol", ""))})
                except Exception as e:  # noqa: BLE001 - a data source can never break a page
                    return self._json(200, {"on": True, "ready": True, "error": str(e)[:200],
                                            "says": "Could not reach the CFTC this time."})
            elif u.path == "/api/funds":
                # Build 13F data for one stock: a deliberate action (POST, token-checked), never a
                # poll. Without confirm it only answers the download plan and its size.
                sym = sec_edgar.normalize_symbol(str(body.get("symbol", ""))[:12])
                if sym and not sec_13f._TICKER_RE.match(sym):
                    return self._json(400, {"error": "give a stock ticker such as AAPL"})
                if not sources.is_on(sec_13f.SOURCE):
                    return self._json(200, {"on": False, "says": "Big fund holdings is off. Switch it on under Data."})
                contact = sources.contact_of(sec_13f.SOURCE)
                if not contact:
                    return self._json(200, {"on": True, "ready": False,
                                            "says": "Big fund holdings needs the SEC contact under Data."})
                if not sym:
                    return self._json(400, {"error": "give a stock ticker"})
                try:
                    quarters = max(1, min(int(body.get("quarters", sec_13f.DEFAULT_QUARTERS)), sec_13f.MAX_QUARTERS))
                except (TypeError, ValueError):
                    return self._json(400, {"error": "quarters must be a whole number"})
                if body.get("confirm") is not True:
                    try:
                        return self._json(200, {"on": True, "ready": True, "needs_confirm": True,
                                                "plan": sec_13f.plan_for(sym, quarters, sec_13f.list_windows(contact))})
                    except Exception as e:  # noqa: BLE001
                        return self._json(200, {"on": True, "error": str(e)[:200],
                                                "says": "Could not read the SEC's 13F page this time."})

                def build_job():
                    m = sec_13f.load_map()
                    if not m.get("built_at") or time.time() - m["built_at"] > 14 * 86400:
                        sec_13f.build_map(contact)
                    cs = sec_13f.cusips_for(sym)["cusips"]
                    res = sec_13f.build(contact, quarters, focus={sym: set(cs)} if cs else {},
                                        rebuild_focus=bool(cs))
                    if res["failed"]:      # said on the page as the job's error, never as "not built yet"
                        raise RuntimeError(sec_13f.failed_says(res))
                    return res
                return self._json(200, {"on": True, "ready": True, **_start_job("funds", build_job)})
            elif u.path == "/api/mood":
                # Read news mood and crypto mood once now (POST, token-checked, never a poll).
                try:
                    from . import mood as mood_mod
                    return self._json(200, mood_mod.read(str(body.get("symbol", ""))[:24] or None,
                                                         str(body.get("phrase", ""))[:120] or None, fetch=True))
                except ValueError as e:
                    return self._json(400, {"error": str(e)[:200]})
                except Exception as e:  # noqa: BLE001
                    return self._json(200, {"error": str(e)[:200], "says": "Could not read the mood sources this time."})
            elif u.path == "/api/rates":
                # Latest known US Treasury rates, token-checked for the same reason as filings.
                # The timing rule still holds: a day's rate is used only from the day after it was set.
                try:
                    if not sources.is_on(treasury.SOURCE):
                        return self._json(200, {"on": False, "says": "US Treasury rates are off. Switch them on under Data."})
                    days = max(1, min(int(body.get("days", 5)), 60))
                    treasury.fetch_year(treasury._current_year())
                    import time as _t
                    now = _t.time()
                    rows = []
                    for t in sorted({now - i * 86400 for i in range(days)}):
                        one = treasury.series_for([t], "10y")[0]
                        if one:
                            rows.append({"as_of": int(t), **one})
                    return self._json(200, {"on": True, "days": days, "rates": rows,
                                            "note": "Rates for the past are used only from the day after they were set."})
                except Exception as e:  # noqa: BLE001
                    return self._json(200, {"on": True, **certs.fields(e, limit=200),
                                            "says": "Could not reach the US Treasury this time."})
            elif u.path == "/api/ccxt/install":
                threading.Thread(target=self.live.install_ccxt, daemon=True).start()
                return self._json(202, {"ok": True})
            elif u.path == "/api/promote":
                # Step 3's Go live and step 2's Try it on paper are the same door. Going
                # live adds a deployment; the paper one is left running underneath it.
                if body.get("to") == "live":
                    if self._not_the_page("going live is the user's own choice: make it on the dashboard page, or "
                                          "from the CLI after their yes (promote --to live, and --confirm-auto "
                                          "for auto)"):
                        return
                    try:
                        ready = paper.check_ready(body["strategy"], body["symbol"], self.live.cfg,
                                                  bool(body.get("anyway")), venue=body["venue"])
                    except paper.NotReady as e:
                        # Not a failure: the page asks the person, and posts again with
                        # anyway if they have read it. The CLI's --anyway is the same choice.
                        return self._json(409, {"error": f"{body['strategy']} on {str(body['symbol']).upper()} "
                                                         f"has not finished its practice run. {e.says}",
                                                "not_ready": True, "says": e.says, "missing": e.missing,
                                                "strategy": body["strategy"], "symbol": str(body["symbol"]).upper()})
                    res = deployments.go_live(body["strategy"], body["symbol"], body["venue"],
                                              body.get("account"), body.get("approval", "ask"),
                                              tags=self._tags(),
                                              checked=ready["track"].get("fingerprint"))
                else:
                    res = deployments.send_to_paper(body["strategy"], body["symbol"], tags=who)
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, {"promoted": res, "deployments": deployments.summary()})
            elif u.path == "/api/news-sources":
                # Stricter from anywhere (two sources, a site off the official list); back to one source, or a
                # new official site, is the user's own step.
                change = {k: body[k] for k in ("min_sources", "official") if k in body}
                if self._not_the_page(news_sources.needs_the_page(change)):
                    return
                return self._json(200, news_sources.set_rule(change, source=who["source"], page=self._from_page()))
            elif u.path == "/api/news-check/answer":
                # The user's own answer to a news check. The page is the only place to give it:
                # the CLI can record what an agent found, never answer for the user.
                if self._not_the_page("the news answer is the user's own: give it on the dashboard page"):
                    return
                s, symbol, step = spec.get(body["strategy"]), str(body["symbol"]).upper(), body.get("step")
                res = newsgate.answer(s.news_check, s.name, symbol, step, body.get("answer"),
                                      body.get("reason") or "", about=body["check"], source=self.source)
                started = None
                if body.get("answer") == "go" and step == "paper" and body.get("start"):
                    started = deployments.send_to_paper(s.name, symbol, tags=self._tags())
                    threading.Thread(target=self.live.sync_active, daemon=True).start()
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, {"answer": res, "started": started,
                                        "status": newsgate.status(s.news_check, s.name, symbol, step)})
            elif u.path.startswith("/api/alerts/"):
                # Away alerts are set up on the page only: an address or a bot token is a secret,
                # and a command-line argument would put it in front of an agent and in shell history.
                if self._not_the_page("away alerts are set up on the dashboard page only"):
                    return
                hide = [str(body.get(k)) for k in ("url", "token", "chat_id") if body.get(k)]
                act = u.path[len("/api/alerts/"):]
                if act == "add":
                    res = alerts.add_channel(body, tags=deployments.DASHBOARD)
                elif act == "remove":
                    res = alerts.remove_channel(str(body.get("name") or ""), tags=deployments.DASHBOARD)
                elif act == "set":
                    res = alerts.set_channel(str(body.get("name") or ""), on=body.get("on"),
                                             levels=body.get("levels"), amounts=body.get("amounts"),
                                             tags=deployments.DASHBOARD)
                elif act == "test":
                    res = {**alerts.send_test(str(body.get("name") or "") or None), **alerts.status()}
                elif act == "daily":
                    res = alerts.set_daily(str(body.get("at") or ""))
                elif act == "ping":
                    res = (alerts.remove_ping(deployments.DASHBOARD) if body.get("remove")
                           else alerts.set_ping(body, deployments.DASHBOARD))
                else:
                    return self._json(404, {"error": "not found"})
                return self._json(200, res)
            elif u.path.startswith("/api/market-alerts/"):
                # Tell me when: add, remove, check, clear a price watch, and turn the kind on or
                # off per away channel. No key, no address, no trading. A read-only remote visitor
                # cannot reach these (remote.POST_RIGHTS); the local page and the CLI can.
                act = u.path[len("/api/market-alerts/"):]
                try:
                    if act == "add":
                        res = market_alerts.add(body, confirm_true=body.get("confirm") is True,
                                                tags=deployments.DASHBOARD)
                        market_alerts.start_if_needed()   # begin watching at once from the dashboard
                    elif act == "remove":
                        res = market_alerts.remove(str(body.get("id") or ""), tags=deployments.DASHBOARD)
                    elif act == "check":
                        res = market_alerts.check_now(body)
                    elif act == "clear":
                        res = market_alerts.clear_done(tags=deployments.DASHBOARD)
                    elif act == "channel":
                        res = alerts.set_channel_market(str(body.get("name") or ""),
                                                        body.get("on") is True, tags=deployments.DASHBOARD)
                    else:
                        return self._json(404, {"error": "not found"})
                except (market_alerts.AlertError, alerts.AlertError, ValueError) as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, res)
            elif u.path == "/api/version/switch":
                # The user's own choice, on the page; an agent switches from the CLI, with --confirm-switch
                # after the user said yes. The live checks are the same either way (versions.switch).
                if self._not_the_page("switching is the user's own choice: make it on the dashboard "
                                      "page, or from the CLI with --confirm-switch after their yes"):
                    return
                try:
                    res = versions.switch(body["strategy"], body["symbol"], body.get("mode") or "paper",
                                          body.get("venue") or None, self.live.cfg, anyway=bool(body.get("anyway")),
                                          confirmed=True, tags=self._tags())
                except versions.SwitchRefused as e:
                    return self._json(409, {"error": str(e), "refused": True, "missing": e.missing,
                                            "can_anyway": all(m.get("escapable") for m in e.missing)})
                threading.Thread(target=self.live.sync_active, daemon=True).start()
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path in ("/api/chat/send", "/api/chat/clear", "/api/chat/perm", "/api/chat/decide"):
                # These steer an agent that runs commands, or answer it, so they are gated harder than
                # the other steps of the user (``_chat_write_ok``). No command does any of them.
                if self._not_the_page("this is the user's own step: do it on the dashboard page") \
                        or not self._chat_write_ok():
                    return
                if u.path == "/api/chat/send":
                    try:
                        return self._json(200, {"sent": chat.send_user(body.get("text", ""), page=body.get("page"))})
                    except chat.KeyRefused as e:   # nothing was stored, and the message is not in the answer
                        return self._json(422, {"error": str(e), "refused": "looks_like_key"})
                if u.path == "/api/chat/clear":
                    return self._json(200, chat.clear())
                if u.path == "/api/chat/perm":
                    return self._json(200, self._chat_perm(body))
                return self._json(200, self._chat_decide(body))
            elif u.path == "/api/stop":
                res = deployments.stop_live(body["strategy"], body["symbol"], body.get("venue"), tags=who)
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, {"stopped": res, "deployments": deployments.summary()})
            elif u.path == "/api/discard":
                res = deployments.discard(body["strategy"], body.get("symbol"), tags=who)
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, {"discarded": res, "deployments": deployments.summary()})
            elif u.path == "/api/profile":
                # The same six questions the chat asks. One definition, two places to
                # answer it, so neither can tell the user something the other contradicts.
                answers = body.get("answers") or {}
                if self.remote and state.AMOUNT in answers:      # as /api/goal: this computer's own page and the CLI
                    return self._json(403, {"error": "how much to make is set on the computer that runs the dashboard"})
                if self._not_the_page(state.answers_loosening_reason(answers)):
                    return
                for k, v in answers.items():
                    if k == "notes":
                        state.set_profile(notes=v)
                    elif k == "onboarding_seen":
                        # the short flow was gone through or skipped; it never opens by itself again
                        state.set_profile(onboarding_seen=v)
                    else:
                        state.answer(k, v, from_dashboard=self._from_page(), tighten_only=not self._from_page())
                        if k == "max_total_loss_usd" and self._from_page():
                            release_raised_floor(state.load_config()["limits"].get(k), self.live)
                if {state.AMOUNT, "goal", "max_total_loss_usd"} & set(answers):
                    auto_ideas.ask_view()
                    self.live.push_state(wait=PUSH_WAIT)     # the goal line on every open page is made from it
                return self._json(200, {**state.onboarding(), "goal_targets": auto_ideas.view().get("accounts") or []})
            elif u.path == "/api/rules":
                # Editing a rule re-decides every strategy that has a run on record, which
                # is the whole point of showing them as settings rather than as a readout.
                if self._not_the_page(state.rules_loosening_reason(body.get("rules") or {},
                                                                   state.load_config()["rules"])):
                    return
                chosen = body.get("rules") or {}
                for k in chosen:
                    if k not in state.DEFAULT_CONFIG["rules"]:
                        raise ValueError(f"unknown rule {k!r}")
                rules = state.set_rules({k: float(v) for k, v in chosen.items()},
                                        tighten_only=not self._from_page())["rules"]
                return self._json(200, {"rules": rules, "chosen_by_you": not state.rules_are_default(),
                                        "strategies": reevaluate(rules)})
            elif u.path == "/api/trade-settings":
                if self._not_the_page("letting a strategy trade more is the user's own choice: make it on the "
                                      "dashboard page, or from the CLI after their yes (trade --mode ask, or "
                                      "--mode auto --confirm-auto)"
                                      if trades_more(body["strategy"], body["symbol"], body.get("connection"),
                                                     body.get("mode", "off")) else None):
                    return
                res = self.live.set_trade_settings(body["strategy"], body["symbol"], body.get("connection"),
                                                   body.get("mode", "off"), source=who["source"])
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path in ("/api/accounts/start", "/api/accounts/keep", "/api/accounts/reopen"):
                # Trading on a new account, taking back an end that was wrong, and how a balance
                # rise is counted, are the user's own choices: given on the page only, as for the news answer.
                if self._not_the_page("what trades on an account is your own choice: make it on the dashboard page"):
                    return
                # "account": the key of the account the page showed; missing or no longer the one
                # there, the choice was not made for it and is refused
                if u.path == "/api/accounts/keep":
                    res = T.keep_counting_account(body["connection"], body.get("account"), source=self.source)
                elif u.path == "/api/accounts/reopen":
                    res = T.reopen_account(body["connection"], body.get("account"), source=self.source)
                else:
                    res = T.start_account(body["connection"], body.get("floor_usd"), body.get("choices") or [],
                                          account=body.get("account"), positions=body.get("positions") or {},
                                          source=self.source)
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path == "/api/accounts/label":
                res = accounts.set_label(body["key"], body.get("label", ""))
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, {k: res.get(k) for k in ("key", "label")})
            elif u.path == "/api/approvals/decide":
                # Approving places the order, so it is the user's answer; skipping one places nothing.
                if self._not_the_page("approving an order is the user's own step: press Approve order on the "
                                      "dashboard page" if body.get("approve") else None):
                    return
                res = T.decide(body["id"], bool(body.get("approve")))
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path == "/api/kill":
                # Stopping needs no check; turning trading back on is the user's own step.
                if self._not_the_page(None if body.get("on") else
                                      "turning trading back on is the user's own step: press Resume trading "
                                      "on the dashboard page"):
                    return
                res = T.kill(bool(body.get("on")), source=who["source"], link_full=self._link_full())
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path == "/api/practice":
                # A practice run: the exact order the real account would place for this strategy's
                # next signal, and every check it goes through. It reads the account through the
                # adapter and NEVER sends anything -- no order, no state change. Behind the page
                # token like every other action, rate-limited and time-limited per pair.
                from . import practice
                try:
                    got = _run_practice(body["strategy"], str(body["symbol"]), body.get("connection"), self.live.cfg, T)
                    # the adapter was asked anyway: its smallest order is kept for what fits this account
                    least = (got.get("order") or {}).get("min_order_usd") if isinstance(got, dict) else None
                    if least:
                        auto_ideas.learn_market(got.get("connection"), body["symbol"], {"min_notional": least})
                    return self._json(200, got)
                except practice.PracticeUsage as e:
                    return self._json(400, {"error": str(e)})
                except TimeoutError as e:
                    return self._json(504, {"error": str(e)})
                except Exception as e:  # noqa: BLE001 - never echo raw venue text: it can carry a key
                    vals = practice._secret_values(T, body.get("connection"))
                    return self._json(400, {"error": practice.clean_error(e, vals) if vals
                                            else f"the practice run failed ({type(e).__name__})"})
            elif u.path == "/api/late-signal":
                # Stricter from any caller; looser only from the user's own page.
                choice = str(body.get("choice") or "")
                if self._not_the_page(late_signal.loosening_reason(choice)):
                    return
                return self._json(200, late_signal.set_choice(choice, source=who["source"], page=self._from_page()))
            elif u.path == "/api/weights":
                # Switching it on up to 100%, a lower number and a cap may be asked by anyone with the token;
                # anything that raises risk is the user's own step, and above 100% needs confirm_above on top.
                change = {k: body[k] for k in ("on", "floor_pct", "max_pct", "cap", "remove_cap") if k in body}
                if self._not_the_page(weights.needs_page(weights.merge(change))):
                    return
                weights.set_setting(change, source=who["source"], page=self._from_page(),
                                    confirm_above=body.get("confirm_above") is True, positions=T.positions().values())
                return self._json(200, {"ok": True, **weights.view(T.positions().values())})
            elif u.path in ("/api/test-plan/setting", "/api/test-plan/answer"):
                # Asking for less than before, and a yes to a test added after a result, are the user's own
                # steps. Same guard as the news answer: a browser sends one of these headers, a script does not.
                if self._not_the_page(f"the test plan: {testplan.PAGE_ONLY}"):
                    return
                if u.path.endswith("/setting"):
                    return self._json(200, testplan.set_mode(body.get("mode"), source=self.source, page=True))
                return self._json(200, {"answer": testplan.answer(str(body.get("plan") or ""), body.get("answer"),
                                                                  source=self.source)})
            elif u.path == "/api/agent-models":
                # The preferred model for one kind of work. It grants no right and changes no
                # permission, so setting it loosens nothing and needs no page check (like naming your
                # agent or adding a lesson); the shared token is still required. A bad kind or label is
                # a 400 with the plain sentence; a key-like label is refused before anything is written.
                try:
                    res = agent_models.set_kind(body.get("kind"), body.get("model"), source=who["source"])
                    return self._json(200, {"ok": True, "agent_models": res})
                except ValueError as e:
                    return self._json(400, {"error": str(e)[:300]})
            elif u.path == "/api/book-check":
                # The order book check. Stricter from anywhere; looser (block to watch or off, higher
                # limits, letting an unreadable book through) is the user's own step, on the page.
                change = {k: body[k] for k in book_check.DEFAULT if k in body}
                if self._not_the_page(book_check.page_only_reason(change)):
                    return
                return self._json(200, {"ok": True, "book_check": book_check.set_rule(
                    change, source=who["source"], page=self._from_page())})
            elif u.path == "/api/book-record":
                # The book recorder: on, off, markets (a list, or null for the strategies' markets), cap.
                change = {k: body[k] for k in book_record.DEFAULT if k in body}
                return self._json(200, {"ok": True, "book_record": book_record.set_rule(change, source=who["source"])})
            elif u.path == "/api/event-pause":
                # The event pause. Stricter from anywhere; looser (off, fewer kinds, shorter hours,
                # fewer markets) is the user's own step, on the page.
                change = {k: body[k] for k in events.DEFAULT if k in body}
                clear = body.get("clear") is True
                if self._not_the_page(events.page_only_reason(change, clear=clear)):
                    return
                st = (events.clear_rule(source=who["source"], page=self._from_page()) if clear
                      else events.set_rule(change, source=who["source"], page=self._from_page()))
                return self._json(200, {"ok": True, "event_pause": st, "now": events.now_status()})
            elif u.path == "/api/event-calendar/refresh":
                # Reads the official pages of the event sources the user switched on, and no other.
                return self._json(200, events.refresh(body.get("source")))
            elif u.path == "/api/late-entry":
                # Repeat a strategy's own test with the entry late (late_entry.py). It is no run and no try, and it changes
                # nothing; the GET of this route has the result.
                s, symbol = spec.get(str(body.get("strategy") or "")), str(body.get("symbol") or "").upper()
                if symbol not in sceptic.markets_of(s):
                    return self._json(400, {"error": f"{s.name} has no test on {symbol or 'that market'}"})
                return self._json(200, _start_job(f"late-entry {s.name} {symbol}", lambda: late_entry.in_child(s.name, symbol)))
            elif u.path == "/api/sceptic/setting":
                # Stricter from anywhere; looser (a lower mode, fewer steps held) is the user's own step.
                change = {k: body[k] for k in ("mode", "before") if k in body}
                if self._not_the_page(sceptic.needs_the_page(change)):
                    return
                return self._json(200, {"setting": sceptic.set_rule(change, source=who["source"],
                                                                    page=self._from_page())})
            elif u.path == "/api/sceptic/answer":
                # Accepting or overruling a verdict is the user's own act; an agent may not.
                if self._not_the_page("answering a sceptic verdict is the user's own choice: make it on the "
                                      "dashboard page"):
                    return
                s, symbol = spec.get(body["strategy"]), str(body["symbol"]).upper()
                res = sceptic.answer(s, symbol, body.get("answer"), body.get("reason") or "",
                                     about=body.get("about"))
                fp = sceptic.files_fingerprint(s)
                return self._json(200, {"answer": res, "status": {st: sceptic.status(s.name, symbol, fp, st)
                                                                  for st in sceptic.STEPS}})
            elif u.path == "/api/lessons":
                # The user is on the page: added_by is "you", and the journal records it as a
                # dashboard change. A refusal (limit, near-duplicate, secret, bad text) is a 400
                # with the plain sentence the page shows inline.
                act = body.get("action")
                me = {"source": "you"} if self.source == "dashboard" else self._tags()
                if act == "add":
                    return self._json(200, lessons.add(body.get("text"), about=body.get("about"),
                                                       strategy=body.get("strategy"), added_by=me))
                if act == "edit":
                    kw = {"added_by": me}
                    if "about" in body:
                        kw["about"] = body.get("about")
                    if "strategy" in body:
                        kw["strategy"] = body.get("strategy")
                    return self._json(200, lessons.edit(body.get("id"), body.get("text"), **kw))
                if act == "remove":
                    return self._json(200, lessons.remove(body.get("id"), added_by=me))
                raise ValueError("unknown lessons action")
            elif u.path == "/api/size-rule":
                # Risking less while losing may be asked by anyone with the token; anything that risks more
                # at any loss level is the user's own step, and bigger needs confirm_bigger on top.
                rule = size_rule.validate({"mode": body.get("mode"), "steps": body.get("steps")})
                if self._not_the_page(size_rule.needs_page(rule)):
                    return
                return self._json(200, {"ok": True, "size_while_losing": size_rule.set_rule(
                    rule, source=who["source"], page=self._from_page(),
                    confirm_bigger=body.get("confirm_bigger") is True)})
            # The remote link's ceiling and passphrase. Raising, unlocking and the passphrase need
            # a browser and the passphrase; lowering and ending sessions need neither. Clearing a
            # forgotten passphrase needs a browser on this computer, and lowers the link to read.
            elif u.path == "/api/remote/lower":
                from . import remote
                return self._remote_route(remote.api_lower, body)
            elif u.path == "/api/remote/raise":
                from . import remote
                return self._remote_route(remote.api_raise, body, browser=True)
            elif u.path == "/api/remote/unlock":
                from . import remote
                return self._remote_route(remote.api_unlock, body, browser=True)
            elif u.path == "/api/remote/passphrase":
                from . import remote
                return self._remote_route(remote.api_set_passphrase, body, browser=True)
            elif u.path == "/api/remote/clear-passphrase":
                from . import remote
                return self._remote_route(remote.api_clear_passphrase, body, browser=True)
            elif u.path == "/api/remote/end-sessions":
                from . import remote
                return self._remote_route(remote.api_end_sessions, body)
            elif u.path == "/api/stop-entries":
                # Stop or allow NEW entries account-wide. Never closes a position: open trades keep
                # their stop, target and exits. "for" (seconds, optional) sets a self-resume time.
                # Bad input must never loosen it: "on" must be a real true/false and "for" a finite
                # number in range, else nothing changes.
                on = body.get("on")
                if not isinstance(on, bool):
                    return self._json(400, {"error": "say on: true or on: false"})
                # Allowing new trades is the user's own step, on the page. Stopping needs no such check.
                if self._not_the_page(None if on else "allowing new trades is the user's own step: press "
                                                      "Allow new trades on the dashboard page"):
                    return
                dur = body.get("for") if on else None
                if dur is not None and (isinstance(dur, bool) or not isinstance(dur, (int, float))):
                    return self._json(400, {"error": "for must be a number of seconds, or left out"})
                try:
                    res = T.set_stop_entries(on, dur, source=who["source"], link_full=self._link_full())
                except trader.TradeError as e:
                    return self._json(400, {"error": str(e)})
                self.live.push_state(wait=PUSH_WAIT)
                return self._json(200, res)
            elif u.path == "/api/auto-ideas/read":
                # The person has read the code of one auto idea (page only). It still runs locked. "code" is
                # the hash that came with what they saw: a yes to code that changed since is refused (409).
                if self._not_the_page("saying that you have read this code is your own: do it on the dashboard page"):
                    return
                try:
                    locked_code.confirm_read(str(body.get("strategy") or ""), "dashboard", body.get("code"))
                except locked_code.CodeChanged as e:
                    return self._json(409, {"error": str(e)})
                return self._json(200, {"ok": True})
            elif u.path == "/api/auto-ideas/settings":
                # Paper by itself switched on and a looser bar are the person's own (403 without the page).
                return self._auto_ideas(lambda: auto_ideas.set_settings(body, who["source"], page=self._from_page()))
            elif u.path == "/api/auto-ideas/on":
                return self._auto_ideas(lambda: auto_ideas.set_settings({"on": body.get("on")}, who["source"], page=self._from_page()))
            elif u.path == "/api/auto-ideas/pause":
                return self._auto_ideas(lambda: auto_ideas.set_settings({"paused": body.get("paused")}, who["source"], page=self._from_page()))
            elif u.path == "/api/auto-ideas/run":
                return self._auto_ideas(lambda: auto_ideas.ask_now(who["source"], seed=body.get("seed")))
            elif u.path == "/api/auto-ideas/first-run":
                # start, stop, more or not_now (first_run.py). It goes no further than paper, like all of Auto ideas.
                if body.get("action") == "start" and not self._from_page() and body.get("yes") is not True:
                    return self._json(409, {"error": "Ask the user first: it uses their own AI plan. After their yes in the chat, send yes: true."})
                return self._auto_ideas(lambda: first_run.act(body.get("action"), who["source"], body.get("over_limit_ok")))
            elif u.path == "/api/auto-ideas/second-build":
                # start (after a yes that saw what it uses of the AI plan) or stop. It only informs: no verdict, paper or trade.
                if body.get("action") == "start" and body.get("yes") is not True:
                    return self._json(409, {"error": SECOND_BUILD_UNCONFIRMED, "cost": second_build.COST})
                return self._auto_ideas(lambda: second_build.act(body.get("action"), body.get("strategy"), body.get("symbol"), who["source"]))
            elif u.path == "/api/auto-ideas/lesson":
                # done by a child, so no work of it is in this process and no lock is held while it waits
                return self._json(200, auto_ideas.in_child("lesson", {**{k: body.get(k) for k in ("id", "act", "text")}, "source": who["source"]}))
            elif u.path == "/api/goal":
                # How much to make on one account (null: just grow). What can be lost is that account's limit and is
                # never set here. The kind and words of the goal stay on /api/profile.
                return self._json(200, auto_ideas.in_child("goal", {**{k: body.get(k) for k in ("connection", "make_usd")}, "source": who["source"]}))
            else:
                return self._json(404, {"error": "not found"})
            threading.Thread(target=self.live.sync_active, daemon=True).start()
            self._json(200, {"ok": True, "watching": deployments.listed(watched())})
        except newsgate.Hold as e:
            # Not a failure either: the page shows what was found and asks the person.
            self._json(409, {"error": str(e), "news_hold": True, "status": e.status})
        except sceptic.Hold as e:
            # Not a failure: the message says what holds this step and what to do about it.
            self._json(409, {"error": str(e), "sceptic_hold": True, "status": e.status})
        except Exception as e:  # noqa: BLE001
            # Whatever the route and whatever it names, a venue's words never show a stored key.
            hide = hide + [v for n in T.connections() for v in _stored_values(n)]
            # A certificate this computer cannot verify is told in plain words (certs.py).
            self._json(400, certs.fields(e, hide, key=u.path in (
                "/api/connections/add", "/api/connections/test", "/api/connections/rebaseline")))

    def _auto_ideas(self, change: Callable[[], None]) -> None:
        """Make one change to Auto ideas, let the engine look at it at once, and answer with the whole body."""
        try:
            change()
        except auto_ideas.PageOnly as e:
            return self._json(403, {"error": str(e)})
        except auto_ideas.Busy as e:
            return self._json(409, {"error": str(e)})
        self.live.auto_ideas.tick()
        return self._json(200, auto_ideas.status())

    def _events(self):
        if self._in_gate:     # it never ends, so it would keep its place for good
            return self._json(503, busy.told())
        q: queue.Queue = queue.Queue(maxsize=500)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        with self.live.lock:
            self.live.subscribers.append(q)
        try:
            try:    # the same words, with the same keys hidden, as /api/state: this first copy is what the page shows
                first = f"event: state\ndata: {self._state_text()}\n\n"
            except busy.Busy:       # the next state is on its way to every page
                first = ": busy\n\n"
            self.wfile.write(first.encode())
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                except queue.Empty:
                    msg = ": keep-alive\n\n"
                self.wfile.write(msg.encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with self.live.lock:
                if q in self.live.subscribers:
                    self.live.subscribers.remove(q)


def _own_addresses() -> List[str]:
    """This machine's own usable IPs, so the warning can say where the dashboard is
    reachable. Loopback and link-local are left out: they are not how another device
    reaches this one. IPv6 is bracketed so the result is a URL you can paste."""
    out = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            try:
                ip = ipaddress.ip_address(info[4][0])
            except ValueError:
                continue
            if ip.is_loopback or ip.is_link_local:
                continue
            addr = f"[{ip}]" if ip.version == 6 else str(ip)
            if addr not in out:
                out.append(addr)
    except OSError:
        pass
    return out


def _page_token() -> str:
    """Token the dashboard page must send with every action. Kept across restarts (owner-only
    file) so an open tab keeps working after the dashboard is restarted."""
    import os
    path = state.home() / "page-token"
    if path.exists() and len(path.read_text().strip()) >= 32:
        return path.read_text().strip()
    token = pysecrets.token_urlsafe(32)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token)
    return token


def serve(cfg: Dict, host: str, port: int, open_browser: bool, remote_opts: Optional[Dict] = None) -> None:
    """Run the dashboard. ``remote_opts`` (from ``dashboard --remote``) adds the remote listener
    on its own loopback port, behind the access code; see dashboard/remote.py. Without it,
    nothing here differs from a plain local run."""
    # the output may be a file on a disk that is full: a loop must not end over its own report
    sys.stdout, sys.stderr = kept.Guarded(sys.stdout), kept.Guarded(sys.stderr)
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown}:{port}"
    live = Live(cfg)
    handler = type("Handler", (_Handler,), {"live": live, "token": _page_token(), "port": port,
                                            "bind_host": host})
    try:
        server = ThreadingHTTPServer((host, port), handler)
    except OSError:  # already running: just show it
        msg = {"dashboard": url, "already_running": True}
        if remote_opts is not None:
            msg["remote"] = {"started": False,
                             "note": "a dashboard already runs here, so remote access was not added to it. "
                                     "Stop that one, then start again with --remote."}
        print(json.dumps(msg), flush=True)
        if open_browser:
            webbrowser.open(url)
        return
    runner = None
    if remote_opts is not None:
        from . import remote
        try:
            runner = remote.Runner(live, _Handler, remote_opts["port"], remote_opts.get("public_host"),
                                   tunnel=remote_opts.get("tunnel", True),
                                   cloudflared=remote_opts.get("cloudflared"))
        except OSError:
            server.server_close()
            raise OSError(f"port {remote_opts['port']} is in use, so remote access cannot start. Stop "
                          f"what uses it, or pick another with --remote-port") from None
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(json.dumps({"warning": "this dashboard is reachable from your network, not just "
                                     "this computer. Anyone who can open the page can stop "
                                     "trading, change settings and place orders. Use "
                                     "--host 127.0.0.1 unless you need it.",
                          "bound_to": f"{host}:{port}",
                          "from_another_device": [f"http://{a}:{port}" for a in _own_addresses()]}),
              flush=True)

    def quiet_errors(request, client_address):  # a browser tab closing mid-request is normal
        if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError)):
            ThreadingHTTPServer.handle_error(server, request, client_address)

    server.handle_error = quiet_errors
    live.start()
    out = {"dashboard": url, "watching": deployments.listed(watched())}
    if runner is not None:
        import signal
        if threading.current_thread() is threading.main_thread():
            # a plain `kill` must still stop the tunnel this process started
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        # The tunnel can take up to a minute to connect (two tries): the local page answers
        # all that time, and the start line is printed once the link is known.
        local = threading.Thread(target=server.serve_forever, daemon=True)
        local.start()
        try:
            out["remote"] = runner.start()
            print(json.dumps(out), flush=True)
            if open_browser:
                webbrowser.open(url)
            while local.is_alive():
                local.join(1)
        finally:
            runner.stop()
            server.shutdown()
        return
    print(json.dumps(out), flush=True)
    if open_browser:
        webbrowser.open(url)
    server.serve_forever()
