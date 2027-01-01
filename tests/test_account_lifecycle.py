"""The life of an account on a connection: it starts, ends, a new one follows, and history stays
right. Every test uses the fake exchange (``fake_accounts``): its account id, state and errors
are set in ``fake.BOOK["identity"]``. No venue is ever called."""
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from dashboard import accounts, deployments, desk_stats, review, risk, signals, state, trader, versions
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
VENUE_ID = "EV-SECRET-7Q"   # made up; must never show outside accounts.json's hash


def ident(vid=VENUE_ID, st="active", **kw):
    return {"id": vid, "state": st, "reason": kw.pop("reason", None), "result": kw.pop("result", None),
            "started_at": kw.pop("started_at", None), "ends_at": None, "size_usd": kw.pop("size_usd", 100.0),
            "currency": "USD", **kw}


def sig(action="long", stop=59_400.0, target=61_200.0, bar_ts=None, symbol="BTCUSDT", strategy="sample-trend"):
    bar_ts = bar_ts or (int(time.time()) - 30) * 1000
    return signals.make(strategy, "0.1.0", symbol, 60_000, "1m", bar_ts, action, 60_000.0, stop, target, "test")


def journal():
    return [json.loads(x) for x in (state.home() / "trades.jsonl").read_text().splitlines() if x.strip()]


def events(name):
    return [r for r in journal() if r["event"] == name]


def deploy(strategy="sample-trend", symbol="BTCUSDT", venue="demo", approval="auto"):
    items = state.read_json("deployments.json", [])
    items += [{"strategy": strategy, "symbol": symbol, "mode": "paper", "venue": None, "account": None, "since": 1},
              {"strategy": strategy, "symbol": symbol, "mode": "live", "venue": venue, "account": None,
               "approval": approval, "since": 1}]
    state.write_json("deployments.json", items)


def read(t, at, vid=VENUE_ID, equity=None, **kw):
    """One good read of the account at time ``at`` (the fake's id unless an Exception is set)."""
    kw.setdefault("as_of", at)
    fake.BOOK["identity"] = ident(vid, **kw)
    res = accounts.observe("demo", fake.BOOK["identity"], equity if equity is not None else fake.BOOK["balance"],
                           now=at, conn=t.connections()["demo"])
    t.apply_account_changes()
    return res


def start(t, floor, choices=None, **kw):
    """You press Start in a window that shows the account in force."""
    return t.start_account("demo", floor, choices, **{"account": accounts.current("demo"), **kw})


def reopen(t, **kw):
    """You press "It has not ended" in a window that shows the account in force."""
    return t.reopen_account("demo", **{"account": accounts.current("demo"), **kw})


@pytest.fixture
def t():
    fake.reset(balance=100.0, prices={"BTCUSDT": 60_000.0, "ETHUSDT": 60_000.0})
    fake.BOOK["identity"] = ident()
    fake.BOOK["min_qty"] = 0.00001
    tr = trader.Trader(state.load_config())
    tr.add_connection("demo", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k"})
    return tr


@pytest.fixture
def plain():
    fake.reset(balance=10_000, prices={"BTCUSDT": 60_000.0})
    tr = trader.Trader(state.load_config())
    tr.add_connection("test", {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    return tr


def change(t, at=1000.0, new="EV-NEXT-2B", equity=500.0):
    """Account 1 seen, then a new id on two good reads: a confirmed change."""
    read(t, at)
    fake.BOOK["balance"] = equity
    read(t, at + 60, new)
    read(t, at + 120, new)


# ---------------------------------------------------------------- no change, no new behaviour

def test_adapter_without_identity_keeps_one_lasting_account(plain):
    ev = plain.handle_signal(sig(), {"connection": "test", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["account"] == "a1"
    view = plain.accounts_view()
    assert [a["label"] for a in view["accounts"]] == ["Account 1"]
    assert view["connections"]["test"]["hold"] is None
    assert accounts.entry_block("test") is None


def test_old_rows_of_a_lasting_account_belong_to_it(plain):
    trader._journal("closed", connection="test", strategy="x", symbol="BTCUSDT", pnl=-1.0, account=None)
    (state.home() / accounts.FILE).unlink()   # as if the home came from main, before accounts
    rows = [r for r in journal() if r["event"] == "closed"]
    assert "account" not in rows[0]
    assert accounts.key_for("test") == "a1"
    assert accounts.attribute(rows)[0]["account"] == "a1"


def test_same_account_every_read_changes_nothing(t):
    for i in range(5):
        read(t, 1000 + 60 * i)
    view = t.accounts_view()
    assert len(view["accounts"]) == 1 and view["connections"]["demo"]["hold"] is None
    assert accounts.entry_block("demo") is None
    assert len(events("account_seen")) == 1 and not events("account_changed")


# ---------------------------------------------------------------- reading the account carefully

def test_an_account_not_read_yet_refuses_entries(t):
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("not been read yet" in r for r in ev["reasons"])
    assert fake.BOOK["orders"] == []


def test_a_read_error_is_never_a_new_account(t):
    read(t, 1000)
    fake.BOOK["identity"] = RuntimeError("venue down")
    for _ in range(3):
        t.observe_account("demo", t.adapter("demo"), 100.0)
    data = accounts.load()
    assert data["connections"]["demo"]["candidate"] is None and len(data["accounts"]) == 1


def test_no_id_for_a_while_is_not_a_new_account(t):
    read(t, 1000)
    for i in range(4):
        read(t, 1060 + 60 * i, vid=None)
    data = accounts.load()
    assert data["connections"]["demo"]["candidate"] is None and len(data["accounts"]) == 1


def test_one_read_of_another_id_holds_entries_and_a_flap_back_splits_nothing(t):
    read(t, 1000)
    read(t, 1060, "EV-OTHER")
    assert "read again" in accounts.entry_block("demo")
    read(t, 1120)          # the account on record again
    assert accounts.entry_block("demo") is None
    read(t, 1180, "EV-OTHER")
    read(t, 1240)
    assert len(accounts.load()["accounts"]) == 1 and not events("account_changed")


def test_two_reads_too_close_together_count_once(t):
    read(t, 1000)
    read(t, 1060, "EV-OTHER")
    read(t, 1061, "EV-OTHER")   # a second process, or a cached reply
    assert len(accounts.load()["accounts"]) == 1


# ---------------------------------------------------------------- scenario 1, 4, 5, 6: a change

def test_a_confirmed_change_holds_switches_off_and_settles_once(t):
    deploy()
    read(t, 1000)
    assert t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)["event"] == "opened"
    orders_before = list(fake.BOOK["orders"])
    a = t.handle_signal(sig(strategy="other", symbol="ETHUSDT"), {"connection": "demo", "mode": "ask"}, RISK)
    fake.BOOK["positions"].clear()          # the venue closed it with the old account
    fake.BOOK["balance"] = 500.0
    read(t, 1060, "EV-NEXT")
    read(t, 1120, "EV-NEXT")
    t.apply_account_changes()                # a second round must not do it again
    data = accounts.load()
    old, new = data["accounts"]["a1"], data["accounts"]["a2"]
    assert old["state"] == "ended" and new["label"] == "Account 2" and new["ref"] != old["ref"]
    hold = data["connections"]["demo"]["hold"]
    assert hold["kind"] == "changed" and hold["from"] == "a1" and hold["to"] == "a2"
    assert hold["offer"] == [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "auto"}]
    # strategies off, approval cancelled, position off the books with its result unknown
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"]
    assert state.read_json("approvals.json", {})[a["id"]]["status"] == "expired"
    assert t.positions() == {}
    settled = [r for r in events("closed") if r.get("account_ended")]
    assert len(settled) == 1 and settled[0]["pnl"] is None and settled[0]["account"] == "a1"
    assert fake.BOOK["orders"] == orders_before, "nothing was sent to the new account"
    msgs = events("account_changed")
    assert len(msgs) == 1 and "Nothing trades on Account 2" in msgs[0]["message"]
    # entries fail closed, with the same one reason
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("Account 2 started" in r for r in ev["reasons"])


def test_ended_by_the_venue_holds_with_one_message(t):
    deploy()
    read(t, 1000)
    read(t, 1060, st="ended", reason="its time ran out")
    assert accounts.load()["accounts"]["a1"]["state"] == "active"     # one read is not enough
    read(t, 1120, st="ended", reason="its time ran out", result="Passed")
    read(t, 1180, st="ended", reason="its time ran out")
    a1 = accounts.load()["accounts"]["a1"]
    assert a1["state"] == "ended" and a1["reason"] == "its time ran out" and a1["result"] == "Passed"
    assert len(events("account_ended")) == 1
    assert "1 strategy trading on it was switched off" in events("account_ended")[0]["message"]
    assert "ended" in accounts.entry_block("demo")
    # then the new account shows: one change, from the ended one
    read(t, 1240, "EV-NEXT")
    read(t, 1300, "EV-NEXT")
    hold = accounts.load()["connections"]["demo"]["hold"]
    assert hold["kind"] == "changed" and hold["from"] == "a1" and hold["to"] == "a2"
    assert hold["offer"], "the strategies switched off when it ended are still offered"


def test_exits_still_work_while_the_account_is_held(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    read(t, 1060, st="ended")
    read(t, 1120, st="ended")
    ev = t.handle_signal(sig("flat"), {"connection": "demo", "mode": "off"}, RISK)
    assert ev["event"] == "closed" and ev["account"] == "a1"


def test_an_old_accounts_position_is_never_closed_on_the_new_account(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    data_pos = dict(t.positions())
    fake.BOOK["identity"] = ident("EV-NEXT")
    # the change is confirmed but not acted on yet (a crash in between)
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1060, conn=t.connections()["demo"])
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1120, conn=t.connections()["demo"])
    fake.BOOK["positions"].clear()   # it went with the old account: the venue's fresh read does not show it
    sent = list(fake.BOOK["orders"])
    ev = t.handle_signal(sig("flat"), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "closed" and ev["pnl"] is None and ev["account"] == "a1"
    assert fake.BOOK["orders"] == sent and data_pos


def test_kill_switch_on_a_held_account_settles_without_sending(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1060, conn=t.connections()["demo"])
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1120, conn=t.connections()["demo"])
    fake.BOOK["positions"].clear()
    sent = list(fake.BOOK["orders"])
    res = t.kill(True)
    assert len(res["closed"]) == 1 and res["closed"][0]["pnl"] is None and fake.BOOK["orders"] == sent


# ---------------------------------------------------------------- scenario 7, 8: starting on the new account

def test_start_needs_a_floor_and_counts_from_the_new_balance(t):
    deploy()
    change(t, equity=500.0)
    with pytest.raises(ValueError):
        start(t, None, [])
    res = start(t, 40.0, [])
    assert res["started"] == [] and "No strategy trades on it yet" in res["says"]
    assert t.connections()["demo"]["baseline_equity"] == 500.0
    assert accounts.entry_block("demo") is None
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"], "nothing turned on by itself"
    assert accounts.floor_for("demo") == 40.0


def test_start_turns_on_only_what_was_chosen_in_the_mode_chosen(t, strategy_factory):
    strategy_factory("sample-trend")
    strategy_factory("second")
    deploy()
    deploy("second", "ETHUSDT", approval="ask")
    change(t)
    res = start(t, 40.0, [{"strategy": "second", "symbol": "ETHUSDT", "approval": "ask"},
                                         {"strategy": "not-offered", "symbol": "XRPUSDT", "approval": "auto"}])
    assert res["started"] == [{"strategy": "second", "symbol": "ETHUSDT", "approval": "ask"}]
    modes = {(d["strategy"]): d["approval"] for d in deployments.load() if d["mode"] == "live"}
    assert modes == {"sample-trend": "off", "second": "ask"}


def test_the_account_floor_only_tightens(t):
    change(t, equity=500.0)
    start(t, 40.0, [])
    lim = {"max_total_loss_usd": 1000.0}
    assert risk.with_account_floor(lim, 40.0)["max_total_loss_usd"] == 40.0
    assert risk.with_account_floor({"max_total_loss_usd": 6.0}, 40.0)["max_total_loss_usd"] == 6.0
    assert t.floors()["demo"]["max_total_loss_usd"] == 40.0


def test_new_account_floor_is_never_measured_from_the_old_balance(t):
    read(t, 1000)            # Account 1 started at 100 (the connect baseline)
    fake.BOOK["balance"] = 60.0
    read(t, 1060, "EV-NEXT", equity=60.0)
    read(t, 1120, "EV-NEXT", equity=60.0)
    start(t, 5.0, [])
    st = t.account_state("demo")
    assert st["baseline_equity"] == 60.0 and st["account_loss"] == 0.0


def test_kill_switch_stays_on_through_a_start(t):
    change(t)
    t.kill(True)
    res = start(t, 40.0, [])
    assert t.kill_on() and "kill switch is on" in res["says"]


def test_start_refuses_when_the_venue_shows_yet_another_account(t):
    change(t)
    fake.BOOK["identity"] = ident("EV-THIRD")
    with pytest.raises(trader.TradeError):
        start(t, 40.0, [])


# ---------------------------------------------------------------- scenario 12, 19: order safety

def test_an_order_prepared_for_the_old_account_is_refused_at_send(t):
    read(t, 1000)
    change(t, at=2000)
    start(t, 40.0, [])
    ev = t._place(sig(), {"connection": "demo", "mode": "auto"}, RISK, "auto", account="a1")
    assert ev["event"] == "rejected" and any("prepared for Account 1" in r for r in ev["reasons"])
    assert not any(o[0] == "open" for o in fake.BOOK["orders"])


def test_the_venue_showing_another_id_at_send_time_sends_nothing(t):
    read(t, 1000)
    fake.BOOK["identity"] = ident("EV-NEXT")   # the venue moved, our reads did not see it yet
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("another account" in r for r in ev["reasons"])
    assert not any(o[0] == "open" for o in fake.BOOK["orders"])
    assert accounts.load()["connections"]["demo"]["candidate"]["reads"] == 1


def test_a_waiting_approval_from_the_old_account_cannot_reach_the_new(t):
    read(t, 1000)
    a = t.handle_signal(sig(), {"connection": "demo", "mode": "ask"}, RISK)
    assert a["account"] == "a1"
    change(t, at=2000)
    with pytest.raises(trader.TradeError):
        t.decide(a["id"], True)


def test_a_new_signal_on_the_same_market_after_the_start_opens_fresh(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    old = t.positions()["demo:BTCUSDT"]
    fake.BOOK["positions"].clear()
    change(t, at=2000, equity=100.0)
    start(t, 40.0, [])
    ev = t.handle_signal(sig(bar_ts=(int(time.time()) - 5) * 1000), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["account"] == "a2" and ev["order_id"] != old["order_id"]


# ---------------------------------------------------------------- crash and two processes

def test_crash_between_detection_and_acting_is_done_once_later(t):
    deploy()
    read(t, 1000)
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1060, conn=t.connections()["demo"])
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1120, conn=t.connections()["demo"])
    assert accounts.pending(), "saved, not yet acted on"
    t2 = trader.Trader(state.load_config())   # the next start
    t2.reconcile()
    t2.reconcile()
    assert len(events("account_changed")) == 1 and not accounts.pending()


def test_crash_after_journalling_does_not_journal_twice(t):
    read(t, 1000)
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1060, conn=t.connections()["demo"])
    accounts.observe("demo", ident("EV-NEXT"), 500.0, now=1120, conn=t.connections()["demo"])
    ch = [c for c in accounts.pending() if c["kind"] == "changed"][0]
    t._account_event(ch, {})          # journalled, then the process died before marking it
    t.apply_account_changes()
    assert len(events("account_changed")) == 1


def test_two_processes_reading_at_once_make_one_change(t):
    read(t, 1000)
    code = ("import sys, json; from dashboard import accounts\n"
            "for at in (2000, 2060, 2120):\n"
            "    accounts.observe('demo', {'id': 'EV-NEXT', 'state': 'active'}, 500.0, now=at,"
            " conn={'kind': 'fake_accounts'})\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    procs = [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(2)]
    assert all(p.wait(60) == 0 for p in procs)
    data = accounts.load()
    assert [c["kind"] for c in data["changes"]].count("changed") == 1
    assert len(data["accounts"]) == 2
    t.apply_account_changes()
    assert len(events("account_changed")) == 1


def test_files_are_private_and_a_cut_off_record_blocks_entries(t):
    read(t, 1000)
    mode = stat.S_IMODE((state.home() / accounts.FILE).stat().st_mode)
    assert mode == 0o600
    (state.home() / accounts.FILE).write_text('{"accounts": {"a1": ')
    assert "cannot be read" in accounts.entry_block("demo")
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected"


# ---------------------------------------------------------------- scenario 2, 3: connections

def test_removed_and_added_again_on_a_new_account_is_held(t):
    deploy()
    read(t, 1000)
    t.remove_connection("demo")
    assert accounts.load()["accounts"]["a1"]["state"] == "ended"
    fake.BOOK["identity"] = ident("EV-NEXT")
    fake.BOOK["balance"] = 500.0
    fake_check = fake.FakeAccountsAdapter.check
    try:
        fake.FakeAccountsAdapter.check = lambda self: {"ok": True, "balance": 500.0, "account_id": "EV-NEXT"}
        t.add_connection("demo", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k"})
    finally:
        fake.FakeAccountsAdapter.check = fake_check
    hold = accounts.load()["connections"]["demo"]["hold"]
    assert hold["kind"] == "changed" and hold["to"] == "a2"
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"]


def test_added_again_on_the_same_account_continues_it(t):
    read(t, 1000)
    t.remove_connection("demo")
    fake_check = fake.FakeAccountsAdapter.check
    try:
        fake.FakeAccountsAdapter.check = lambda self: {"ok": True, "balance": 100.0, "account_id": VENUE_ID}
        t.add_connection("demo", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k"})
    finally:
        fake.FakeAccountsAdapter.check = fake_check
    data = accounts.load()
    assert data["connections"]["demo"]["hold"] is None and data["accounts"]["a1"]["state"] == "active"


def test_another_name_is_its_own_connection_and_account(t):
    read(t, 1000)
    t.add_connection("demo-2", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k2"})
    accounts.observe("demo-2", ident("EV-NEXT"), 500.0, now=1100, conn=t.connections()["demo-2"])
    data = accounts.load()
    assert data["connections"]["demo-2"]["current"] == "a2" and data["connections"]["demo"]["current"] == "a1"
    assert data["accounts"]["a2"]["label"] == "Account 1"   # numbered per connection
    assert data["connections"]["demo-2"]["hold"] is None


# ---------------------------------------------------------------- scenario 13: old rows

def test_old_rows_go_to_earlier_account_when_the_start_is_not_known(t):
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=-1.0, account=None)
    read(t, 1000)
    data = accounts.load()
    earlier = [a for a in data["accounts"].values() if a["legacy"]]
    assert len(earlier) == 1 and earlier[0]["label"] == "Earlier account"
    rows = accounts.attribute([r for r in journal() if r["event"] == "closed"])
    assert rows[0]["account"] == earlier[0]["key"]


def test_old_rows_are_split_where_the_venue_says_when_the_account_started(t):
    trader._journal("closed", connection="demo", strategy="x", symbol="A", pnl=-1.0, account=None)
    rows = journal()
    start = rows[-1]["at"]
    for r in rows:
        if r["event"] == "closed":
            r["at"] = start - 100
    trader._journal("closed", connection="demo", strategy="x", symbol="B", pnl=2.0, account=None)
    (state.home() / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows) +
                                               (state.home() / "trades.jsonl").read_text().splitlines()[-1] + "\n")
    read(t, start + 10, started_at=start)
    got = {r["symbol"]: r["account"] for r in accounts.attribute(journal()) if r["event"] == "closed"}
    assert got["B"] == "a1" and got["A"] != "a1"


def test_trades_jsonl_is_never_rewritten(t):
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=-1.0, account=None)
    before = (state.home() / "trades.jsonl").read_text()
    read(t, 1000)
    after = (state.home() / "trades.jsonl").read_text()
    assert after.startswith(before)


# ---------------------------------------------------------------- scenario 14, 15: looking back, scoping

def test_views_are_per_account_and_an_ended_one_keeps_its_result(t):
    read(t, 1000, equity=100.0)
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=-7.35)
    fake.BOOK["balance"] = 92.65
    read(t, 1030, equity=92.65)
    read(t, 1060, "EV-NEXT", equity=500.0)
    read(t, 1120, "EV-NEXT", equity=500.0)
    start(t, 40.0, [])
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=3.0)
    rows = trader.journal(1000)
    cur = desk_stats.scorecards(accounts.scope(accounts.attribute(rows), "current"))
    old = desk_stats.scorecards(accounts.scope(accounts.attribute(rows), "a1"))
    every = desk_stats.scorecards(rows)
    assert cur["totals"]["realised_pnl"] == 3.0 and old["totals"]["realised_pnl"] == -7.35
    assert every["totals"]["realised_pnl"] == pytest.approx(-4.35)
    a1 = next(a for a in t.accounts_view()["accounts"] if a["key"] == "a1")
    assert a1["state"] == "ended" and a1["trades_pnl"] == -7.35 and a1["trades"] == 1
    rep = review.build(days=3650, account="a1")
    assert rep["totals"]["net_pnl"] == pytest.approx(-7.35) and rep["filters"]["account_scope"] == "a1"
    assert review.build(days=3650, account="current")["totals"]["net_pnl"] == pytest.approx(3.0)


def test_the_venue_account_id_never_leaves_its_hash(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    change(t, at=2000)
    for name in ("trades.jsonl", accounts.FILE, "positions.json"):
        p = state.home() / name
        if p.exists():
            assert VENUE_ID not in p.read_text()
    assert VENUE_ID not in json.dumps(t.accounts_view())


def test_a_label_is_local_and_editable(t):
    read(t, 1000)
    accounts.set_label("a1", "  First   try ")
    assert t.accounts_view()["accounts"][0]["label"] == "First try"
    with pytest.raises(ValueError):
        accounts.set_label("a9", "x")


# ---------------------------------------------------------------- scenario 17: top-up or reset

def test_a_rise_with_nothing_open_is_held_not_profit(t):
    read(t, 1000, equity=94.0)
    t.observe_account("demo", t.adapter("demo"), 94.0)
    fake.BOOK["balance"] = 100.0
    accounts.observe("demo", ident(), 100.0, quiet=True, now=1100, conn=t.connections()["demo"])
    t.apply_account_changes()
    assert "top-up or a reset" in accounts.entry_block("demo")
    assert len(events("account_balance_rose")) == 1
    t.keep_counting_account("demo", account="a1")
    assert accounts.entry_block("demo") is None


def test_a_rise_can_be_counted_from_the_new_balance(t):
    read(t, 1000, equity=94.0)
    accounts.observe("demo", ident(), 100.0, quiet=True, now=1100, conn=t.connections()["demo"])
    fake.BOOK["balance"] = 100.0
    res = start(t, None, [])
    assert res["start_equity"] == 100.0 and t.connections()["demo"]["baseline_equity"] == 100.0


def test_a_rise_while_trading_is_not_held(t):
    read(t, 1000, equity=94.0)
    accounts.observe("demo", ident(), 100.0, quiet=False, now=1100, conn=t.connections()["demo"])
    assert accounts.entry_block("demo") is None


# ---------------------------------------------------------------- the Fortell adapter, offline

def _fortell(acct, progress=None):
    from dashboard.adapters import fortell
    ad = fortell.Adapter({"kind": "fortell", "ledger": "challenge"}, {"api_key": "fk_test"})
    ad._account_cache, ad._account_at = acct, time.time()
    if progress is not None:
        ad._progress_memo, ad._progress_at = progress, time.time()
    ad._call = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no venue call"))
    return ad


def test_fortell_reads_the_account_from_what_it_already_has():
    ad = _fortell({"accountId": "EV-1", "capitalUsd": 100.0},
                  {"challenge": {"endsAt": time.time() + 86400, "startedAt": 1_700_000_000_000}})
    got = ad.account_identity()
    assert got["id"] == "EV-1" and got["state"] is None and got["started_at"] == 1_700_000_000
    assert got["size_usd"] == 100.0


def test_fortell_time_ran_out_and_status_words():
    assert _fortell({"accountId": "EV-1"}, {"challenge": {"endsAt": time.time() - 5}}).account_identity()["reason"] \
        == "its time ran out"
    got = _fortell({"accountId": "EV-1"}, {"challenge": {"status": "passed"}}).account_identity()
    assert got["state"] == "ended" and got["result"] == "Passed"
    assert _fortell({"accountId": "EV-1"}, {"challenge": {"status": "weird"}}).account_identity()["state"] is None
    assert _fortell({"accountId": "EV-1"}, {"challenge": {"status": "active"}}).account_identity()["state"] == "active"


def test_fortell_without_a_progress_read_still_gives_the_id():
    got = _fortell({"accountId": "EV-9"}).account_identity()
    assert got["id"] == "EV-9" and got["state"] is None


# ---------------------------------------------------------------- the reader only watches good reads

def test_live_reader_observes_only_after_a_good_read(t):
    from dashboard import live_accounts
    r = live_accounts.LiveAccountReader(t, interval=60, now=lambda: 5000.0)
    r.refresh_due()
    assert accounts.current("demo") == "a1"
    fake.BOOK["identity"] = ident("EV-NEXT")
    bad = fake.FakeAccountsAdapter.balance
    try:
        fake.FakeAccountsAdapter.balance = lambda self, s: (_ for _ in ()).throw(RuntimeError("down"))
        r._read_one("demo", 5100.0)
    finally:
        fake.FakeAccountsAdapter.balance = bad
    assert accounts.load()["connections"]["demo"]["candidate"] is None


# ---------------------------------------------------------------- CLI

def test_cli_accounts_lists_and_labels(t, capsys):
    from dashboard import cli
    change(t)
    cli.main(["accounts"]) if hasattr(cli, "main") else cli.build_parser().parse_args(["accounts"]).fn(
        cli.build_parser().parse_args(["accounts"]))
    out = json.loads(capsys.readouterr().out)
    assert {a["label"] for a in out["accounts"]} == {"Account 1", "Account 2"}
    assert any("Account 2 started" in s for s in out["says"])
    assert VENUE_ID not in json.dumps(out)
    args = cli.build_parser().parse_args(["accounts", "--show", "Account 1", "--label", "First"])
    args.fn(args)
    assert json.loads(capsys.readouterr().out)["label"] == "First"
    args = cli.build_parser().parse_args(["trading", "--account", "a2"])
    args.fn(args)
    assert json.loads(capsys.readouterr().out)["account_scope"] == "a2"


def test_cli_cannot_start_trading_on_a_new_account():
    from dashboard import cli
    p = cli.build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["accounts", "--start"])


# ---------------------------------------------------------------- every position record knows its account

@pytest.fixture
def every_record_has_its_account(monkeypatch):
    """Fails when any path writes a position record on a connection that can tell accounts apart
    without its account fields."""
    real = trader.Trader._save_positions

    def check(self, p):
        for k, pos in p.items():
            assert pos.get("account"), f"{k} written without its account"
        return real(self, p)
    monkeypatch.setattr(trader.Trader, "_save_positions", check)


def test_a_normal_fill_is_confirmed_on_its_account(t, every_record_has_its_account):
    read(t, 1000)
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["account"] == "a1" and not ev.get("account_unsure")
    assert accounts.entry_block("demo") is None


def test_account_changed_between_send_and_fill_is_unsure_and_kept(t, every_record_has_its_account):
    read(t, 1000)
    fake.BOOK["identity_after_open"] = ident("EV-NEXT")
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "opened" and ev["account_unsure"] is True
    assert any("not confirmed" in r for r in t.handle_signal(
        sig(symbol="ETHUSDT"), {"connection": "demo", "mode": "auto"}, RISK)["reasons"])
    # the change is confirmed: the position still shows on the venue, so it is kept on the new account
    read(t, 1060, "EV-NEXT")
    read(t, 1120, "EV-NEXT")
    pos = t.positions()["demo:BTCUSDT"]
    assert pos["account"] == "a2" and pos["account_unsure"] is True
    assert len(events("account_position_kept")) == 1 and not [r for r in events("closed")]
    t.observe_account("demo", t.adapter("demo"), 500.0)   # a good read of a2 clears it
    assert "account_unsure" not in t.positions()["demo:BTCUSDT"]


@pytest.mark.parametrize("bad", [RuntimeError("read failed"), "no id"])
def test_an_identity_read_that_fails_or_has_no_id_leaves_it_unsure_until_a_good_read(t, bad, every_record_has_its_account):
    read(t, 1000)
    fake.BOOK["identity_after_open"] = bad if isinstance(bad, Exception) else ident(None)
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["account_unsure"] is True
    fake.BOOK["identity"] = ident()          # the venue answers again, the same account
    t.observe_account("demo", t.adapter("demo"), 100.0)
    assert "account_unsure" not in t.positions()["demo:BTCUSDT"]
    assert accounts.entry_block("demo") is None


def test_an_unsure_position_is_never_settled_dropped_or_closed_without_proof(t, monkeypatch):
    read(t, 1000)
    fake.BOOK["identity_after_open"] = RuntimeError("read failed")
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    fake.BOOK["positions"].clear()           # the venue's reads stop showing it
    monkeypatch.setattr(trader, "MISS_PROTECTED_MAX_SECONDS", 0.0)
    for _ in range(4):
        t.reconcile()
        for c in list(t._checked_at):
            t._checked_at[c] -= 120
        for m in t._missing.values():
            m["last_at"] -= 120
    assert "demo:BTCUSDT" in t.positions()
    assert not events("closed") and not events("closed_without_proof")
    assert len(events("missing_account_unsure")) == 1


def test_a_fill_unknown_record_is_unsure_and_not_dropped(t, monkeypatch, every_record_has_its_account):
    from dashboard import adapters
    read(t, 1000)
    fake.BOOK["identity"] = RuntimeError("read failed")
    monkeypatch.setattr(fake.FakeAccountsAdapter, "open",
                        lambda self, *a, **k: (_ for _ in ()).throw(adapters.UnknownOrderError("reply lost")))
    fake.BOOK["identity"] = ident()
    real_ident = fake.FakeAccountsAdapter.account_identity
    calls = {"n": 0}

    def flaky(self):
        calls["n"] += 1
        if calls["n"] > 0 and "demo:BTCUSDT" in t.positions():
            raise RuntimeError("read failed")
        return real_ident(self)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "account_identity", flaky)
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "open_unknown" and ev["account_unsure"] is True
    monkeypatch.setattr(trader, "MISS_PROTECTED_MAX_SECONDS", 0.0)
    for _ in range(3):
        t.reconcile()
        for c in list(t._checked_at):
            t._checked_at[c] -= 120
        for m in t._missing.values():
            m["last_at"] -= 120
    assert "demo:BTCUSDT" in t.positions() and not events("open_not_filled")
    monkeypatch.setattr(fake.FakeAccountsAdapter, "account_identity", real_ident)
    t.observe_account("demo", t.adapter("demo"), 100.0)
    assert "account_unsure" not in t.positions()["demo:BTCUSDT"]
    for _ in range(3):
        t.reconcile()
        for c in list(t._checked_at):
            t._checked_at[c] -= 120
        for m in t._missing.values():
            m["last_at"] -= 120
    assert len(events("open_not_filled")) == 1, "once confirmed, the reads decide again"


def test_an_open_without_a_stop_is_booked_first_and_unsure(t, monkeypatch, every_record_has_its_account):
    from dashboard import adapters
    read(t, 1000)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "open", lambda self, *a, **k: (_ for _ in ()).throw(
        adapters.ProtectionError("stop refused", still_open={"qty": 0.0001, "price": 60_000.0, "order_id": "x1"})))
    seen = {}
    real = fake.FakeAccountsAdapter.account_identity

    def ask(self):
        seen["booked_before_asking"] = "demo:BTCUSDT" in t.positions()
        raise RuntimeError("read failed")
    monkeypatch.setattr(fake.FakeAccountsAdapter, "account_identity", ask)
    monkeypatch.setattr(trader.Trader, "_account_send_check", lambda self, *a: None)
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "open_unprotected" and ev["account_unsure"] is True
    assert seen["booked_before_asking"] is True
    monkeypatch.setattr(fake.FakeAccountsAdapter, "account_identity", real)


def test_after_a_change_an_old_position_the_venue_cannot_be_read_for_is_not_settled(t, monkeypatch):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    fake.BOOK["positions"].clear()
    real = fake.FakeAccountsAdapter.position
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", lambda self, s: (_ for _ in ()).throw(RuntimeError("down")))
    read(t, 1060, "EV-NEXT")
    read(t, 1120, "EV-NEXT")
    assert "demo:BTCUSDT" in t.positions() and accounts.pending()
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", real)
    t.apply_account_changes()
    assert t.positions() == {} and len([r for r in events("closed") if r.get("account_ended")]) == 1
    assert len(events("account_changed")) == 1


def test_start_decides_unsure_positions_with_one_fresh_read(t):
    read(t, 1000)
    change(t, at=2000)
    fake.BOOK["identity_after_open"] = RuntimeError("read failed")
    # an unsure record on the new account (booked while its id could not be read)
    pos = {"connection": "demo", "strategy": "s", "symbol": "BTCUSDT", "side": "long", "qty": 0.001,
           "entry": 60_000.0, "stop": 59_000.0, "target": None, "order_id": "o9", "opened_at": 1,
           "account": "a2", "account_unsure": True}
    state.write_json("positions.json", {"demo:BTCUSDT": pos})
    start(t, 40.0, [])
    assert t.positions() == {}, "not shown on the venue: it went with the old account"


# ---------------------------------------------------------------- removed, and added under a new name

def test_removed_connection_stays_readable_and_nothing_moves_to_the_new_name(t):
    deploy()
    read(t, 1000)
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=-7.35)
    deployments._save([dict(d, approval="off") if d["mode"] == "live" else d for d in deployments.load()])
    t.remove_connection("demo")
    t.add_connection("demo-2", {"kind": "fake_accounts", "testnet": True}, {"api_key": "k2"})
    accounts.observe("demo-2", ident("EV-NEXT"), 500.0, now=1100, conn=t.connections()["demo-2"])
    view = t.accounts_view()
    old = next(a for a in view["accounts"] if a["connection"] == "demo")
    assert old["state"] == "ended" and old["reason"] == "you removed its connection" and old["trades_pnl"] == -7.35
    assert not old["current"] and view["connections"]["demo"]["current"] is None
    new = next(a for a in view["accounts"] if a["connection"] == "demo-2")
    assert new["current"] and new["floor_usd"] is None and new["trades"] == 0
    assert [d["venue"] for d in deployments.load() if d["mode"] == "live"] == ["demo"], "nothing moved"
    rows = accounts.scope(accounts.attribute(trader.journal(100)), "current")
    assert not [r for r in rows if r.get("connection") == "demo" and r["event"] == "closed"]


def test_a_connection_removed_before_the_upgrade_keeps_its_history_apart(t):
    # rows of a connection that was removed on an older version: no account on them, not connected
    trader._journal("closed", connection="old-venue", strategy="x", symbol="BTCUSDT", pnl=-2.0, account=None)
    view = t.accounts_view()
    old = next(a for a in view["accounts"] if a["connection"] == "old-venue")
    assert old["label"] == "Earlier account" and old["state"] == "ended" and old["trades_pnl"] == -2.0
    assert not old["current"]
    rows = accounts.scope(accounts.attribute(trader.journal(100)), "current")
    assert not [r for r in rows if r.get("connection") == "old-venue"]


def test_rows_from_when_the_connection_was_set_up_on_this_account_are_its_own(t):
    # a home from before: the connection's keys check stored this id when it was added
    conns = t.connections()
    conns["demo"]["account_id"] = VENUE_ID
    conns["demo"]["added_at"] = 500
    state.write_json("connections.json", conns)
    (state.home() / accounts.FILE).unlink(missing_ok=True)
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=1.5, account=None)
    read(t, 1000)
    got = [r for r in accounts.attribute(journal()) if r["event"] == "closed"]
    assert got[0]["account"] == "a1"


# ---------------------------------------------------------------- the page's doors

def _serve(t):
    import threading
    from http.server import ThreadingHTTPServer
    from dashboard import dashboard as dash
    live = dash.Live(state.load_config())
    live.trader = t
    handler = type("H", (dash._Handler,), {"live": live, "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, handler.port


def _call(port, path, body=None, headers=None):
    import urllib.error
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST",
                                 headers={"X-Opentradingagents-Token": "tok", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@pytest.mark.parametrize("headers, code", [({}, 403), ({"Sec-Fetch-Site": "same-origin"}, 200)])
def test_starting_on_a_new_account_is_taken_from_the_page_only(t, headers, code):
    change(t)
    srv, port = _serve(t)
    try:
        got, body = _call(port, "/api/accounts/start", {"connection": "demo", "account": "a2", "floor_usd": 40, "choices": []}, headers)
    finally:
        srv.shutdown()
    assert got == code
    assert (accounts.entry_block("demo") is None) == (code == 200)


def test_scorecards_follow_the_account_view(t):
    read(t, 1000)
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=-7.35)
    change(t, at=2000)
    start(t, 40.0, [])
    trader._journal("closed", connection="demo", strategy="x", symbol="BTCUSDT", pnl=3.0)
    srv, port = _serve(t)
    try:
        cur = _call(port, "/api/desk/scorecards?account=current")[1]["totals"]["realised_pnl"]
        old = _call(port, "/api/desk/scorecards?account=a1")[1]["totals"]["realised_pnl"]
        every = _call(port, "/api/desk/scorecards")[1]["totals"]["realised_pnl"]
        view = _call(port, "/api/accounts")[1]
    finally:
        srv.shutdown()
    assert (cur, old) == (3.0, -7.35) and every == pytest.approx(-4.35)
    assert {a["label"] for a in view["accounts"]} == {"Account 1", "Account 2"} and VENUE_ID not in json.dumps(view)


# ---------------------------------------------------------------- a trade on the new account that is not ours

def _ours(t, account, **kw):
    now = int(time.time())
    pos = {"account": account, "connection": "demo", "strategy": "s", "symbol": "BTCUSDT", "side": "long",
           "qty": 0.001, "entry": 60000.0, "stop": 59000.0, "target": None, "order_id": "1", "stop_order_id": "2",
           "target_order_id": None, "signal": "x", "opened_at": now - 3600, "expected_price": 60000.0,
           "timeframe": "1h", **kw}
    state.write_json("positions.json", {"demo:BTCUSDT": pos})
    return pos


def test_the_users_own_trade_on_the_new_account_is_left_alone(t):
    now = time.time()
    read(t, now - 100)
    _ours(t, accounts.key_for("demo"))
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.05, "entry": 61234.0}   # the user's own
    read(t, now - 60, vid="EV-NEXT-2B", equity=500.0)
    read(t, now - 10, vid="EV-NEXT-2B", equity=500.0)
    assert t.positions() == {}, "market and side alone are not ours"
    assert len(events("account_other_trade_left")) == 1
    t.kill(True)
    assert fake.BOOK["positions"]["BTCUSDT"]["qty"] == 0.05, "the user's own trade is still open"


def test_our_trade_on_the_new_account_is_kept_also_after_a_partial_close(t):
    now = time.time()
    read(t, now - 100)
    _ours(t, accounts.key_for("demo"))
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.0005, "entry": 60030.0}   # smaller, same entry
    read(t, now - 60, vid="EV-NEXT-2B", equity=500.0)
    read(t, now - 10, vid="EV-NEXT-2B", equity=500.0)
    pos = t.positions()["demo:BTCUSDT"]
    assert pos["account"] == "a2" and pos["account_unsure"] is True


def test_a_bigger_size_is_never_ours(t):
    now = time.time()
    read(t, now - 100)
    _ours(t, accounts.key_for("demo"))
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.0011, "entry": 60000.0}
    read(t, now - 60, vid="EV-NEXT-2B", equity=500.0)
    read(t, now - 10, vid="EV-NEXT-2B", equity=500.0)
    assert t.positions() == {}


def test_start_does_not_adopt_a_different_trade(t):
    change(t)
    _ours(t, "a2", account_unsure=True)
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.05, "entry": 61234.0}
    start(t, 40.0, [])
    assert t.positions() == {} and fake.BOOK["positions"]["BTCUSDT"]["qty"] == 0.05
    assert len(events("account_other_trade_left")) == 1


def test_a_trade_whose_fill_was_never_read_is_held_and_asked(t):
    now = time.time()
    read(t, now - 100)
    _ours(t, accounts.key_for("demo"), account_unsure=True,
          provisional={"since": int(now) - 3600, "reason": "reply lost"})
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60010.0}
    read(t, now - 60, vid="EV-NEXT-2B", equity=500.0)
    read(t, now - 10, vid="EV-NEXT-2B", equity=500.0)
    pos = t.positions()["demo:BTCUSDT"]
    assert pos["account_ask"] is True and len(events("account_position_check")) == 1
    sent = list(fake.BOOK["orders"])
    res = t.kill(True)
    assert not res["closed"] and res["failed"] and fake.BOOK["orders"] == sent
    t.kill(False, source="dashboard")
    t.observe_account("demo", t.adapter("demo"), 500.0)   # a good read does not clear it: only you do
    assert t.positions()["demo:BTCUSDT"]["account_ask"] is True
    with pytest.raises(trader.TradeError, match="say whether"):
        start(t, 40.0, [])
    start(t, 40.0, [], positions={"demo:BTCUSDT": "not_mine"})
    assert t.positions() == {} and "BTCUSDT" in fake.BOOK["positions"]


def test_a_trade_you_say_is_yours_is_kept_on_the_new_account(t):
    now = time.time()
    read(t, now - 100)
    _ours(t, accounts.key_for("demo"), account_unsure=True, provisional={"since": int(now), "reason": "lost"})
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60010.0}
    read(t, now - 60, vid="EV-NEXT-2B", equity=500.0)
    read(t, now - 10, vid="EV-NEXT-2B", equity=500.0)
    start(t, 40.0, [], positions={"demo:BTCUSDT": "mine"})
    pos = t.positions()["demo:BTCUSDT"]
    assert pos["account"] == "a2" and "account_unsure" not in pos and "account_ask" not in pos


# ---------------------------------------------------------------- an old account's position at close time

def _legacy_before_start(t):
    """A home from an older version: a position and a journal row from before the venue says
    the current account started, so an Earlier account exists and the position is judged its."""
    now = int(time.time())
    (state.home() / accounts.FILE).unlink(missing_ok=True)
    trader._journal("closed", connection="demo", strategy="x", symbol="ETHUSDT", pnl=-1.0, account=None)
    rows = journal()
    rows[-1]["at"] = now - 7200
    (state.home() / "trades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    pos = _ours(t, None, opened_at=now - 86400)
    pos.pop("account")
    state.write_json("positions.json", {"demo:BTCUSDT": pos})
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60000.0}
    fake.BOOK["identity"] = ident(started_at=now - 3600)
    t.observe_account("demo", t.adapter("demo"), 100.0)
    assert t._of_old_account(t.positions()["demo:BTCUSDT"])


def test_kill_reads_the_venue_before_settling_and_closes_a_real_position(t):
    _legacy_before_start(t)
    res = t.kill(True)
    assert "BTCUSDT" not in fake.BOOK["positions"], "it was still open at the venue, so it was closed there"
    assert len(res["closed"]) == 1 and res["closed"][0]["pnl"] is not None


def test_kill_with_a_failed_read_reports_it_still_open_and_retries(t, monkeypatch):
    _legacy_before_start(t)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position",
                        lambda self, s: (_ for _ in ()).throw(RuntimeError("venue down")))
    res = t.kill(True)
    assert not res["closed"] and len(res["failed"]) == 1
    pos = t.positions()["demo:BTCUSDT"]
    assert pos["pending_close"]["attempts"] == 1 and "BTCUSDT" in fake.BOOK["positions"]


def _unsure_long(entry=60_000.0):
    now = int(time.time())
    state.write_json("positions.json", {"demo:BTCUSDT": {
        "account": accounts.key_for("demo"), "account_unsure": True, "connection": "demo", "strategy": "s",
        "symbol": "BTCUSDT", "side": "long", "qty": 0.001, "entry": entry, "stop": 59_000.0, "target": None,
        "order_id": "1", "stop_order_id": "2", "target_order_id": None, "signal": "x", "opened_at": now,
        "expected_price": entry, "timeframe": "1h"}})
    # filled 0.5% away from what our record says
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60_300.0, "entry_ts": now}


def test_stop_right_after_a_fill_closes_it_when_the_account_is_confirmed(t):
    """The account did not change: a fill price that differs from our record must not make the
    kill switch call the position closed while it is open."""
    read(t, time.time() - 100)
    _unsure_long()
    t.kill(True)
    assert "BTCUSDT" not in fake.BOOK["positions"] and not t.positions()


def test_stop_with_the_account_unreadable_never_calls_an_open_position_closed(t):
    read(t, time.time() - 100)
    _unsure_long()
    fake.BOOK["identity"] = RuntimeError("no answer")
    out = t.kill(True)
    assert "BTCUSDT" in fake.BOOK["positions"]          # it cannot be told whose it is: not touched
    assert out["failed"] and not out["closed"]           # and it is said to be still open
    assert "demo:BTCUSDT" in t.positions()
    assert not t.positions()["demo:BTCUSDT"].get("account_ask")   # no question the page cannot answer
    fake.BOOK["identity"] = ident()                      # the account reads again
    t.kill(True)
    assert "BTCUSDT" not in fake.BOOK["positions"] and not t.positions()


def test_an_unknown_fill_never_takes_over_the_users_own_trade(t):
    """The fill was never read and the account cannot be confirmed: the size and entry of the
    trade the venue shows are not copied into our record, where they would pass for ours."""
    read(t, time.time() - 100)
    _unsure_long()
    p = state.read_json("positions.json", {})
    p["demo:BTCUSDT"]["provisional"] = {"since": int(time.time()), "reason": "reply lost"}
    state.write_json("positions.json", p)
    fake.BOOK["positions"]["BTCUSDT"].update(qty=0.05, entry=61_234.0)
    fake.BOOK["identity"] = ident("EV-NEXT-2B")          # the venue shows another account
    pos = t.positions()["demo:BTCUSDT"]
    t._resolve_provisional("demo:BTCUSDT", pos, t.adapter("demo").position("BTCUSDT"))
    t.reconcile()
    now = t.positions()["demo:BTCUSDT"]
    assert now["provisional"] and now["qty"] == 0.001 and now["entry"] == 60_000.0
    t.kill(True)
    assert fake.BOOK["positions"]["BTCUSDT"]["qty"] == 0.05


def test_a_held_position_is_released_once_it_is_gone_from_the_venue(t, monkeypatch):
    """No answer is needed to get out of it: closed on the venue, it clears, but not on one
    empty read."""
    monkeypatch.setattr(trader, "MISS_CONFIRM_SECONDS", 0)
    read(t, time.time() - 100)
    _unsure_long()
    p = state.read_json("positions.json", {})
    p["demo:BTCUSDT"]["account_ask"] = True
    state.write_json("positions.json", p)
    out = t.kill(True)
    assert out["failed"] and "BTCUSDT" in fake.BOOK["positions"] and t.positions()["demo:BTCUSDT"]["pending_close"]
    shown = dict(fake.BOOK["positions"])
    fake.BOOK["positions"].clear()
    out = t.kill(True)                                   # one empty read: still on the books
    assert out["failed"] and t.positions()
    fake.BOOK["positions"].update(shown)                 # it was only a hiccup
    assert t.kill(True)["failed"] and t.positions()
    fake.BOOK["positions"].clear()
    assert t.kill(True)["failed"] and t.positions()      # and the count started over
    for _ in range(trader.MISS_CONFIRM_READS - 1):
        t.kill(True)
    assert not t.positions()


def test_a_stop_never_closes_a_trade_in_the_other_direction(t):
    read(t, time.time() - 100)
    _unsure_long()
    fake.BOOK["positions"]["BTCUSDT"]["side"] = "short"
    out = t.kill(True)
    assert out["failed"] and fake.BOOK["positions"]["BTCUSDT"]["side"] == "short"


def test_the_other_direction_is_never_closed_on_a_second_kill(t):
    read(t, time.time() - 100)
    _unsure_long()
    fake.BOOK["positions"]["BTCUSDT"]["side"] = "short"
    for _ in range(2):   # the first try may clear the unsure mark; the second must refuse as well
        out = t.kill(True)
        assert out["failed"] and not out["closed"]
        assert fake.BOOK["positions"]["BTCUSDT"]["side"] == "short"


def test_the_other_direction_is_never_closed_by_the_retry_in_reconcile(t):
    read(t, time.time() - 100)
    _unsure_long()
    fake.BOOK["positions"]["BTCUSDT"]["side"] = "short"
    t.kill(True)
    p = state.read_json("positions.json", {})
    p["demo:BTCUSDT"].pop("account_unsure", None)     # cleared meanwhile, by another read
    p["demo:BTCUSDT"]["pending_close"]["next_try"] = 0
    state.write_json("positions.json", p)
    t.reconcile()
    assert fake.BOOK["positions"]["BTCUSDT"]["side"] == "short" and "demo:BTCUSDT" in t.positions()


def test_a_close_on_an_aware_connection_with_a_failed_read_sends_nothing(t, monkeypatch):
    read(t, time.time() - 100)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", lambda self, s: (_ for _ in ()).throw(RuntimeError("down")))
    sent = list(fake.BOOK["orders"])
    out = t.kill(True)
    assert out["failed"] and fake.BOOK["orders"] == sent and "demo:BTCUSDT" in t.positions()


@pytest.mark.parametrize("verdict", ["protected_timeout", "no_deal_timeout"])
def test_a_held_position_stays_on_a_timeout(t, monkeypatch, verdict):
    read(t, time.time() - 100)
    _unsure_long()
    p = state.read_json("positions.json", {})
    p["demo:BTCUSDT"]["account_ask"] = True
    state.write_json("positions.json", p)
    fake.BOOK["positions"].clear()
    monkeypatch.setattr(trader.Trader, "_confirm_missing_reads", lambda self, k, pos, now: verdict)
    out = t.kill(True)
    assert out["failed"] and "demo:BTCUSDT" in t.positions()
    assert not [r for r in events("closed")]


# ---------------------------------------------------------------- a refused start changes nothing

def _two_unsure(t):
    """On the account in force: one position the venue shows as another trade, one it does not show."""
    base = {"account": accounts.current("demo"), "account_unsure": True, "connection": "demo", "strategy": "s",
            "side": "long", "qty": 0.001, "entry": 60_000.0, "stop": 59_000.0, "target": None, "order_id": "1",
            "stop_order_id": "2", "opened_at": 1, "timeframe": "1h"}
    state.write_json("positions.json", {"demo:BTCUSDT": {**base, "symbol": "BTCUSDT"},
                                        "demo:ETHUSDT": {**base, "symbol": "ETHUSDT", "order_id": "3"}})
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.05, "entry": 61_234.0}


def _hold(**kw):
    accounts.edit(lambda d: d["connections"]["demo"].update(kw))


@pytest.mark.parametrize("case", ["not waiting", "waiting for a new account", "no floor", "not active",
                                  "no balance", "refused at the last moment"])
def test_a_refused_start_leaves_every_position_on_the_books(t, monkeypatch, case):
    change(t)
    _two_unsure(t)
    floor = 40.0
    if case == "not waiting":
        _hold(hold=None)
    elif case == "waiting for a new account":
        _hold(hold={"kind": "ended", "from": "a2", "to": None, "since": 1})
    elif case == "no floor":
        floor = None
    elif case == "not active":
        accounts.edit(lambda d: d["accounts"]["a2"].update(state="ended"))
    elif case == "no balance":
        fake.BOOK["balance"] = 0.0
    else:   # another caller decided between our check and our write
        monkeypatch.setattr(accounts, "start", lambda *a, **k: (_ for _ in ()).throw(ValueError("too late")))
    before, base = t.positions(), t.connections()["demo"]["baseline_equity"]
    with pytest.raises((ValueError, trader.TradeError)):
        start(t, floor, [])
    assert t.positions() == before
    assert not events("closed") and not events("account_other_trade_left")
    assert t.connections()["demo"]["baseline_equity"] == base


def test_a_read_that_fails_midway_starts_nothing(t, monkeypatch):
    change(t)
    _two_unsure(t)
    good = fake.FakeAccountsAdapter.position
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", lambda self, s: good(self, s) if s == "BTCUSDT"
                        else (_ for _ in ()).throw(RuntimeError("down")))
    before = t.positions()
    with pytest.raises(trader.TradeError, match="nothing was changed"):
        start(t, 40.0, [])
    assert t.positions() == before and "Account 2 started" in accounts.entry_block("demo")


def test_a_start_is_for_the_account_you_were_shown(t, monkeypatch):
    """The venue moves to a third account while the start is being checked: the floor you set was
    for Account 2, so it never starts Account 3."""
    change(t)
    _two_unsure(t)
    before, good = t.positions(), fake.FakeAccountsAdapter.position

    def moved(self, s):
        accounts.observe("demo", ident("EV-THIRD"), 500.0, now=5000)
        accounts.observe("demo", ident("EV-THIRD"), 500.0, now=5060)
        return good(self, s)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", moved)
    with pytest.raises(ValueError, match="another account"):
        start(t, 40.0, [])
    assert accounts.current("demo") == "a3" and accounts.floor_for("demo") is None
    assert t.positions() == before


def test_a_crash_right_after_the_start_is_finished_later_and_opens_nothing_meanwhile(t, monkeypatch):
    change(t, equity=500.0)
    _two_unsure(t)
    fake.BOOK["positions"]["ETHUSDT"] = {"side": "long", "qty": 0.001, "entry": 60_000.0}   # this one is ours
    with monkeypatch.context() as m:
        m.setattr(trader.Trader, "_finish_start", lambda self, ch: (_ for _ in ()).throw(OSError("disk full")))
        with pytest.raises(OSError):
            start(t, 40.0, [])
    assert set(t.positions()) == {"demo:BTCUSDT", "demo:ETHUSDT"}
    assert "not finished" in accounts.entry_block("demo")
    again = trader.Trader(state.load_config())            # the app starts again
    again.reconcile()
    again.apply_account_changes()
    assert accounts.entry_block("demo") is None
    pos = again.positions()
    assert set(pos) == {"demo:ETHUSDT"} and pos["demo:ETHUSDT"]["account"] == "a2"
    assert len(events("closed")) == 1 and len(events("account_other_trade_left")) == 1
    assert again.connections()["demo"]["baseline_equity"] == 500.0


def test_two_starts_at_once_make_one(t):
    import threading
    change(t)
    _two_unsure(t)
    ts, res = [t, trader.Trader(state.load_config())], []

    def go(x):
        try:
            res.append(start(x, 40.0, [])["account"])
        except (ValueError, trader.TradeError) as e:
            res.append(e)
    th = [threading.Thread(target=go, args=(x,)) for x in ts]
    [x.start() for x in th]
    [x.join() for x in th]
    assert [r for r in res if r == "a2"] == ["a2"] and len(res) == 2
    assert t.positions() == {} and len(events("closed")) == 2
    assert len(events("account_started")) == 1 and len(events("account_other_trade_left")) == 1


# ---------------------------------------------------------------- an account marked ended by mistake

def end_wrongly(t, at=1060):
    read(t, at, st="ended", reason="its time ran out", result="Passed")
    read(t, at + 60, st="ended", reason="its time ran out", result="Passed")
    assert accounts.load()["accounts"]["a1"]["state"] == "ended"
    fake.BOOK["identity"] = ident()          # the venue shows it active again


def test_you_can_undo_a_wrong_end_and_no_limit_moves(t):
    deploy()
    read(t, 1000)
    accounts.edit(lambda d: d["accounts"]["a1"].update(floor_usd=6.0))
    end_wrongly(t)
    base, day = t.connections()["demo"], state.read_json("day_equity.json", {})
    lim = state.load_config()["limits"]
    fake.BOOK["balance"] = 97.0
    res = reopen(t)
    a1 = accounts.load()["accounts"]["a1"]
    assert a1["state"] == "active" and accounts.entry_block("demo") is None
    assert not (a1["reason"] or a1["result"] or a1["ended_at"] or a1["final_equity"])
    # nothing is loosened: the loss is counted from where it was, and nothing trades by itself
    assert a1["floor_usd"] == 6.0 and a1["start_equity"] == 100.0
    assert t.connections()["demo"] == base and state.load_config()["limits"] == lim
    assert state.read_json("day_equity.json", {}) == day
    assert t.account_state("demo")["account_loss"] == 3.0
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"]
    assert "stays off" in res["says"] and len(events("account_reopened")) == 1
    t.apply_account_changes()
    assert len(events("account_ended")) == 1


def test_a_strategy_set_to_trade_during_the_hold_does_not_start_with_the_undo(t):
    deploy()
    read(t, 1000)
    end_wrongly(t)
    items = state.read_json("deployments.json", [])
    items[1]["approval"] = "auto"            # an agent set it again while nothing could open
    state.write_json("deployments.json", items)
    reopen(t)
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"]


@pytest.mark.parametrize("now_shows, why", [
    (ident(st="ended"), "still shows"), (ident("EV-OTHER"), "another account"), (ident(None), "did not say"),
    (RuntimeError("down"), "could not be read")])
def test_an_end_is_not_undone_without_a_good_read_of_the_same_account(t, now_shows, why):
    read(t, 1000)
    end_wrongly(t)
    fake.BOOK["identity"] = now_shows
    with pytest.raises(trader.TradeError, match=why):
        reopen(t)
    assert accounts.load()["accounts"]["a1"]["state"] == "ended" and "ended" in accounts.entry_block("demo")


def test_only_an_ended_account_can_be_taken_back(t):
    read(t, 1000)
    with pytest.raises(ValueError, match="has not ended"):
        reopen(t)
    change(t, at=2000)      # ended because another account started: that is a start, with its floor
    with pytest.raises(ValueError, match="has not ended"):
        reopen(t)
    assert "Account 2 started" in accounts.entry_block("demo")


def test_money_that_came_in_while_it_was_marked_ended_is_not_profit(t):
    read(t, 1000)
    end_wrongly(t)
    fake.BOOK["balance"] = 150.0
    reopen(t)
    hold = accounts.load()["connections"]["demo"]["hold"]
    assert hold["kind"] == "balance" and hold["rise"] == 50.0
    assert "top-up" in accounts.entry_block("demo")


def test_a_true_end_ends_it_again_after_an_undo(t):
    read(t, 1000)
    end_wrongly(t)
    reopen(t)
    read(t, 5000, st="ended")
    assert accounts.entry_block("demo") is None
    read(t, 5060, st="ended")
    assert "ended" in accounts.entry_block("demo") and len(events("account_ended")) == 2


@pytest.mark.parametrize("headers, code", [({}, 403), ({"Sec-Fetch-Site": "same-origin"}, 200)])
def test_undoing_an_end_is_taken_from_the_page_only(t, headers, code):
    read(t, 1000)
    end_wrongly(t)
    srv, port = _serve(t)
    try:
        got, _ = _call(port, "/api/accounts/reopen", {"connection": "demo", "account": "a1"}, headers)
    finally:
        srv.shutdown()
    assert got == code and (accounts.entry_block("demo") is None) == (code == 200)
    from dashboard import cli
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["accounts", "--reopen"])


def test_one_bad_read_kept_by_the_adapter_never_counts_twice(t):
    """The state came from one reply the adapter still holds (the next one failed): looking at it
    again later is not a second read."""
    read(t, 1000)
    read(t, 1060, st="ended", as_of=1055.0)
    read(t, 1120, st="ended", as_of=1055.0)
    read(t, 1180, st="ended", as_of=1055.0)
    assert accounts.load()["accounts"]["a1"]["state"] == "active"
    read(t, 1240, st="ended", as_of=1235.0)
    assert accounts.load()["accounts"]["a1"]["state"] == "ended"


def test_fortell_says_when_its_state_was_read():
    ad = _fortell({"accountId": "EV-1"}, {"challenge": {"status": "expired"}})
    ad._progress_at -= 90
    assert ad.account_identity()["as_of"] == ad._progress_at
    assert _fortell({"accountId": "EV-1"}).account_identity()["as_of"] == pytest.approx(time.time(), abs=5)


# ---------------------------------------------------------------- a held position is outside Stop all trading

def test_a_held_position_says_stop_all_does_not_cover_it(t, monkeypatch):
    read(t, time.time() - 100)
    _unsure_long()
    t._hold_for_you("demo:BTCUSDT", t.positions()["demo:BTCUSDT"])
    assert "Stop all trading does not close it" in events("account_position_check")[0]["message"]
    sent = list(fake.BOOK["orders"])
    out = t.kill(True)
    assert fake.BOOK["orders"] == sent and not out["closed"]
    assert out["failed"][0]["held"] is True and "does not cover" in out["failed"][0]["error"]
    # tried until the slow pace: the loud message does not claim it is still trying to close it
    for _ in range(len(trader.CLOSE_RETRY_DELAYS)):
        t._close("demo:BTCUSDT", "kill switch")
    loud = events("close_failed")[0]
    assert "does not cover" in loud["message"] and "Still trying" not in loud["message"]
    from dashboard import alerts
    said = json.dumps(alerts.classify("trades.jsonl", loud, "m1"))
    assert "Still trying" not in said and "not covered by Stop all" in said
    # the venue no longer shows it, and that is not proof: no claim that the kill switch covers it
    fake.BOOK["positions"].clear()
    monkeypatch.setattr(trader, "MISS_CONFIRM_SECONDS", 0)
    t._missing.clear()
    for _ in range(3):
        t._confirm_missing("demo:BTCUSDT", t.positions()["demo:BTCUSDT"], time.time())
    said = events("missing_account_unsure")
    assert said and "does not cover" in said[0]["message"] and "kill switch still cover" not in said[0]["message"]


def test_an_answer_lets_the_kill_switch_finish(t):
    change(t)
    _ours(t, "a2", account_unsure=True, account_ask=True)
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60_000.0}
    assert t.kill(True)["failed"]
    start(t, 40.0, [], positions={"demo:BTCUSDT": "mine"})
    p = t.positions()
    p["demo:BTCUSDT"]["pending_close"]["next_try"] = 0
    state.write_json("positions.json", p)
    t.reconcile()
    assert t.positions() == {} and "BTCUSDT" not in fake.BOOK["positions"]


def test_a_held_positions_stop_is_not_moved(t, monkeypatch):
    read(t, time.time() - 100)
    _unsure_long()
    pos = {**t.positions()["demo:BTCUSDT"], "account_ask": True}
    moved = []
    monkeypatch.setattr(fake.FakeAccountsAdapter, "move_stop", lambda self, *a: moved.append(a) or {}, raising=False)
    bar = {"ts": int(time.time()) * 1000, "close": 66_000.0, "high": 66_000.0, "low": 66_000.0, "open": 66_000.0}
    rules = {"trailing_stop": {"activation_r": 1.0, "distance_r": 1.0}}
    t._trail("demo:BTCUSDT", pos, [bar], "1h", rules)
    assert moved == []
    t._trail("demo:BTCUSDT", {**pos, "account_ask": False}, [bar], "1h", rules)
    assert len(moved) == 1, "the same position not held is trailed as usual"


# ---------------------------------------------------------------- an end is undone only on the venue's own word, read now

@pytest.mark.parametrize("now_shows", [
    ident(st=None),                                        # no state, or a word the adapter does not know
    ident(st="paused"),
    ident(as_of=None),                                     # active, but the adapter cannot say when it read that
    ident(as_of="soon"),
    ident(as_of=float("nan")),
    ident(as_of=1_000.0)])                                 # active, in a reply kept from before you pressed
def test_an_end_stands_while_the_venue_does_not_say_active_now(t, now_shows):
    deploy()
    read(t, 1000)
    end_wrongly(t)
    fake.BOOK["identity"] = now_shows
    before = accounts.load()
    with pytest.raises(trader.TradeError, match="did not say.*nothing was changed. Try again in a minute"):
        reopen(t)
    assert accounts.load() == before and not events("account_reopened")


def test_a_state_with_no_time_marks_no_end_either(t):
    """One rule both ways: a state that cannot be dated could be a kept reply, so it neither ends an
    account nor takes an end back. So no adapter can end an account it could never take back."""
    read(t, 1000)
    for i in range(4):
        read(t, 1060 + 60 * i, st="ended", as_of=None)
    data = accounts.load()
    assert data["accounts"]["a1"]["state"] == "active" and data["connections"]["demo"]["ending"] is None


def _fortell_live(monkeypatch, acct, progress):
    """A Fortell adapter whose venue answers with ``acct`` and ``progress`` (a number is an HTTP
    failure), and which still holds an older /progress reply that says active."""
    import urllib.error
    from dashboard.adapters import AdapterError, fortell
    ad = fortell.Adapter({"kind": "fortell", "ledger": "challenge"}, {"api_key": "fk_test"})
    ad._progress_memo, ad._progress_at = {"challenge": {"status": "active"}}, time.time() - 60

    def call(method, path, params=None, body=None):
        assert method == "GET"
        if path != "/progress":
            return {"challenge": {"accountId": VENUE_ID, "equityUsd": 100.0, **acct}}
        if isinstance(progress, int):
            raise AdapterError(f"failed ({progress})") from urllib.error.HTTPError("u", progress, "m", None, None)
        return progress
    monkeypatch.setattr(ad, "_call", call)
    return ad


LATER, PAST = time.time() + 86400 * 30, time.time() - 86400


@pytest.mark.parametrize("acct, progress, undone", [
    ({}, {"challenge": {"status": "active"}}, True),
    ({}, {"challenge": {"endsAt": LATER}}, True),          # no word at all, and its end is still ahead
    ({}, {"challenge": {"status": "weird", "endsAt": LATER}}, False),
    ({}, {"challenge": {}}, False),
    ({}, {}, False),
    ({}, {"challenge": {"status": "active", "endsAt": PAST}}, False),
    ({"active": False}, {"challenge": {"status": "active"}}, False),   # the two replies disagree
    ({"status": "expired"}, {"challenge": {"status": "active"}}, False),
    ({}, 500, False),                                      # /progress fails: the kept "active" does not count
    ({"status": "active"}, 500, False),
    ({"status": "active"}, 404, False),                    # it answered on this key before, so this is a failure
])
def test_fortell_undoes_an_end_only_on_replies_read_now(t, monkeypatch, acct, progress, undone):
    read(t, 1000)
    end_wrongly(t)
    ad = _fortell_live(monkeypatch, acct, progress)
    monkeypatch.setattr(t, "adapter", lambda name: ad)
    if undone:
        reopen(t)
    else:
        with pytest.raises(trader.TradeError, match="nothing was changed"):
            reopen(t)
    assert accounts.load()["accounts"]["a1"]["state"] == ("active" if undone else "ended")


@pytest.mark.parametrize("acct, undone", [({"status": "active"}, True), ({"active": True}, True), ({}, False)])
def test_a_fortell_key_without_progress_is_not_locked_out(t, monkeypatch, acct, undone):
    """An older key that has no /progress can have its account marked ended by the account block, so
    that block, read now, can take it back."""
    read(t, 1000)
    end_wrongly(t)
    ad = _fortell_live(monkeypatch, acct, 404)
    ad._progress_memo, ad._progress_at = None, 0.0
    monkeypatch.setattr(t, "adapter", lambda name: ad)
    if undone:
        reopen(t)
    else:
        with pytest.raises(trader.TradeError, match="did not say"):
            reopen(t)
    assert accounts.load()["accounts"]["a1"]["state"] == ("active" if undone else "ended")


# ---------------------------------------------------------------- a choice is for the account you were shown

def _snap(t):
    return (accounts.load(), t.positions(), t.connections(), state.read_json("deployments.json", []),
            state.read_json("day_equity.json", {}))


def _rise():
    def run(d):
        accounts._hold_balance(d, "demo", d["accounts"]["a1"], 100.0, 150.0, 2000)
    accounts.edit(run)


@pytest.mark.parametrize("shown", [None, "", "a2", 7])
def test_a_start_for_another_account_than_the_one_there_now_changes_nothing(t, shown):
    """The window showed Account 2; before you pressed Start the venue moved to Account 3."""
    deploy()
    change(t)
    read(t, 2000, "EV-THIRD")
    read(t, 2060, "EV-THIRD")
    assert accounts.current("demo") == "a3"
    _two_unsure(t)
    before, sent = _snap(t), list(fake.BOOK["orders"])
    with pytest.raises(ValueError, match="nothing was changed"):
        start(t, 40.0, [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "auto"}], account=shown)
    assert _snap(t) == before and fake.BOOK["orders"] == sent and accounts.floor_for("demo") is None


@pytest.mark.parametrize("shown", [None, "a2"])
def test_an_undo_for_another_account_changes_nothing(t, shown):
    read(t, 1000)
    end_wrongly(t)
    before = _snap(t)
    with pytest.raises(ValueError, match="nothing was changed"):
        reopen(t, account=shown)
    assert _snap(t) == before


def test_a_balance_answer_for_another_account_changes_nothing(t):
    read(t, 1000)
    _rise()
    before = _snap(t)
    for shown in (None, "a2"):
        with pytest.raises(ValueError, match="nothing was changed"):
            t.keep_counting_account("demo", account=shown)
        with pytest.raises(ValueError, match="nothing was changed"):
            start(t, None, [], account=shown)          # "Count from the new balance"
    assert _snap(t) == before
    t.keep_counting_account("demo", account="a1")
    assert accounts.entry_block("demo") is None


@pytest.mark.parametrize("path", ["start", "reopen", "keep"])
@pytest.mark.parametrize("body, says", [({}, "did not say which account"), ({"account": "a9"}, "another account")])
def test_the_pages_doors_need_the_account_that_was_shown(t, path, body, says):
    if path == "start":
        change(t)
    else:
        read(t, 1000)
        end_wrongly(t) if path == "reopen" else _rise()
    before = _snap(t)
    srv, port = _serve(t)
    try:
        code, got = _call(port, f"/api/accounts/{path}", {"connection": "demo", "floor_usd": 40, "choices": [], **body},
                          {"Sec-Fetch-Site": "same-origin"})
    finally:
        srv.shutdown()
    assert code == 400 and says in got["error"] and "nothing was changed" in got["error"]
    assert _snap(t) == before


def test_a_start_needs_the_venue_to_say_which_account_it_is(t):
    change(t)
    fake.BOOK["identity"] = ident(None)
    before = _snap(t)
    with pytest.raises(trader.TradeError, match="did not say which account"):
        start(t, 40.0, [])
    assert _snap(t) == before


# ---------------------------------------------------------------- deployments.json has one lock for every process

def _depth():
    return (getattr(state._exclusive_depth, "keys", None) or {}).get(str(state.home() / versions.LOCK), 0)


def test_switching_off_loses_nothing_another_process_writes(t):
    """The command line adds a strategy at the same moment: it holds versions.edit_lock between its
    read and its save, so the switch-off has to wait for it, and both changes are kept."""
    deploy()
    child = subprocess.Popen([sys.executable, "-c", (
        "import sys, time\n"
        "from dashboard import deployments, versions\n"
        "with versions.edit_lock():\n"
        "    items = deployments.load()\n"
        "    print('read', flush=True); time.sleep(1.0)\n"
        "    items.append({'strategy': 'box-fade', 'symbol': 'ZEPHUSDT', 'mode': 'paper', 'venue': None, 'account': None, 'since': 1})\n"
        "    deployments._save(items)\n")], stdout=subprocess.PIPE, text=True,
        cwd=str(Path(__file__).resolve().parents[1]), env={**os.environ})
    try:
        assert child.stdout.readline().strip() == "read"
        assert t._switch_off_for_account("demo") == 1
    finally:
        assert child.wait(20) == 0
    rows = {(d["strategy"], d["mode"]): d.get("approval") for d in deployments.load()}
    assert rows == {("sample-trend", "paper"): None, ("sample-trend", "live"): "off", ("box-fade", "paper"): None}


class _WatchedLock:
    """The trader's lock, noting any thread that takes it while it holds the deployments lock: a
    close takes them the other way round, so that would be a deadlock."""
    def __init__(self, lock):
        self.lock, self.wrong, self.deep = lock, [], 0

    def __enter__(self):
        if _depth() and not self.deep:
            self.wrong.append("trader lock taken inside the deployments lock")
        self.lock.acquire()
        self.deep += 1

    def __exit__(self, *a):
        self.deep -= 1
        self.lock.release()


def test_every_save_holds_the_lock_and_never_the_other_way_round(t, monkeypatch, strategy_factory):
    strategy_factory("sample-trend")
    deploy()
    held, save = [], deployments._save
    monkeypatch.setattr(deployments, "_save", lambda items: (held.append(_depth()), save(items))[1])
    t.lock = watched = _WatchedLock(t.lock)
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    end_wrongly(t)                                         # switched off by the end
    items = state.read_json("deployments.json", [])
    items[1]["approval"] = "auto"
    state.write_json("deployments.json", items)
    reopen(t)                                              # and by the undo
    fake.BOOK["positions"].clear()
    items[1]["approval"] = "ask"
    state.write_json("deployments.json", items)
    read(t, 5000, "EV-NEXT-2B")
    read(t, 5060, "EV-NEXT-2B")                            # and by the change
    start(t, 40.0, [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "ask"}])
    t.kill(True)
    assert len(held) >= 4 and all(held), held
    assert watched.wrong == []


def test_what_is_offered_back_is_what_was_switched_off(t, monkeypatch):
    """A strategy the command line sets to trade between the offer and the switch-off would be
    switched off and never offered: both are one step under the lock."""
    deploy()
    read(t, 1000)
    seen, offer = [], trader.Trader._offer_for
    monkeypatch.setattr(trader.Trader, "_offer_for", lambda self, c: (seen.append(_depth()), offer(self, c))[1])
    change(t, at=2000)
    assert seen and all(seen)


def test_a_strategy_set_to_trade_while_you_decide_stays_off_after_the_start(t):
    """The window shows every strategy as Off unless you choose. One an agent set to trade during
    the hold must not start trading on the new account with your Start."""
    deploy()
    change(t)
    items = state.read_json("deployments.json", [])
    items[1]["approval"] = "auto"
    state.write_json("deployments.json", items)
    start(t, 40.0, [])
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["off"]


def test_answering_a_balance_question_switches_nothing_off(t):
    deploy()
    read(t, 1000)
    _rise()
    start(t, None, [])
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["auto"]


def test_a_change_still_being_sorted_never_switches_off_what_you_started(t, monkeypatch, strategy_factory):
    """The venue could not be read for an old position, so the change is worked on again each round.
    You start meanwhile and choose a strategy: a later round must leave it, and its waiting
    approval, alone."""
    strategy_factory("sample-trend")
    deploy()
    now = time.time()
    read(t, now - 300)
    state.write_json("positions.json", {"demo:ETHUSDT": _ours(t, "a1", symbol="ETHUSDT")})
    good = fake.FakeAccountsAdapter.position
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", lambda self, s: (_ for _ in ()).throw(RuntimeError("down")))
    read(t, now - 200, "EV-NEXT-2B")
    read(t, now - 100, "EV-NEXT-2B")
    assert [c["kind"] for c in accounts.pending()] == ["changed"]
    start(t, 40.0, [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "ask"}])
    a = t.handle_signal(sig(), {"connection": "demo", "mode": "ask"}, RISK)
    assert a.get("status") == "pending", a
    t.apply_account_changes()
    monkeypatch.setattr(fake.FakeAccountsAdapter, "position", good)
    t.apply_account_changes()
    assert accounts.pending() == []
    assert [d["approval"] for d in deployments.load() if d["mode"] == "live"] == ["ask"]
    assert [x["id"] for x in t.approvals()] == [a["id"]]


def test_switching_off_for_an_account_holds_the_lock_every_writer_of_deployments_holds(t, monkeypatch):
    """``versions.edit_lock`` is held across processes by every writer of deployments.json, so a
    switch from the command line at the same moment cannot undo the off (or be undone by it)."""
    deploy()
    held, save = [], deployments._save

    def spy(items):
        depth = getattr(state._exclusive_depth, "keys", None) or {}
        held.append(depth.get(str(state.home() / versions.LOCK), 0))
        save(items)

    monkeypatch.setattr(deployments, "_save", spy)
    assert t._switch_off_for_account("demo") == 1
    assert held == [1]


# ---------------------------------------------------------------- the loss floor and a new account

def _floor_reads(t, n=2, conn="demo"):
    """``n`` floor checks in a row, far enough apart to count as reads of their own."""
    now = time.time()
    for i in range(n):
        t._check_floor(conn, now + 20 * i)


def _latched(t, equity=50.0):
    """Account 1 (from 100) reached the shared floor of 40."""
    state.set_limit("max_total_loss_usd", 40.0)
    read(t, 1000)
    fake.BOOK["balance"] = equity
    _floor_reads(t)
    assert t.floor_latches()["demo"]["floor"] == 40.0


def test_a_start_clears_the_floor_the_old_account_reached(t):
    _latched(t)
    change(t, at=2000, equity=500.0)
    assert t.floor_latches().get("demo"), "a change alone clears nothing: that is your step"
    start(t, 30.0, [])
    assert not t.floor_latches() and len(events("floor_released")) == 1
    assert t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)["event"] == "opened"


def test_finishing_a_start_never_clears_a_floor_the_new_account_reached(t, monkeypatch):
    """The app stopped right after the start; the new account reaches a floor before the start is
    finished, or a second time through. That one stays."""
    state.set_limit("max_total_loss_usd", 40.0)
    change(t, equity=500.0)
    with monkeypatch.context() as m:
        m.setattr(trader.Trader, "_finish_start", lambda self, ch: (_ for _ in ()).throw(OSError("disk full")))
        with pytest.raises(OSError):
            start(t, 30.0, [])
    latch = {"at": int(time.time()), "floor": 30.0, "baseline": 500.0, "equity": 460.0, "loss": 40.0, "account": "a2"}
    state.write_json(trader.FLOOR_LATCH, {"demo": latch})
    trader.Trader(state.load_config()).reconcile()
    assert accounts.pending() == [] and t.floor_latches()["demo"] == latch


@pytest.mark.parametrize("age, kept", [(-3600, False), (3600, True)])
def test_a_floor_reached_before_latches_named_their_account_goes_by_its_time(t, age, kept):
    state.set_limit("max_total_loss_usd", 40.0)
    change(t, equity=500.0)
    state.write_json(trader.FLOOR_LATCH, {"demo": {"at": int(time.time()) + age, "floor": 40.0, "loss": 50.0}})
    start(t, 30.0, [])
    assert bool(t.floor_latches()) is kept


def test_counting_from_a_new_balance_leaves_a_reached_floor_to_re_measure(t):
    """Money came in after the floor was reached. Where the loss is counted from is one answer;
    trading again on the same account is another, and has its own button."""
    _latched(t)
    _rise()
    start(t, None, [])
    assert t.floor_latches().get("demo")
    t.rebaseline("demo")
    assert not t.floor_latches()


def test_the_accounts_own_tighter_floor_closes_its_positions(t):
    state.set_limit("max_total_loss_usd", 400.0)
    change(t, equity=500.0)
    start(t, 30.0, [])
    assert t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)["event"] == "opened"
    fake.BOOK["balance"] = 471.0                          # down 29: neither floor
    _floor_reads(t)
    assert t.positions() and not t.floor_latches()
    fake.BOOK["balance"] = 469.0                          # down 31: past its own 30
    _floor_reads(t)
    latch = t.floor_latches()["demo"]
    assert latch["floor"] == 30.0 and latch["account"] == "a2"
    assert not t.positions() and "BTCUSDT" not in fake.BOOK["positions"]


def test_the_shared_floor_counts_when_it_is_the_tighter_one(t):
    state.set_limit("max_total_loss_usd", 20.0)
    change(t, equity=500.0)
    start(t, 30.0, [])
    fake.BOOK["balance"] = 479.0
    _floor_reads(t)
    assert t.floor_latches()["demo"]["floor"] == 20.0


def test_raising_the_shared_floor_never_frees_an_account_stopped_at_its_own(t):
    from dashboard import dashboard as dash
    state.set_limit("max_total_loss_usd", 400.0)
    change(t, equity=500.0)
    start(t, 30.0, [])
    fake.BOOK["balance"] = 460.0
    _floor_reads(t)
    state.set_limit("max_total_loss_usd", 450.0)
    dash.release_raised_floor(450.0, cfg=state.load_config())
    assert t.floor_latches().get("demo"), "its own floor of 30 is still reached"
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    text = " ".join(ev["reasons"])
    assert ev["event"] == "rejected" and "re-measure" in text and "raise the floor" not in text


@pytest.mark.parametrize("seen", ["not yet", "once", "held"])
def test_a_smaller_new_account_is_never_read_as_a_loss_of_the_old_one(t, seen):
    """Account 1 started at 100. A new account of 50 appears on the same keys: not a loss of 50,
    whether the change is not noticed yet, seen once, or waiting for your start."""
    state.set_limit("max_total_loss_usd", 40.0)
    read(t, 1000)
    _ours(t, "a1")
    fake.BOOK["positions"]["BTCUSDT"] = {"side": "long", "qty": 0.001, "entry": 60_000.0}
    fake.BOOK["balance"] = 50.0
    for at in {"not yet": [], "once": [1060], "held": [1060, 1120]}[seen]:
        read(t, at, "EV-NEXT-2B", equity=50.0)
    fake.BOOK["identity"] = ident("EV-NEXT-2B")
    _floor_reads(t, 3)
    assert not t.floor_latches() and not events("floor_reached")
    assert "BTCUSDT" in fake.BOOK["positions"] and t.positions()


def test_the_floor_still_closes_when_the_venue_names_no_account(t):
    """No id, or an id read that fails, says nothing about the account: the floor stays on guard."""
    state.set_limit("max_total_loss_usd", 40.0)
    read(t, 1000)
    fake.BOOK["identity"] = RuntimeError("down")
    fake.BOOK["balance"] = 55.0
    _floor_reads(t)
    assert t.floor_latches().get("demo")


def test_an_account_waiting_for_your_start_shows_no_loss(t):
    state.set_limit("max_total_loss_usd", 40.0)
    change(t, equity=50.0)
    f = t.floors()["demo"]
    assert f["account_loss"] is None and "not started" in f["account_loss_error"]
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert not any("re-measure" in r for r in ev["reasons"]), "one reason: it waits for your start"


def test_a_start_measures_the_amount_and_its_currency_together(t, monkeypatch):
    """An account that holds several currencies is read in the one its start was measured in. The
    old account's currency must not be used for the new one."""
    def balance(self, symbol):
        cur = self.connection.get("baseline_currency")
        if cur != fake.BOOK["currency"]:
            raise RuntimeError(f"no {cur} on this account")
        return fake.BOOK["balance"]
    fake.BOOK["currency"] = "USDT"
    monkeypatch.setattr(fake.FakeAccountsAdapter, "BALANCE_NEEDS_CURRENCY", True)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "balance", balance)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "check",
                        lambda self: {"ok": True, "balance": fake.BOOK["balance"], "currency": fake.BOOK["currency"]})
    change(t, equity=500.0)
    fake.BOOK["currency"] = "USDC"
    start(t, 30.0, [])
    c = t.connections()["demo"]
    assert (c["baseline_equity"], c["baseline_currency"]) == (500.0, "USDC")
    assert t.account_state("demo")["account_loss"] == 0.0


def test_a_start_with_no_currency_named_clears_the_old_one(t, monkeypatch):
    change(t, equity=500.0)
    assert t.connections()["demo"]["baseline_currency"] == "USDT"
    monkeypatch.setattr(fake.FakeAccountsAdapter, "check", lambda self: {"ok": True, "balance": 500.0})
    start(t, 30.0, [])
    assert "baseline_currency" not in t.connections()["demo"]


def test_an_account_first_seen_on_an_empty_connection_has_no_start_of_zero(t):
    """Connected while empty: its result must not read as a profit of the whole deposit."""
    conns = t.connections()
    conns["demo"]["baseline_equity"] = 0.0
    state.write_json("connections.json", conns)
    fake.BOOK["balance"] = 100.0
    read(t, 1000)
    assert accounts.load()["accounts"]["a1"]["start_equity"] == 100.0


# ---------------------------------------------------------------- the stop on new trades and an account change

def test_a_start_leaves_the_stop_on_new_trades_on(t, strategy_factory):
    strategy_factory("sample-trend")
    deploy()
    change(t)
    t.set_stop_entries(True)
    start(t, 40.0, [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "auto"}])
    assert t.stop_entries_state()["on"]
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] in ("rejected", "skipped") and not t.positions()


def test_allowing_new_trades_again_never_opens_on_an_account_that_waits(t):
    change(t)
    t.set_stop_entries(True)
    t.set_stop_entries(False, source="dashboard")
    ev = t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    assert ev["event"] == "rejected" and any("Account 2 started" in r for r in ev["reasons"])


# ---------------------------------------------------------------- what reads the closed trades

def test_a_close_keeps_its_account_and_its_fee_note(t):
    read(t, 1000)
    t.handle_signal(sig(), {"connection": "demo", "mode": "auto"}, RISK)
    fake.BOOK["exit_fills"]["BTCUSDT"] = {"price": 60_500.0, "qty": 0.001, "fee": 0.02}
    ev = t.handle_signal(sig("flat"), {"connection": "demo", "mode": "auto"}, RISK)
    row = [r for r in events("closed")][-1]
    assert ev["event"] == "closed" and row["account"] == "a1" and row["pnl_fees"] in ("all", "exit", "none")


def test_switching_off_for_an_account_change_is_on_record(t):
    """Live vs backtest reads the journal for when a strategy was off. Unsaid, every signal while the
    account waited for you would count as a trade live missed."""
    from dashboard import live_check
    deploy()
    change(t)
    log = [json.loads(x) for x in (state.home() / "journal.jsonl").read_text().splitlines()]
    off = live_check._off_intervals(log, journal(), "sample-trend", "BTCUSDT", "demo")
    assert len(off) == 1 and off[0][1] is None


def test_a_trade_that_went_with_the_old_account_counts_nowhere_as_a_result(t):
    from dashboard import floor_odds, losing_streak
    deploy()
    now = time.time()
    read(t, now - 100)
    _ours(t, "a1", strategy="sample-trend")
    read(t, now - 60, "EV-NEXT-2B")
    read(t, now - 10, "EV-NEXT-2B")
    assert [r["pnl"] for r in events("closed")] == [None]
    assert floor_odds.live_r_multiples(journal(), {"sample-trend"}) == []
    rep = losing_streak.for_strategy("sample-trend", None, state.load_config(), include_paper=False)
    assert not rep.get("current_run")


def test_a_re_measure_after_a_cut_off_start_stands(t, monkeypatch):
    change(t, equity=500.0)
    with monkeypatch.context() as m:
        m.setattr(trader.Trader, "_finish_start", lambda self, ch: (_ for _ in ()).throw(OSError("disk full")))
        with pytest.raises(OSError):
            start(t, 30.0, [])
    accounts.edit(lambda d: d["changes"][-1].update(at=int(time.time()) - 60))
    fake.BOOK["balance"] = 450.0
    t.rebaseline("demo")
    t.apply_account_changes()
    assert accounts.pending() == [] and t.connections()["demo"]["baseline_equity"] == 450.0


def test_an_entry_waiting_to_be_tried_again_never_reaches_the_next_account(t, strategy_factory):
    """It failed on Account 1 and waits for its next try. You start Account 2 with the same strategy
    meanwhile: the old signal was not sized or approved for that one."""
    from dashboard import entry_retry
    strategy_factory("sample-trend")
    deploy()
    now = time.time()
    read(t, now - 900)
    s = sig()
    entry_retry.begin(s, "demo", RISK)
    assert entry_retry.update(entry_retry.record_id(s, "demo"), state="waiting", next_at=now, tries=1, why="rate limit")
    read(t, now - 300, "EV-NEXT-2B")
    read(t, now - 200, "EV-NEXT-2B")
    start(t, 40.0, [{"strategy": "sample-trend", "symbol": "BTCUSDT", "approval": "auto"}])
    sent = list(fake.BOOK["orders"])
    t.run_entry_retries(now + 1, background=False)
    assert [r["step"] for r in events("entry_retry")] == ["gave_up"] and fake.BOOK["orders"] == sent
