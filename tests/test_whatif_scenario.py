"""The What if page scenarios (dashboard/whatif_scenario.py) and what the page relies on from
dashboard/whatif.py (real_trips, the account-in-view scoping, the replayed pools).

Report-only. Nothing here sends an order or changes a setting. Invented sample data only
(sample-trend, box-fade, ZEPH, GLID, demo-exchange, "Account 2").
"""
import json
import threading
import time

from dashboard import state, whatif, whatif_scenario as ws

CONN = "demo-exchange"


# ------------------------------------------------------------------ helpers

def _trips(rs, strategy="sample-trend"):
    """Trip list {r, at, strategy}, one closed trade each, like a basis pool."""
    return [{"r": float(r), "at": 1000 + i, "strategy": strategy} for i, r in enumerate(rs)]


def _pool(live=(), paper=(), backtest=(), default=None, now_risk_real=None,
          lstrat="sample-trend", pstrat="sample-trend", bstrat="sample-trend"):
    return {"live": _trips(live, lstrat), "paper": _trips(paper, pstrat),
            "backtest": _trips(backtest, bstrat), "default": default, "now_risk_real": now_risk_real}


def _kw(**over):
    base = dict(risk_usd=0.35, now_risk_usd=0.70, now_risk_is_cap=False,
                room_left_usd=5.6, room_known=True, pools_dated=_pool(), basis=None)
    base.update(over)
    return base


def write_home(now, strategies, *, ended_rows=(), equity=1234.56, baseline=1250.0, gap=3600):
    """A home with "Account 2" current on demo-exchange ("Account 1" ended). ``strategies``:
    dicts with name, symbol, live (R results oldest first), ref (backtest R), approval, account.
    Local files only; nothing here reaches a venue. Self-contained (no other test module)."""
    rows, deps, runs = [], [], []
    for s in strategies:
        live = s.get("live") or []
        t0 = now - gap * (len(live) + 1)
        for i, r in enumerate(live):
            at = int(t0 + gap * i)
            base = {"strategy": s["name"], "symbol": s["symbol"], "connection": CONN,
                    "account": s.get("account", "a2")}
            rows.append({**base, "at": at, "event": "opened", "side": "long", "entry": 100.0, "stop": 99.0,
                         "initial_stop": 99.0, "qty": 1.0,
                         "signal": f"{s['name']}:{s['symbol']}:{at * 1000}:enter_long"})
            rows.append({**base, "at": at + gap // 2, "event": "closed", "pnl": float(r), "qty": 1.0,
                         "side": "long", "entry": 100.0, "exit": 100.0 + r,
                         "close_reason": "stop_loss" if r < 0 else "take_profit"})
        deps.append({"strategy": s["name"], "symbol": s["symbol"], "mode": "live", "venue": CONN,
                     "approval": s.get("approval", "auto"), "since": int(t0 - 60),
                     "account": s.get("account", "a2")})
        if s.get("ref"):
            runs.append({"strategy": s["name"], "symbols": [s["symbol"]], "n": 1, "verdict": "pass",
                         "costs": {"fee_bps": 5, "slippage_bps": 2},
                         "trades": [{"r": r, "exit_ts": i, "exit_reason": "stop"} for i, r in enumerate(s["ref"])]})
    rows += list(ended_rows)
    rows.sort(key=lambda r: r["at"])
    home = state.home()
    (home / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (home / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs))
    state.write_json("deployments.json", deps)
    state.write_json("positions.json", {})
    state.write_json("connections.json", {CONN: {"baseline_equity": baseline}})
    (home / "accounts.json").write_text(json.dumps({
        "version": 1, "salt": "x", "next": 3, "changes": [],
        "accounts": {"a1": {"key": "a1", "connection": CONN, "label": "Account 1", "state": "ended"},
                     "a2": {"key": "a2", "connection": CONN, "label": "Account 2", "state": "active",
                            "last_equity": equity, "last_equity_at": int(now - 120), "floor_usd": 50.0}},
        "connections": {CONN: {"current": "a2"}}}))


# ------------------------------------------------------------- a different trade size (size_report)

def test_size_report_everything_comes_from_the_chosen_basis():
    # 30 paper trades (enough), 8 live (too few): default is paper; the chosen pool's trips travel
    # in the result so the page builds the result, drop, curve and per-strategy from them.
    mixed = [1.0 if i % 2 else -1.0 for i in range(30)]
    pools = _pool(live=[2.0] * 8, paper=mixed, backtest=[0.5] * 120, default="paper")
    r = ws.size_report(**_kw(pools_dated=pools))
    assert r["bases"] == {"live": 8, "paper": 30, "backtest": 120}
    assert r["default"] == "paper" and r["basis"] == "paper" and r["enough"] is True
    assert [t["r"] for t in r["trips"]] == mixed and r["used"] == 30 == len(r["trips"])
    assert r["per_strategy"] is True
    assert 0.0 <= r["chance_whatif"] <= 1.0 and 0.0 <= r["chance_now"] <= 1.0


def test_size_report_switching_basis_switches_the_trips_and_count():
    pools = _pool(live=[1.0, -1.0] * 15, paper=[2.0] * 40, default="live")
    live = ws.size_report(**_kw(pools_dated=pools, basis="live"))
    paper = ws.size_report(**_kw(pools_dated=pools, basis="paper"))
    assert live["used"] == 30 and paper["used"] == 40
    assert [t["r"] for t in paper["trips"]] == [2.0] * 40


def test_size_report_below_twenty_shows_count_but_no_chance():
    pools = _pool(live=[2.0] * 8, default="live")
    r = ws.size_report(**_kw(pools_dated=pools, basis="live"))
    assert r["used"] == 8 and r["enough"] is False
    assert r["chance_now"] is None and r["chance_whatif"] is None
    assert "not enough trades" in r["note"] and "8" in r["note"]


def test_size_report_all_one_way_gives_no_chance():
    wins = ws.size_report(**_kw(pools_dated=_pool(live=[1.0] * 25, default="live"), basis="live"))
    losses = ws.size_report(**_kw(pools_dated=_pool(live=[-1.0] * 25, default="live"), basis="live"))
    assert wins["chance_now"] is None and wins["chance_whatif"] is None
    assert losses["chance_now"] is None and losses["chance_whatif"] is None
    assert "same way" in wins["note"]


def test_size_report_smaller_size_never_has_a_higher_chance():
    mixed = [1.0, -1.0, 2.0, -1.0, -1.0, 1.0] * 6   # 36 trades, both ways
    pools = _pool(live=mixed, default="live")
    small = ws.size_report(**_kw(risk_usd=0.35, now_risk_usd=0.70, pools_dated=pools, basis="live"))
    big = ws.size_report(**_kw(risk_usd=1.40, now_risk_usd=0.70, pools_dated=pools, basis="live"))
    assert small["chance_whatif"] <= big["chance_whatif"]
    assert small["chance_whatif"] <= small["chance_now"]


def test_size_report_is_pure_same_input_same_output():
    kw = _kw(pools_dated=_pool(live=[1.0, -1.0] * 15, default="live"), basis="live")
    assert ws.size_report(**kw) == ws.size_report(**kw)


# ------------------------------------------------------------- the live pool and real_trips

def test_pools_live_count_equals_the_account_real_trips():
    # the live pool is scoped to the account in view, so its count equals the trades behind the
    # What if figures (whatif.build real_trips), never the whole journal including ended accounts.
    now = int(time.time())
    state.write_json("config.json", {"limits": {"max_risk_per_trade_usd": 0.70,
                     "max_total_loss_usd": 6.0, "max_open_positions": 6}})
    write_home(now, [{"name": "sample-trend", "symbol": "ZEPH", "live": [1.0, -1.0, 2.0], "ref": None}])
    rep = whatif.build(cfg=state.load_config(), now=now)
    pools = ws.pools(state.load_config(), None, account="current")
    assert len(pools["live"]) == len(rep["real_trips"])


def test_whatif_build_exposes_real_trips_in_r():
    now = int(time.time())
    state.write_json("config.json", {"limits": {"max_risk_per_trade_usd": 0.70,
                     "max_total_loss_usd": 6.0, "max_open_positions": 6}})
    write_home(now, [{"name": "sample-trend", "symbol": "ZEPH", "live": [2.0, -1.0, 2.0],
                      "ref": [2.0, -1.0] * 20, "approval": "auto"}])
    rep = whatif.build(cfg=state.load_config(), now=now)
    trips = rep.get("real_trips")
    assert isinstance(trips, list) and len(trips) == 3
    # entry risk was 1.0 (entry 100, stop 99, qty 1); pnl 2,-1,2 -> R 2,-1,2
    assert [t["r"] for t in trips] == [2.0, -1.0, 2.0]
    assert all(t["strategy"] == "sample-trend" for t in trips)


def test_a_refused_signal_with_no_connection_belongs_to_the_account_of_its_time():
    # an order that failed before its connection was written down: from before this account it is
    # not this account's what-if; from its time it is, and it counts against its floor.
    from dashboard import accounts
    now = int(time.time())
    write_home(now, [{"name": "sample-trend", "symbol": "ZEPH", "live": [1.0, -1.0], "ref": None}])
    began = now - 10 * 86400
    data = accounts.load(strict=False)
    data["accounts"]["a2"].update(started_at=began, first_seen=began)
    state.write_json("accounts.json", data)
    log = whatif._read_jsonl(state.home() / "trades.jsonl")

    def failed(at):
        return {"event": "failed", "signal": f"box-fade:GLID:{int(at) * 1000}:enter_long",
                "at": int(at), "error": "busy"}
    log = [failed(began - 5 * 86400), *log, failed(now - 60)]
    rows = whatif.not_traded(log, [])
    book = accounts.load(strict=False)
    named = whatif._name_the_account(rows, log, book)
    mine = accounts.scope(named, "current", book)
    assert [r["at"] for r in mine if r["strategy"] == "box-fade"] == [now - 60]
    assert all(r["connection"] == CONN and r["account"] == "a2"
               for r in mine if r["strategy"] == "box-fade")
    assert len(named) == len(rows)


def test_a_failed_try_that_opened_after_all_was_traded():
    from dashboard import accounts
    now = int(time.time())
    write_home(now, [{"name": "sample-trend", "symbol": "ZEPH", "live": [1.0], "ref": None}])
    sig = f"box-fade:GLID:{(now - 90) * 1000}:enter_long"
    log = [{"event": "failed", "signal": sig, "at": now - 80, "error": "busy"},
           {"event": "opened", "signal": sig, "at": now - 60, "connection": CONN, "symbol": "GLID"}]
    assert whatif._name_the_account(whatif.not_traded(log, []), log, accounts.load(strict=False)) == []


# ------------------------------------------------------------- the replayed pools never hold a request

def test_the_replayed_pools_never_hold_a_request(monkeypatch):
    from dashboard import dashboard
    gate, ran = threading.Event(), []

    def slow(cfg):
        ran.append(1)
        gate.wait(5)
        return {"paper": [], "backtest": []}
    monkeypatch.setattr(ws, "replayed", slow)
    live = dashboard.Live(state.load_config())
    t0 = time.time()
    assert live.whatif_pools() is None and live.whatif_pools() is None
    assert time.time() - t0 < 1 and len(ran) == 1   # at once, and one at a time
    gate.set()
    for _ in range(100):
        if live.whatif_pools() is not None:
            break
        time.sleep(0.02)
    assert live.whatif_pools() == {"paper": [], "backtest": []} and len(ran) == 1
