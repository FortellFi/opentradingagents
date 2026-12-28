"""An entry the venue did not take: tried again, asked, or ended (dashboard/entry_retry.py), on the
real engine with the fake exchange. Made-up names only, no network."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
from pathlib import Path

import pytest

from dashboard import accounts, adapters, deployments, entry_retry, signals, state, trader
from dashboard.adapters import fake

ROOT = Path(__file__).resolve().parents[1]
RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
H1, H4, CONN = 3_600_000, 4 * 3_600_000, "demo-exchange"
AUTO, ASK = {"connection": CONN, "mode": "auto"}, {"connection": CONN, "mode": "ask"}
KEY = f"{CONN}:ZEPH"


def deploy(approval="auto", symbol="ZEPH", **k):
    rows = [d for d in deployments.load() if d["symbol"] != symbol]
    rows.append({"strategy": "sample-trend", "symbol": symbol, "mode": "live", "venue": CONN,
                 "approval": approval, **k})
    state.write_json("deployments.json", rows)


def sig(symbol="ZEPH", age_s=0.0, tf=H4, bar=None, action="long"):
    """A signal whose candle closed ``age_s`` seconds ago."""
    price, stop, target = (100.0, 95.0, 120.0) if symbol == "ZEPH" else (50.0, 47.0, 60.0)
    bar = bar if bar is not None else int((time.time() - age_s) * 1000) - tf
    return signals.make("sample-trend", "0.1.0", symbol, tf, {H4: "4h", H1: "1h"}[tf], bar, action, price, stop,
                        target, "t")


def new_trader():
    return trader.Trader(state.load_config())


@pytest.fixture
def t():
    fake.reset(balance=10_000, prices={"ZEPH": 100.0, "NODE": 50.0})
    tr = new_trader()
    tr.add_connection(CONN, {"kind": "fake", "testnet": True}, {"api_key": "k", "secret": "s"})
    deploy()
    return tr


def rows(name=None):
    r = [json.loads(x) for x in (state.home() / "trades.jsonl").read_text().splitlines() if x.strip()]
    return [x for x in r if name is None or x["event"] == name]


def steps():
    return [r["step"] for r in rows("entry_retry")]


def offline(*a, **k):
    """The venue cannot be reached: raised by a price read, so nothing was sent."""
    e = adapters.AdapterError("demo-exchange: connection refused")
    e.__cause__ = ConnectionRefusedError()
    raise e


def not_allowed(*a, **k):
    raise adapters.AdapterError("demo-exchange: the key has no trade permission")


def fail_reads(mp, how=offline, n=1):
    """The first ``n`` price reads fail; returns the count of reads."""
    real, c = fake.FakeAdapter.price, [0]

    def price(ad, s):
        c[0] += 1
        return how() if c[0] <= n else real(ad, s)
    mp.setattr(fake.FakeAdapter, "price", price)
    return c


def count_opens(mp):
    real, c = fake.FakeAdapter.open, []
    mp.setattr(fake.FakeAdapter, "open", lambda ad, *a, **k: (c.append(a), real(ad, *a, **k))[1])
    return c


def due(tr, after=1000):
    return tr.run_entry_retries(now=time.time() + after, background=False)


def rec(s):
    return entry_retry.get(entry_retry.record_id(s, CONN))


def edit_record(s, **fields):
    d = state.read_json(entry_retry.FILE, {})
    d["tries"][entry_retry.record_id(s, CONN)].update(fields)
    state.write_json(entry_retry.FILE, d)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


# ------------------------------------------------------------------ the rule

def name_of(x):   # pytest's own guess reads attributes that an HTTPError on Python 3.9 raises on
    return x if isinstance(x, str) else type(x).__name__


def caused(by, text="x"):
    e = adapters.AdapterError(text)
    e.__cause__ = by
    return e


@pytest.mark.parametrize("by,want", [
    (ConnectionRefusedError(), "retry"), (socket.gaierror(), "retry"), (TimeoutError(), "retry"),
    (OSError(51 if sys.platform == "darwin" else 101, "Network is unreachable"), "retry"),
    (urllib.error.URLError(ConnectionRefusedError()), "retry"),
    (urllib.error.HTTPError("u", 503, "busy", {}, None), "retry"),
    (urllib.error.HTTPError("u", 429, "slow down", {}, None), "retry"),
    (urllib.error.HTTPError("u", 403, "no", {}, None), "ask"), (None, "ask"), (KeyError("x"), "ask"),
], ids=name_of)
def test_what_is_tried_again_and_what_is_asked(by, want):
    assert entry_retry.classify(caused(by), nothing_sent=True) == want
    assert entry_retry.classify(caused(by), nothing_sent=False) == "unsure"


def test_the_cut_off_is_a_share_of_the_candle():
    s = sig()
    at = entry_retry.signal_time(s)
    assert entry_retry.next_try(s, 1, at, 0.1) == pytest.approx(at + 60)
    assert entry_retry.next_try(s, 3, at + 700, 0.1) == pytest.approx(at + 1180)   # inside 24 minutes
    assert entry_retry.next_try(s, 3, at + 1000, 0.1) is None
    assert entry_retry.next_try(s, 4, at, 0.1) is None        # no tries left
    assert entry_retry.next_try(s, 1, at, 0.0) is None        # 0 switches retries off


# ------------------------------------------------------------------ tried again

@pytest.mark.parametrize("which", [1, 2])
def test_a_passing_fault_is_tried_again_and_opens_once(t, monkeypatch, which):
    """At the first or the second price read: both come before the order goes out."""
    real, n = fake.FakeAdapter.price, [0]

    def price(ad, s):
        n[0] += 1
        return offline() if n[0] == which else real(ad, s)
    monkeypatch.setattr(fake.FakeAdapter, "price", price)
    sent, s = count_opens(monkeypatch), sig()
    ev = t.handle_signal(s, AUTO, RISK)
    assert ev["event"] == "failed" and ev["next_step"] == "retry" and not sent
    assert rec(s)["state"] == "waiting" and rows("entry_retry")[-1]["retry_at"] == pytest.approx(time.time() + 60, abs=5)
    assert due(t, after=0) == 0                                # not yet
    assert due(t) == 1 and len(sent) == 1 and KEY in t.positions()
    assert steps() == ["scheduled", "trying"] and rec(s)["state"] == "done" and due(t, 10_000) == 0


def test_a_status_read_shows_where_each_signal_stands(t, monkeypatch):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    (r,) = json.loads(json.dumps(t.summary()["entry_tries"]))
    assert (r["signal"], r["connection"], r["state"], r["tries"], r["of"]) == (s["id"], CONN, "waiting", 1, 4)
    assert r["next_at"] > time.time() and "connection refused" in r["why"]


def test_a_retry_is_never_larger_and_chases_less(t, monkeypatch):
    fail_reads(monkeypatch, n=0)
    s = sig()
    entry_retry.begin(s, CONN, RISK)
    edit_record(s, state="waiting", next_at=0, tries=1, cap_qty=0.5)
    fake.BOOK["prices"]["ZEPH"] = 98.0
    due(t)
    assert t.positions()[KEY]["qty"] == 0.5
    n = sig("NODE")
    deploy(symbol="NODE")
    entry_retry.begin(n, CONN, RISK)
    edit_record(n, state="waiting", next_at=0, tries=1)
    fake.BOOK["prices"]["NODE"] = 51.0                         # a third of the stop distance
    due(t)
    assert "chasing" in rows("skipped")[-1]["reason"] and "NODE" not in fake.BOOK["positions"]


def no_fill_once(mp, then):
    """The first order gets no fill, and ``then`` happens before the next one."""
    real, sent = fake.FakeAdapter.open, []

    def open_(ad, *a, **k):
        sent.append(a)
        if len(sent) == 1:
            then()
            raise adapters.NoFillError("nothing filled within the allowed slippage")
        return real(ad, *a, **k)
    mp.setattr(fake.FakeAdapter, "open", open_)
    return sent


@pytest.mark.parametrize("retry,price,opens", [
    (True, 102.5, False), (True, 101.0, True), (False, 102.5, True), (False, 105.5, False)])
def test_after_a_missed_fill_a_retry_keeps_its_tighter_chase_limit(t, monkeypatch, retry, price, opens):
    """The stop is 5 away: a retry may chase 1.25, a first try its usual 5."""
    if retry:
        fail_reads(monkeypatch)
        t.handle_signal(sig(), AUTO, RISK)
    sent = no_fill_once(monkeypatch, lambda: fake.BOOK["prices"].update(ZEPH=price))
    due(t) if retry else t.handle_signal(sig(), AUTO, RISK)
    assert len(rows("nofill")) == 1 and len(sent) == (2 if opens else 1) and (KEY in t.positions()) is opens
    if not opens:
        assert "chasing" in rows("skipped")[-1]["reason"]


def test_a_switch_off_after_a_missed_fill_stops_the_retry(t, monkeypatch):
    fail_reads(monkeypatch)
    t.handle_signal(sig(), AUTO, RISK)
    sent = no_fill_once(monkeypatch, lambda: deploy("off"))
    due(t)
    assert len(sent) == 1 and "switched off" in rows("rejected")[-1]["reasons"][0] and not t.positions()


def test_an_approval_after_a_failed_try_has_the_usual_chase_limit(t, monkeypatch):
    """The card and the approval agree: the user decides on the price shown."""
    fail_reads(monkeypatch, not_allowed)
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["prices"]["ZEPH"] = 102.5
    (a,) = t.approvals()
    assert t.approval_quote(a)["invalid"] is None and t.decide(a["id"], True)["event"] == "opened"


def test_tries_used_up_are_asked(t, monkeypatch):
    s = sig()
    with monkeypatch.context() as m:
        fail_reads(m, n=99)
        t.handle_signal(s, AUTO, RISK)
        for _ in range(2):
            assert due(t) == 1
    real, n = fake.FakeAdapter.price, [0]

    def once(ad, sym):
        n[0] += 1
        return offline() if n[0] == 1 else real(ad, sym)
    monkeypatch.setattr(fake.FakeAdapter, "price", once)       # the last try fails, then the venue is back
    due(t)
    (a,) = t.approvals()
    assert "Tried 4 times" in a["asked_because"] and not t.positions() and rec(s)["outcome"] == "asked"
    assert t.decide(a["id"], True)["event"] == "opened"


def test_too_late_to_try_again_is_asked(t, monkeypatch):
    fail_reads(monkeypatch)
    t.handle_signal(sig(tf=H1, age_s=330), AUTO, RISK)         # 1h: the cut-off is 6 minutes
    assert len(t.approvals()) == 1 and due(t) == 0


def test_a_computer_that_slept_past_the_cut_off_asks(t, monkeypatch):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    d = rec(s)["signal"]
    edit_record(s, signal=dict(d, bar_ts=d["bar_ts"] - H4 // 2, expires_at=d["expires_at"] - 7200))
    due(t)
    assert not t.positions() and "connection refused" in t.approvals()[0]["asked_because"]


def test_an_approval_that_could_not_be_priced_is_asked_later(t, monkeypatch):
    deploy("ask")
    fail_reads(monkeypatch)
    t.handle_signal(sig(), ASK, RISK)
    assert t.approvals() == []
    due(t)
    assert len(t.approvals()) == 1 and not t.positions()


# ------------------------------------------------------------------ asked, or ended

def test_a_fault_for_a_person_is_asked_with_the_reason(t, monkeypatch):
    fail_reads(monkeypatch, not_allowed)
    ev = t.handle_signal(sig(), AUTO, RISK)
    (a,) = t.approvals()
    assert ev["next_step"] == "ask" and a["managed"] and "no trade permission" in a["asked_because"]
    assert rows("approval_requested")[-1]["asked_because"] == a["asked_because"] and due(t) == 0


def test_a_failed_send_that_proves_nothing_is_never_sent_again_or_asked(t, monkeypatch):
    sent = []
    monkeypatch.setattr(fake.FakeAdapter, "open", lambda ad, *a, **k: (sent.append(1), offline()))
    s = sig()
    ev = t.handle_signal(s, AUTO, RISK)
    assert ev["next_step"] == "unsure" and "Check the venue" in ev["message"]
    assert t.approvals() == [] and due(t, 5000) == 0
    assert new_trader().handle_signal(s, AUTO, RISK) is None and len(sent) == 1


def test_a_refusal_by_a_limit_stays_a_refusal(t):
    state.set_limit("max_risk_per_trade_usd", 0.0)
    s = sig()
    assert t.handle_signal(s, AUTO, RISK)["event"] == "rejected"
    assert rec(s)["state"] == "done" and due(t, 5000) == 0 and t.approvals() == []


def test_a_late_fill_that_shows_before_the_retry_stops_it(t, monkeypatch):
    fail_reads(monkeypatch)
    sent = count_opens(monkeypatch)
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"]["ZEPH"] = {"side": "long", "qty": 1.0, "entry": 100.0}
    due(t)
    assert not sent and "did not record" in rows("rejected")[-1]["reasons"][0]


def test_a_late_fill_that_shows_before_an_approval_stops_it(t, monkeypatch):
    fail_reads(monkeypatch, not_allowed)
    sent = count_opens(monkeypatch)
    t.handle_signal(sig(), AUTO, RISK)
    fake.BOOK["positions"]["ZEPH"] = {"side": "long", "qty": 1.0, "entry": 100.0}
    assert t.decide(t.approvals()[0]["id"], True)["event"] == "rejected" and not sent


# ------------------------------------------------------------------ what ends a retry

@pytest.mark.parametrize("what,word", [
    ("kill", "kill switch is on"), ("kill_on_off", "used since the first try"), ("off", "switched off"),
    ("off_on", "changed since the first try"), ("removed", "removed from this connection"),
    ("position", "a position is open"),
])
def test_a_change_during_the_wait_ends_it_for_good(t, monkeypatch, what, word):
    fail_reads(monkeypatch)
    sent, s = count_opens(monkeypatch), sig()
    t.handle_signal(s, AUTO, RISK)
    if what.startswith("kill"):
        t.kill(True)
        if what == "kill_on_off":
            t.kill(False, source="dashboard")
    elif what.startswith("off"):
        deployments.stop_live("sample-trend", "ZEPH", venue=CONN)
        if what == "off_on":
            row = deployments.load()[0]
            state.write_json("deployments.json", [dict(row, approval="auto")])
    elif what == "removed":
        state.write_json("deployments.json", [])
    else:
        state.write_json("positions.json", {KEY: {
            "connection": CONN, "strategy": "sample-trend", "symbol": "ZEPH", "side": "short", "qty": 1.0,
            "entry": 100.0, "stop": 105.0, "target": None, "order_id": "x", "opened_at": int(time.time())}})
    due(t)
    assert steps()[-1] == "gave_up" and word in rows("entry_retry")[-1]["reason"]
    assert not sent and not rows("closed") and rec(s)["state"] == "done"      # never a close or a flip
    assert due(t, 5000) == 0 and t.approvals() == []


@pytest.mark.parametrize("what", ["kill", "off", "removed"])
def test_a_switch_just_before_the_send_stops_the_retry(t, monkeypatch, what):
    fail_reads(monkeypatch)
    sent = count_opens(monkeypatch)
    t.handle_signal(sig(), AUTO, RISK)
    real, n = trader.Trader._size, [0]

    def size(self, *a, **k):
        n[0] += 1
        if n[0] == 2:                                          # the fresh sizing just before the send
            if what == "kill":
                state.write_json("kill.json", {"on": True, "at": int(time.time())})
            elif what == "off":
                deploy("off")
            else:
                state.write_json("deployments.json", [])
        return real(self, *a, **k)
    monkeypatch.setattr(trader.Trader, "_size", size)
    due(t)
    assert n[0] == 2 and not sent


def test_kill_on_and_off_while_a_try_is_out(t, monkeypatch):
    def price(ad, s):
        t.kill(True)
        t.kill(False, source="dashboard")
        offline()
    monkeypatch.setattr(fake.FakeAdapter, "price", price)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    assert rec(s)["state"] == "done" and t.approvals() == [] and due(t, 5000) == 0


def test_a_paper_change_does_not_end_it(t, monkeypatch):
    fail_reads(monkeypatch)
    t.handle_signal(sig(), AUTO, RISK)
    state.write_json("deployments.json", deployments.load() + [
        {"strategy": "sample-trend", "symbol": "ZEPH", "mode": "paper", "venue": None, "since": int(time.time()) + 5}])
    due(t)
    assert KEY in t.positions()


def test_a_switch_of_mode_marks_the_trade_as_changed(t, monkeypatch):
    monkeypatch.setattr(deployments, "_cannot_trail", lambda *a, **k: None)
    monkeypatch.setattr(deployments, "_require_inputs", lambda *a, **k: None)
    deploy("auto", since=5)
    assert "changed_at" not in deployments.go_live("sample-trend", "ZEPH", CONN, approval="auto")
    assert deployments.go_live("sample-trend", "ZEPH", CONN, approval="ask")["changed_at"] >= int(time.time()) - 2


# ------------------------------------------------------------------ stop new trades, and the loss floor

def reach_floor(t):
    """The account lost more than the floor of 1000, on as many reads as the engine asks for."""
    fake.BOOK["balance"] = 8_500.0
    for i in range(1, 5):
        t._check_floor(CONN, time.time() + 100 * i)
    assert CONN in t.floor_latches()


@pytest.mark.parametrize("how,word", [
    ("stopped", "new trades are stopped"), ("stopped and allowed", "new trades were stopped since"),
    ("a stop that ended by itself", "new trades were stopped since"), ("unreadable", "new trades are stopped"),
    ("floor", "loss floor"), ("floor and released", "loss floor")])
def test_a_stop_between_two_tries_ends_the_retry_and_says_so(t, monkeypatch, how, word):
    fail_reads(monkeypatch)
    sent, s = count_opens(monkeypatch), sig()
    t.handle_signal(s, AUTO, RISK)
    if how == "unreadable":
        (state.home() / trader.STOP_ENTRIES).write_text("{")
    elif how == "a stop that ended by itself":
        at = int(time.time())
        state.write_json(trader.STOP_ENTRIES, {"on": True, "at": at, "until": at})
    elif how.startswith("stopped"):
        t.set_stop_entries(True)
        if how != "stopped":
            t.set_stop_entries(False, source="dashboard")
    else:
        reach_floor(t)
        fake.BOOK["balance"] = 10_000.0
        if how != "floor":
            assert t.release_floor(CONN, "raised")
    said = []
    t.publish = lambda e, p: said.append(p)
    due(t)
    assert not sent and rec(s)["state"] == "done" and t.approvals() == [] and due(t, 5000) == 0
    assert steps()[-1] == "gave_up" and word in rows("entry_retry")[-1]["reason"]
    assert said[-1]["step"] == "gave_up"                       # the page is told at once, not only the journal


@pytest.mark.parametrize("what", ["stop", "floor"])
def test_a_stop_after_the_last_limit_check_sends_nothing(t, monkeypatch, what):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    sent, real, n = count_opens(monkeypatch), trader.risk.check, [0]

    def check(*a, **k):
        out = real(*a, **k)
        n[0] += 1
        if n[0] == 2:
            t.set_stop_entries(True) if what == "stop" else state.write_json(
                trader.FLOOR_LATCH, {CONN: {"at": int(time.time()), "floor": 1000.0}})
        return out
    monkeypatch.setattr(trader.risk, "check", check)
    due(t)
    assert not sent and not t.positions() and rec(s)["state"] == "done" and due(t, 5000) == 0
    assert ("stopped" if what == "stop" else "loss floor") in rows("rejected")[-1]["reasons"][0]


def test_a_fault_while_new_trades_are_stopped_is_not_asked(t, monkeypatch):
    """Such a card could not be approved. The stop goes on while the try is out."""
    def price(ad, s):
        t.set_stop_entries(True)
        not_allowed()
    monkeypatch.setattr(fake.FakeAdapter, "price", price)
    t.handle_signal(sig(), AUTO, RISK)
    assert t.approvals() == [] and rows("entry_retry")[-1]["reason"] == "new trades are stopped"


# ------------------------------------------------------------------ the account behind the connection

def ident(vid="AC-ONE", st="active", **k):
    return {"id": vid, "state": st, "reason": None, "result": None, "started_at": None, "ends_at": None,
            "size_usd": 10_000.0, "currency": "USD", **k}


def seen(t, vid="AC-ONE", times=2, **k):
    """``times`` good reads of the venue that show the account ``vid``, far enough apart to count."""
    fake.BOOK["identity"] = ident(vid, **k)
    for _ in range(times):
        t.read_at = getattr(t, "read_at", time.time()) + 60
        accounts.observe(CONN, {**fake.BOOK["identity"], "as_of": t.read_at}, fake.BOOK["balance"], now=t.read_at,
                         quiet=not t.positions(), conn=t.connections()[CONN])
        t.apply_account_changes()


@pytest.fixture
def acct():
    """A venue that says which account the connection trades."""
    fake.reset(balance=10_000, prices={"ZEPH": 100.0, "NODE": 50.0})
    fake.BOOK["identity"] = ident()
    tr = new_trader()
    tr.add_connection(CONN, {"kind": "fake_accounts", "testnet": True}, {"api_key": "k", "secret": "s"})
    seen(tr)
    deploy()
    return tr


@pytest.mark.parametrize("answered", [False, True])
def test_a_balance_that_waited_for_the_user_ends_the_retry(acct, monkeypatch, answered):
    """A top-up leaves the strategies on, so the trade itself shows no change."""
    fail_reads(monkeypatch)
    sent, s = count_opens(monkeypatch), sig()
    acct.handle_signal(s, AUTO, RISK)
    fake.BOOK["balance"] = 20_000.0
    seen(acct)
    if answered:
        acct.keep_counting_account(CONN, account="a1")
    due(acct)
    assert not sent and rec(s)["state"] == "done" and steps()[-1] == "gave_up" and due(acct, 5000) == 0


def test_a_fault_while_the_account_waits_for_the_user_is_not_asked(acct, monkeypatch):
    fake.BOOK["balance"] = 20_000.0
    seen(acct)
    fail_reads(monkeypatch, not_allowed)
    acct.handle_signal(sig(), AUTO, RISK)                      # its card could not be approved
    assert acct.approvals() == [] and "choose how the loss is counted" in rows("entry_retry")[-1]["reason"]


def test_the_record_says_sending_only_after_the_account_check(acct, monkeypatch):
    """An app that stops while it asks the venue for the account has sent nothing: the next run may go on."""
    s, seen_as, real = sig(), [], fake.FakeAccountsAdapter.account_identity

    def identity(ad):
        r = rec(s)
        seen_as.append(r and r["state"])
        return real(ad)
    monkeypatch.setattr(fake.FakeAccountsAdapter, "account_identity", identity)
    assert acct.handle_signal(s, AUTO, RISK)["event"] == "opened" and seen_as[0] == "trying"


def test_a_record_of_the_version_before_still_counts(t, monkeypatch):
    """Word for word what the first version with retries wrote for an entry that opened."""
    s, sent = sig(), count_opens(monkeypatch)
    tid = f"{s['id']}:4h@{CONN}"
    state.write_json("entry_tries.json", {"lost_at": None, "tries": {tid: {
        "id": tid, "state": "done", "outcome": "opened", "pid": 1, "run": "1-x", "first_at": time.time() - 60,
        "updated_at": time.time() - 60, "tries": 0, "careful": False, "signal": s, "connection": CONN,
        "strategy_risk": RISK, "expires_at": s["expires_at"], "next_at": None}}})
    assert t.handle_signal(s, AUTO, RISK) is None and not sent and steps() == ["already_handled"]


# ------------------------------------------------------------------ versions and the switch-off rule

def test_a_retry_opens_with_the_locked_version_that_made_the_signal(t, monkeypatch):
    """The stop, the target, the risk and the version id are the signal's own, whatever the files say."""
    fail_reads(monkeypatch)
    deploy(fingerprint="v-one", locked_at=5, lock_origin="start")
    s = dict(sig(), fingerprint="v-one", any_version=False)
    t.handle_signal(s, AUTO, dict(RISK, risk_per_trade_pct=0.5))
    due(t)
    pos = t.positions()[KEY]
    assert (pos["fingerprint"], pos["stop"], pos["target"], pos["qty"]) == ("v-one", 95.0, 120.0, 10.0)


@pytest.mark.parametrize("back", [False, True])
def test_a_switch_to_another_version_ends_the_retry(t, monkeypatch, back):
    fail_reads(monkeypatch)
    sent = count_opens(monkeypatch)
    deploy(fingerprint="v-one")
    t.handle_signal(dict(sig(), fingerprint="v-one"), AUTO, RISK)
    deploy(fingerprint="v-one" if back else "v-two", locked_at=int(time.time()), lock_origin="switch")
    due(t)
    assert not sent and rows("entry_retry")[-1]["reason"] == (
        "its trade was changed since the first try" if back else "the strategy now runs another version")


def test_with_the_lock_off_a_retry_goes_on_after_an_edit(t, monkeypatch):
    fail_reads(monkeypatch)
    deploy(fingerprint="v-one")
    t.handle_signal(dict(sig(), fingerprint="v-two", any_version=True), AUTO, RISK)
    due(t)
    assert KEY in t.positions()


def test_locking_an_old_row_at_a_start_is_not_a_change(t, monkeypatch):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    deploy(fingerprint="v-one", locked_at=int(time.time()) + 1, lock_origin="upgrade")
    due(t)
    assert KEY in t.positions()


@pytest.mark.parametrize("when", ["before", "at the send"])
def test_a_strategy_its_rule_switched_off_is_not_tried_again(t, monkeypatch, when):
    fail_reads(monkeypatch)
    sent, s = count_opens(monkeypatch), sig()
    t.handle_signal(s, AUTO, RISK)

    def fire(*a, **k):
        deploy("off", switched_off={"at": int(time.time()), "reason": "lost 3 trades in a row"})
        return []
    if when == "before":
        fire()
    else:                                                      # the rule fires in the check of this entry
        monkeypatch.setattr(trader.switchoff, "check", fire)
    due(t)
    last = rows("entry_retry" if when == "before" else "skipped")[-1]
    assert not sent and last["reason"] == "switched off by your rule: lost 3 trades in a row"
    assert rec(s)["state"] == "done" and due(t, 5000) == 0 and t.approvals() == []


# ------------------------------------------------------------------ one entry per signal

def test_a_restart_never_enters_a_handled_signal_again(t):
    """Before: a restart within the candle opened a second position after the first was stopped out."""
    s = sig()
    assert t.handle_signal(s, AUTO, RISK)["event"] == "opened"
    t._close(KEY, "stop")
    assert new_trader().handle_signal(s, AUTO, RISK) is None and not t.positions()
    assert steps() == ["already_handled"]                      # and never in silence


def test_a_restart_never_asks_a_skipped_signal_again(t):
    deploy("ask")
    s = sig()
    t.decide(t.handle_signal(s, ASK, RISK)["id"], False)
    assert new_trader().handle_signal(s, ASK, RISK) is None and t.approvals() == []


def test_a_restart_during_the_wait_keeps_the_retry(t, monkeypatch):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    t2 = new_trader()
    assert t2.handle_signal(s, AUTO, RISK) is None and not t2.positions()
    assert due(t2) == 1 and KEY in t2.positions()


@pytest.mark.parametrize("retries", [True, False])
def test_many_threads_send_one_order(t, monkeypatch, retries):
    s = sig()
    if retries:
        fail_reads(monkeypatch)
        t.handle_signal(s, AUTO, RISK)
    sent, go = count_opens(monkeypatch), threading.Barrier(5)
    monkeypatch.setattr(entry_retry, "LOCK_WAIT_S", 5.0)

    def run(tr):
        go.wait()
        due(tr)
        tr.handle_signal(s, AUTO, RISK)
    th = [threading.Thread(target=run, args=(new_trader(),)) for _ in range(5)]
    [x.start() for x in th]
    [x.join() for x in th]
    assert len(sent) == 1 and len(rows("opened")) == 1


def test_the_same_signal_id_on_another_timeframe_is_its_own_record(t):
    bar = int((time.time() - 100) * 1000) - H4
    s1, s2 = sig(tf=H1, bar=bar), sig(tf=H4, bar=bar)
    s1["expires_at"] = int(time.time()) + 60
    assert s1["id"] == s2["id"] and t.handle_signal(s1, AUTO, RISK)["event"] == "opened"
    t._close(KEY, "exit signal")
    assert t.handle_signal(s2, AUTO, RISK)["event"] == "opened"


def test_an_entry_without_a_live_deployment_is_as_before(t, monkeypatch):
    state.write_json("deployments.json", [])
    fail_reads(monkeypatch)
    with pytest.raises(adapters.AdapterError):
        t.handle_signal(sig(), AUTO, RISK)
    assert not (state.home() / entry_retry.FILE).exists()


# ------------------------------------------------------------------ the app stops in the middle

CHILD = r"""
import json, os, signal, sys, time
from dashboard import secrets, state, trader
from dashboard.adapters import fake
secrets.load = lambda n: {"api_key": "k", "secret": "s"}
fake.reset(balance=10_000, prices={"ZEPH": 100.0})
def die(*a, **k):
    os.kill(os.getpid(), signal.SIGKILL)
if sys.argv[2] != "ok":
    setattr(fake.FakeAdapter, sys.argv[2], die)
t = trader.Trader(state.load_config())
t.run_entry_retries(background=False)
t.handle_signal(json.loads(sys.argv[1]), {"connection": "demo-exchange", "mode": "auto"},
                {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True})
print(len(fake.BOOK["positions"]))
"""


@pytest.mark.skipif(os.name == "nt", reason="a run that stopped cannot be told there")
@pytest.mark.parametrize("dies_in,opened", [("price", 1), ("open", 0)])
def test_a_real_stop_before_the_send_is_continued_and_one_in_the_send_is_not(t, dies_in, opened):
    s, env = sig(), {**os.environ, "PYTHONPATH": str(ROOT)}

    def run(how):
        return subprocess.run([sys.executable, "-c", CHILD, json.dumps(s), how], env=env, capture_output=True,
                              text=True, timeout=60)
    assert run(dies_in).returncode != 0
    out = run("ok")
    assert out.stdout.strip() == str(opened), out.stderr[-500:]
    if not opened:
        assert any("check the venue" in r["reason"] for r in rows("entry_retry"))


def test_a_run_in_a_container_with_the_same_pid_is_still_a_stopped_one(t):
    s = sig()
    entry_retry.begin(s, CONN, RISK)
    edit_record(s, run="1-before", pid=os.getpid())
    assert entry_retry.begin(s, CONN) == "left"
    assert due(t) == 1 and KEY in t.positions()


def test_a_try_held_by_a_live_run_is_left_alone(t):
    s = sig()
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        entry_retry.begin(s, CONN, RISK)
        edit_record(s, run="other", pid=p.pid)
        assert t.handle_signal(s, AUTO, RISK) is None and due(t) == 0 and not t.positions()
        assert "Another run" in rows("entry_retry")[-1]["reason"]
    finally:
        p.kill()
        p.wait()


def test_a_try_that_was_taken_over_is_not_sent_twice(t, monkeypatch):
    s, sent = sig(), count_opens(monkeypatch)
    real, n = trader.Trader._size, [0]

    def size(self, *a, **k):
        n[0] += 1
        if n[0] == 2:                                          # this run only looked stopped
            edit_record(s, run="other", pid=dead_pid())
        return real(self, *a, **k)
    monkeypatch.setattr(trader.Trader, "_size", size)
    ev = t.handle_signal(s, AUTO, RISK)
    assert ev["event"] == "rejected" and "took this try over" in ev["reasons"][0] and not sent


def test_a_kill_while_the_app_was_stopped_still_counts(t):
    s = sig(age_s=30)
    entry_retry.begin(s, CONN, RISK)
    edit_record(s, run="other", pid=dead_pid(), first_at=time.time() - 20)
    t.kill(True)
    t.kill(False, source="dashboard")
    t.handle_signal(s, AUTO, RISK)
    due(t)
    assert not t.positions() and t.approvals() == []


# ------------------------------------------------------------------ a bad record

@pytest.mark.parametrize("text", ["", "{", '{"x": 1}', '{"tries": {"a": 7}}'])
def test_a_damaged_record_is_kept_said_and_older_signals_are_asked(t, text):
    (state.home() / entry_retry.FILE).write_text(text)
    old = t.handle_signal(sig(age_s=600), AUTO, RISK)
    assert old["status"] == "pending" and "damaged" in old["asked_because"]
    assert len(rows("entry_record_reset")) == 1 and list(state.home().glob("entry_tries.damaged-*.json"))
    time.sleep(1.1)
    deploy(symbol="NODE")
    assert t.handle_signal(sig("NODE"), AUTO, RISK)["event"] == "opened"      # a newer one is entered


def test_the_care_after_damage_survives_a_stop_and_a_full_disk(t, monkeypatch):
    s = sig(age_s=30)
    assert t.handle_signal(s, AUTO, RISK)["event"] == "opened"
    t._close(KEY, "stop")
    (state.home() / entry_retry.FILE).write_text("")
    real = state.write_json

    def full(name, data):
        if name == entry_retry.FILE:
            raise OSError(28, "No space left on device")
        return real(name, data)
    with monkeypatch.context() as m:
        m.setattr(state, "write_json", full)
        assert "nothing was sent" in t.handle_signal(s, AUTO, RISK)["error"]
    assert entry_retry.begin(s, CONN, RISK) == "careful"       # claimed with care, then the app stops
    edit_record(s, run="other", pid=dead_pid())
    due(t)
    assert len(rows("opened")) == 1 and len(t.approvals()) == 1


@pytest.fixture
def stuck_lock():
    fcntl = pytest.importorskip("fcntl")
    held = []

    def hold():
        held.append(os.open(str(state.home() / entry_retry.LOCK), os.O_CREAT | os.O_RDWR))
        fcntl.flock(held[0], fcntl.LOCK_EX)
    yield hold
    for fd in held:
        os.close(fd)


def test_a_stuck_lock_sends_nothing_and_never_holds_an_exit(t, stuck_lock):
    s = sig()
    t.handle_signal(s, AUTO, RISK)
    deploy(symbol="NODE")
    stuck_lock()
    th = threading.Thread(target=lambda: t.handle_signal(sig("NODE"), AUTO, RISK))
    th.start()
    time.sleep(0.05)
    at = time.time()
    out = t.kill(True)
    took = time.time() - at
    th.join()
    assert took < 1.0 and len(out["closed"]) == 1 and t.positions() == {}
    assert any("could not be read or saved" in (r.get("error") or "") for r in rows("failed"))


def test_an_opened_trade_is_reported_as_opened_when_its_record_cannot_be_saved(t, monkeypatch, stuck_lock):
    real = fake.FakeAdapter.open
    monkeypatch.setattr(fake.FakeAdapter, "open", lambda ad, *a, **k: (real(ad, *a, **k), stuck_lock())[0])
    assert t.handle_signal(sig(), AUTO, RISK)["event"] == "opened" and KEY in t.positions()
    assert "could not be saved" in rows("entry_retry")[-1]["reason"]


def test_exits_have_no_record(t):
    t.handle_signal(sig(), AUTO, RISK)
    (state.home() / entry_retry.FILE).write_text("{not json")
    ex = sig(action="flat")
    assert t.handle_signal(ex, {"connection": CONN, "mode": "off"}, RISK)["event"] == "closed"


def test_a_bug_in_a_retry_is_journalled_and_not_run_again(t, monkeypatch):
    fail_reads(monkeypatch)
    s = sig()
    t.handle_signal(s, AUTO, RISK)

    def boom(*a, **k):
        raise RuntimeError("a bug")
    monkeypatch.setattr(trader.Trader, "_enter", boom)
    due(t)
    assert rows()[-1]["event"] == "failed" and rec(s)["state"] == "done" and due(t, 5000) == 0
