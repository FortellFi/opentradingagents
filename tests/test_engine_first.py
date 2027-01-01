"""The engine first (dashboard/busy.py): on a slow computer a page never holds up the loops that trade.
Before it, a dozen requests each worked out the whole state, and the open positions were not checked for
16 minutes."""
import http.client
import json
import shutil
import subprocess
import sys
import threading
import time

import pytest

from dashboard import alerts, busy, deployments, secrets, state, trader
from dashboard import dashboard as dash
from dashboard.adapters import fake

STATIC = state.Path(dash.__file__).parent / "static"

CONN = {"demo-exchange": {"kind": "fake", "exchange": "demo", "testnet": True, "leverage": 1,
                          "margin_mode": "isolated", "added_at": 1, "baseline_equity": 10_000.0}}


class Over(BaseException):
    """Ends a loop: no ``except Exception`` of it holds this one back."""


class Clock:
    """``time`` for the loops, whose waits between two rounds are cut to a moment. With ``over`` set a loop ends at its next wait:
    the real ones never do, and would go on in the tests after this one, with a home and prices that are not theirs."""
    over = False

    def __getattr__(self, k):
        return getattr(time, k)

    def sleep(self, s):
        if self.over:
            raise Over
        time.sleep(min(s, 0.03))


class Page:
    """The dashboard's own server around a ``Live``, asked as a browser asks it."""
    def __init__(self, live):
        self.live = live
        handler = type("H", (dash._Handler,), {"live": live, "token": "tok", "port": 0, "bind_host": "127.0.0.1"})
        self.srv = dash.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.srv.handle_error = lambda *a: None
        self.port = handler.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def ask(self, path, body=None, timeout=30):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body),
                      {"X-Opentradingagents-Token": "tok", "Sec-Fetch-Site": "same-origin"})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()


@pytest.fixture
def live(strategy_factory, candles, monkeypatch):
    strategy_factory(name="sample-trend")
    monkeypatch.setattr(dash.data, "load", lambda *a, **k: [dict(c) for c in candles])
    monkeypatch.setattr(dash.data, "forming", lambda src, sym, tf: dict(candles[-1], ts=candles[-1]["ts"] + 3_600_000))
    (state.home() / "config.yaml").write_text("limits:\n  max_total_loss_usd: 1000.0\ndata:\n  source: phoenix\n")
    deployments.send_to_paper("sample-trend", "TESTUSDT")
    fake.reset(prices={"TESTUSDT": 100.0, "ZEPH": 10.0})
    fake.BOOK["positions"]["ZEPH"] = {"side": "long", "qty": 1.0, "entry": 10.0, "liquidation": None, "unrealized_pnl": 0.0}
    state.write_json(trader.CONNECTIONS, CONN)
    secrets.save("demo-exchange", {"api_key": "made-up"})      # the tests' own store, in memory
    state.write_json(trader.POSITIONS, {"demo-exchange:ZEPH": {
        "connection": "demo-exchange", "symbol": "ZEPH", "strategy": "sample-trend", "side": "long", "qty": 1.0,
        "entry": 10.0, "stop": 9.0, "target": None, "opened_at": int(time.time()) - 60, "risk_usd": 1.0, "trade_id": "t1"}})
    L = dash.Live(state.load_config())
    L.sync_active()
    return L


@pytest.fixture
def page(live):
    p = Page(live)
    yield p
    p.srv.shutdown()


def slow_state(monkeypatch, seconds):
    """Working out the state takes ``seconds``, where it reads what is watched. Returns [begun, end] per build."""
    real, builds = dash.watched, []

    def watched():
        if sys._getframe(1).f_code.co_name not in ("snapshot", "_build_state"):
            return real()
        builds.append([time.monotonic(), None])
        mine = builds[-1]
        time.sleep(seconds)
        mine[1] = time.monotonic()
        return real()
    monkeypatch.setattr(dash, "watched", watched)
    return builds


# ------------------------------------------------------------------ the fault itself

def test_thirty_page_requests_never_slow_the_loops(live, page, monkeypatch):
    """The state takes 0.4 s, 30 browsers ask for it again and again, and the real loops run beside them."""
    clock = Clock()
    monkeypatch.setattr(dash, "time", clock)
    beats = {"reconcile": [], "poll": [], "accounts": []}
    monkeypatch.setattr(alerts, "beat", lambda name: beats[name].append(time.monotonic()))
    due = live.accounts.refresh_due
    monkeypatch.setattr(live.accounts, "refresh_due", lambda: (beats["accounts"].append(time.monotonic()), due())[1])
    builds = slow_state(monkeypatch, 0.4)
    live._pusher = busy.Pusher(lambda: live.publish("state", live.snapshot()))
    def until_over(loop):
        try:
            loop()
        except Over:
            pass
    loops = [threading.Thread(target=until_over, args=(loop,), daemon=True) for loop in (live.reconcile_loop, live.poll_loop, live.accounts_loop)]
    for t in loops:
        t.start()
    time.sleep(0.3)
    begun, end, got = time.monotonic(), time.monotonic() + 4, []

    def browser():
        while time.monotonic() < end:
            got.append(page.ask("/api/state"))
            if got[-1][0] == 503:      # a page waits before it asks again; without this the test alone
                time.sleep(0.25)       # uses up the computer's free ports within seconds
    who = [threading.Thread(target=browser, daemon=True) for _ in range(30)]
    for t in who:
        t.start()
    for t in who:
        t.join(20)
    clock.over = True
    for t in loops:
        t.join(20)
    assert not any(t.is_alive() for t in loops), "a loop goes on into the tests after this one"
    for name, at in beats.items():
        at = [begun] + [x for x in at if begun < x < end] + [end]
        assert max(b - a for a, b in zip(at, at[1:])) < 1.0, f"the {name} loop waited behind the page"
    done = sorted(b for b in builds if b[1])
    assert all(a[1] <= b[0] + 0.001 for a, b in zip(done, done[1:])), "two states were worked out at once"
    codes = [c for c, _ in got]
    assert codes.count(200) >= 30 and set(codes) <= {200, 503}
    assert all(b.get("busy") and b["retry_after_s"] for c, b in got if c == 503)


def test_nothing_is_read_or_written_as_text_under_the_lock_of_the_loops(live, monkeypatch):
    seen = []

    def watch(where, name):
        real = getattr(where, name)

        def wrapped(*a, **k):
            if live.lock._is_owned():
                seen.append(name)
            return real(*a, **k)
        monkeypatch.setattr(where, name, wrapped)
    for where, name in ((state, "read_json"), (state, "load_config"), (dash, "watched"), (dash, "entry_sources"),
                        (dash.versions, "plan"), (dash.versions, "annotate"), (dash.json, "dumps")):
        watch(where, name)
    for it in live.items.values():
        it.pop("sources", None)      # the slow way to know which market a card is on
    live.push_state()
    live._price_tick("phoenix", "TESTUSDT", "1h", {"open_ts": 1, "close": 101.0, "price_ts": 1})
    live._pair_has_open("phoenix", "TESTUSDT", "1h")
    live._recompute("phoenix", "TESTUSDT", "1h")
    assert not seen
    assert live.items["sample-trend:TESTUSDT"]


def test_a_page_that_loads_prices_does_not_hold_up_the_loops_prices(live, candles, monkeypatch):
    go, asked = threading.Event(), threading.Event()

    def load(src, sym, tf, bars, closed_only=True):
        if sym == "SLOW":
            asked.set()
            go.wait(10)
        return [dict(c) for c in candles]
    monkeypatch.setattr(dash.data, "load", load)
    threading.Thread(target=dash._load_candles, args=("phoenix", "SLOW", "1h"), daemon=True).start()
    assert asked.wait(5)
    t0 = time.monotonic()
    dash._candle_cache.clear()
    live._refresh_pair("phoenix", "TESTUSDT", "1h")
    assert time.monotonic() - t0 < 3
    go.set()


# ------------------------------------------------------------------ one calculation for all who ask

def test_all_who_wait_share_one_answer_begun_after_they_asked():
    sh, built, hold = busy.Shared(), [], threading.Event()

    def build():
        n = len(built)
        built.append(n)
        if n == 0:
            hold.wait(5)
        return n
    first = []
    a = threading.Thread(target=lambda: first.append(sh.get("k", build)))
    a.start()
    while not built:
        time.sleep(0.001)
    later = []
    ts = [threading.Thread(target=lambda: later.append(sh.get("k", build))) for _ in range(12)]
    for t in ts:
        t.start()
    while sh._slots["k"].waiting < 12:
        time.sleep(0.001)
    hold.set()
    for t in [a, *ts]:
        t.join(5)
    assert first == [0] and later == [1] * 12      # never the one that was begun before they asked
    assert not sh._slots                           # and nothing large is kept afterwards


def test_an_error_goes_to_all_who_waited_and_the_next_one_is_a_new_try():
    sh, n = busy.Shared(), []

    def build():
        n.append(1)
        if len(n) == 1:
            raise ValueError("no")
        return "ok"
    with pytest.raises(ValueError):
        sh.get("k", build)
    assert sh.get("k", build) == "ok"


def test_nothing_is_worked_out_for_a_browser_that_hung_up():
    built = []
    with pytest.raises(busy.Gone):
        busy.Shared().get("k", lambda: built.append(1), gone=lambda: True)
    assert not built


def test_heavy_answers_are_shared_over_http(page, monkeypatch):
    calls, now = [], []

    def tracks(cfg):
        now.append(1)
        calls.append(len(now))
        time.sleep(0.3)
        now.pop()
        return [{"strategy": "sample-trend", "n": len(calls)}]
    monkeypatch.setattr(dash.paper, "tracks", tracks)
    got = []
    ts = [threading.Thread(target=lambda: got.append(page.ask("/api/paper"))) for _ in range(10)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert [c for c, _ in got] == [200] * 10
    assert set(calls) == {1} and len(calls) <= 4
    assert page.ask("/api/paper")[1]["paper"][0]["n"] == len(calls)   # asked again: worked out again


def test_a_shared_answer_is_still_refused_to_another_name(page, monkeypatch):
    """The check against a page that rebinds its own name to this computer comes before anything is shared."""
    monkeypatch.setattr(dash.paper, "tracks", lambda cfg: pytest.fail("worked out for a stranger"))
    c = http.client.HTTPConnection("127.0.0.1", page.port, timeout=10)
    c.request("GET", "/api/paper", headers={"Host": f"evil.example:{page.port}"})
    assert c.getresponse().status == 403


# ------------------------------------------------------------------ busy, and what always gets through

def test_beyond_the_limit_it_says_busy_at_once_and_a_stop_still_works(live, page, monkeypatch):
    live.sync_active()
    slow_state(monkeypatch, 3)
    live._pusher = busy.Pusher(lambda: live.publish("state", live.snapshot()))
    monkeypatch.setattr(busy, "IN_FLIGHT", 2)
    for _ in range(2):
        threading.Thread(target=lambda: page.ask("/api/state"), daemon=True).start()
    g = busy.gate(live)
    until = time.monotonic() + 10
    while g._in < 2:
        assert time.monotonic() < until, "the two requests never came in"
        time.sleep(0.005)
    for _ in range(busy.CHANGES):
        assert g._changes.acquire(blocking=False)
    monkeypatch.setattr(busy, "WAIT_FOR_A_PLACE", 0.05)
    t0 = time.monotonic()
    code, body = page.ask("/api/state")
    assert code == 503 and body["busy"] and body["error"].startswith("This computer is busy")
    assert time.monotonic() - t0 < 1.0
    code, body = page.ask("/api/lessons", {"action": "add", "text": "never written"})
    assert code == 503 and "nothing was changed" in body["error"]
    t0 = time.monotonic()
    assert page.ask("/api/kill", {"on": True})[0] == 200
    assert live.trader.kill_on() and "ZEPH" not in fake.BOOK["positions"]
    assert page.ask("/api/stop-entries", {"on": True})[0] == 200
    assert time.monotonic() - t0 < 2 * dash.PUSH_WAIT + 2.0      # not the 3 to 6 s of a new state each


def test_every_stop_is_among_those_that_go_first():
    src = (state.Path(dash.__file__)).read_text()
    for path in busy.FIRST | busy.SHARED_GETS | busy.SLOW_GETS:
        assert f'"{path}"' in src, f"{path} is no route"
    assert {"/api/kill", "/api/stop-entries", "/api/stop", "/api/approvals/decide"} <= busy.FIRST
    assert {"/api/auto-ideas/on", "/api/auto-ideas/pause", "/api/auto-ideas/first-run"} <= busy.FIRST
    assert "/api/events" not in busy.SHARED_GETS and not busy.FIRST & (busy.SHARED_GETS | busy.SLOW_GETS)


def spelled(path):
    """One route as a browser, a script or a stranger may write it."""
    return [path, path + ";x", path + "#x", path + ";a?b=1#c", path + "?b=1", path + "/", "/" + path, "//x" + path,
            "http://x" + path, path.replace("/api/", "/api//"), path.replace("api", "%61pi"), path[:-1] + f"%{ord(path[-1]):02x}",
            path + "%3Bx", path + "%3Fx", path.upper(), path.replace("/api/", "/api;x/"), "//[" + path]


class Fake:
    """A request as far as the gate reads it. ``routed`` is what the router's own line makes of its path."""
    remote, live, _in_gate, _kept = False, None, False, None

    def __init__(self, live, path):
        self.live, self.path, self.routed, self.held, self.said = live, path, None, None, []

    def _host_ok(self):
        return True

    def _text(self, code, body):
        self.said.append(code)

    def _json(self, code, obj):
        self.said.append(code)
        if self._kept is not None:
            self._kept.append((code, b"{}"))

    def route(self):
        g = busy.gate(self.live)
        self.held = {"in": g._in, "work": busy.WORKING - g._working._value, "slow": busy.SLOW - g._slow._value,
                     "change": busy.CHANGES - g._changes._value}
        try:
            self.routed = dash.urllib.parse.urlparse(self.path).path      # as do_GET and do_POST do
        except ValueError:
            self.routed = "unreadable"
        self._json(200, {})


def test_the_gate_and_the_router_read_every_spelling_of_a_path_alike(live):
    """``/api/events;x`` is the event stream for the router: read otherwise by the gate it kept a place for good."""
    get, post = busy.reads(Fake.route), busy.changes(Fake.route)
    src = state.Path(dash.__file__).read_text()
    assert src.count("u = urllib.parse.urlparse(self.path)") == 2      # the line this test repeats
    for path in sorted({"/api/events", "/api/lessons"} | busy.SHARED_GETS | busy.SLOW_GETS | busy.NO_PLACE):
        for p in spelled(path):
            h = Fake(live, p)
            get(h)
            r = h.routed
            gated = r.startswith("/api/") and r != "/api/events"
            assert h.held == {"in": int(gated), "work": int(gated and r not in busy.NO_PLACE),
                              "slow": int(r in busy.SLOW_GETS), "change": 0}, p
            assert not h._in_gate
    for path in sorted({"/api/lessons"} | busy.FIRST):
        for p in spelled(path):
            h = Fake(live, p)
            post(h)
            assert h.held["change"] == int(h.routed not in busy.FIRST), p
    g = busy.gate(live)
    assert (g._in, g._working._value, g._slow._value, g._changes._value) == (0, busy.WORKING, busy.SLOW, busy.CHANGES)


def raw(page, line, body=b""):
    """The first bytes of the answer to a request line sent as it is, and the open connection."""
    import socket
    s = socket.create_connection(("127.0.0.1", page.port), timeout=10)
    s.sendall((f"{line} HTTP/1.1\r\nHost: 127.0.0.1:{page.port}\r\nX-Opentradingagents-Token: tok\r\n"
               f"Sec-Fetch-Site: same-origin\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body)
    return s.recv(4096), s


def test_event_streams_hold_no_place_however_they_are_asked_for(live, page):
    g, open_ = busy.gate(live), []
    try:
        for p in ("/api/events", "/api/events;x", "/api/events#x", "/api/events;x?y=1") * busy.WORKING:
            got, s = raw(page, "GET " + p)
            open_.append(s)
            assert b"200" in got and b"text/event-stream" in got
        assert len(open_) == busy.IN_FLIGHT and g._in == 0 and g._working._value == busy.WORKING
        assert page.ask("/api/lessons")[0] == 200
    finally:
        for s in open_:
            s.close()


def test_an_event_stream_never_runs_while_it_holds_a_place(live, page, monkeypatch):
    """The second safeguard: also when the gate takes the route for another one."""
    monkeypatch.setattr(busy, "_route", lambda h: ("/api/other", ""))
    got, s = raw(page, "GET /api/events")
    s.close()
    assert b" 503 " in got.split(b"\r\n")[0] and not live.subscribers
    end = time.time() + 2       # the answer arrives a moment before the place is given back
    while busy.gate(live)._working._value != busy.WORKING and time.time() < end:
        time.sleep(0.01)
    assert busy.gate(live)._working._value == busy.WORKING


def test_a_stop_goes_first_however_it_is_spelled(live, page, monkeypatch):
    monkeypatch.setattr(busy, "WAIT_FOR_A_PLACE", 0.05)
    for _ in range(busy.CHANGES):
        assert busy.gate(live)._changes.acquire(blocking=False)
    for p in ("/api/stop-entries;x", "/api/stop-entries#x", "/api/kill;x"):
        got, s = raw(page, "POST " + p, b'{"on": true}')
        s.close()
        assert b" 200 " in got.split(b"\r\n")[0], p
    assert live.trader.kill_on()


# ------------------------------------------------------------------ no old number as a new one

def test_an_old_state_says_how_old_it_is(live, page, monkeypatch):
    assert "behind_s" not in page.ask("/api/state")[1]
    slow_state(monkeypatch, 2)
    monkeypatch.setattr(busy, "STATE_WAIT", 0.3)
    code, body = page.ask("/api/state")
    assert code == 200 and body["behind_s"] >= 1
    assert abs(body["server_time"] + body["behind_s"] - time.time()) <= 2     # the page's clock stays right


def test_an_old_state_and_a_sent_one_say_an_error_in_plain_words(live, page, monkeypatch):
    """Every way the state leaves: read, read while old, sent to the open pages, and sent again from its kept text."""
    raw_error = 'Fortell POST /perps/open failed (422): {"error":"New Perps positions are stopped now.","code":"entries_stopped"}'
    real = live._build_state
    monkeypatch.setattr(live, "_build_state", lambda: busy.State({**real(), "last": {"error": raw_error}}))
    q = dash.queue.Queue()
    live.subscribers.append(q)
    live.push_state()
    sent = json.loads(q.get(timeout=5).split("data: ", 1)[1])
    read = page.ask("/api/state")[1]
    monkeypatch.setattr(live, "_build_state", lambda: time.sleep(2) or busy.State(real()))
    monkeypatch.setattr(busy, "STATE_WAIT", 0.3)
    old = page.ask("/api/state")[1]
    assert old["behind_s"] >= 1
    for body in (sent, read, old):
        assert body["last"]["error"] == "Fortell paused new positions. No order was placed." and body["last"]["detail"] == raw_error


def test_a_state_that_took_long_to_work_out_says_so_and_keeps_the_clock_right(live, monkeypatch):
    slow_state(monkeypatch, 1.2)
    monkeypatch.setattr(busy, "STATE_WAIT", 0.5)
    snap = live.snapshot()
    assert snap["behind_s"] >= 1 and abs(snap["server_time"] + snap["behind_s"] - time.time()) <= 2


def test_after_an_action_no_state_from_before_it_is_shown(live, page, monkeypatch):
    page.ask("/api/state")
    assert page.ask("/api/stop-entries", {"on": True})[0] == 200
    slow_state(monkeypatch, 2)
    monkeypatch.setattr(busy, "STATE_WAIT", 0.3)
    page.ask("/api/lessons", {"action": "add", "text": "a change"})
    code, body = page.ask("/api/state")
    assert code == 503 and body["busy"]        # rather than the state from before the change
    monkeypatch.setattr(busy, "STATE_WAIT", 10)
    code, body = page.ask("/api/state")
    assert body["trading"]["stop_entries"]["on"] is True and "behind_s" not in body


def test_an_action_sends_its_new_state_before_it_is_answered(live, page):
    live._pusher = busy.Pusher(lambda: live.publish("state", live.snapshot()))
    sent = []
    live.publish = lambda ev, body: sent.append((ev, body))
    page.ask("/api/stop-entries", {"on": True})
    states = [b for ev, b in sent if ev == "state"]
    assert states and states[-1]["trading"]["stop_entries"]["on"] is True


def test_the_state_read_and_the_state_sent_are_the_same_text(live, page):
    import queue
    q = queue.Queue()
    live.subscribers.append(q)
    live.push_state()
    sent = json.loads(q.get(timeout=5).split("data: ", 1)[1])
    read = page.ask("/api/state")[1]
    assert set(sent) == set(read) and sent["active"][0]["id"] == read["active"][0]["id"] == "sample-trend:TESTUSDT"


def test_the_runs_are_read_again_only_when_they_changed(monkeypatch):
    state.record_run("sample-trend", symbols=["ZEPH"], verdict="pass", rules={"sharpe_min": 1},
                     out_of_sample={"return_pct": 1.0}, trades=[{"pnl": 1}], equity_curve=[1, 2])
    reads, real = [], state.read_runs
    monkeypatch.setattr(state, "read_runs", lambda *a: (reads.append(1), real(*a))[1])
    light = state.runs_light()
    assert light == [{k: v for k, v in real()[0].items() if k not in ("trades", "equity_curve")}]
    light[0]["verdict"] = "mine only"
    assert state.runs_light()[0]["verdict"] == "pass" and len(reads) == 1
    state.record_run("sample-trend", symbols=["ZEPH"], verdict="fail")
    assert len(state.runs_light()) == 2


# ------------------------------------------------------------------ a late position check is said

def test_a_late_position_check_is_said_in_words():
    now, held = time.time(), {"v:ZEPH": {"connection": "v"}}
    say = lambda c, done=None, pos=held: busy.position_check({"v": c}, pos, done)   # noqa: E731
    assert say({"checked_at": now - 20, "every": 15}, time.monotonic())["late"] is False
    old = say({"checked_at": now - 960, "every": 15}, time.monotonic() - 960)
    assert old["late"] and old["connections"] == ["v"] and 959 <= old["late_s"] <= 962
    assert "16 min ago" in old["says"] and "overloaded" in old["says"]
    # each venue by its own pace, and a venue that does not answer has its own notice
    assert not say({"checked_at": now - 400, "every": 300})["late"]
    assert not say({"checked_at": now - 900, "failed_at": now - 10, "ok": False, "every": 15})["late"]
    assert not busy.position_check({}, {}, time.monotonic() - 900)["late"]
    # just started, or just awake: the check on file is old, and the first round has not had its time yet
    assert not say({"checked_at": now - 30_000, "every": 15}, time.monotonic() - 5)["late"]
    # seen from the command line, only a venue with an open position counts
    assert say({"checked_at": now - 60, "every": 15})["late"]
    assert not say({"checked_at": now - 60, "every": 15}, pos={})["late"]
    # the loop hangs before any venue was read
    assert say({"checked_at": None}, time.monotonic() - 50)["late"]


def test_the_page_hears_of_it_while_the_loop_itself_hangs(live, capsys):
    sent = []
    live.publish = lambda ev, body: sent.append((ev, body))
    live.trader.reconcile()
    live._round_done = time.monotonic()
    live._watch_position_check()
    assert not sent
    live._round_done -= 100
    live._watch_position_check()
    assert sent[-1][0] == "state" and sent[-1][1]["trading"]["position_check"]["late"] is True
    live._watch_position_check()
    assert len(sent) == 1 and "position check is late" in capsys.readouterr().out     # once
    live._round_done = time.monotonic()
    live._watch_position_check()
    assert sent[-1][1]["trading"]["position_check"]["late"] is False


def test_the_alert_worker_says_it_once_and_when_it_is_over(live, monkeypatch):
    now = time.time()
    monkeypatch.setattr(alerts, "_beats", {"reconcile": now - 130, "poll": now})
    w, sent = alerts.Worker(), []
    w.started = now - 5000
    monkeypatch.setattr(w, "enqueue", lambda m, conf: sent.append(m))
    w._positions({}, now)
    w._positions({}, now + 3)
    assert [m["title"] for m in sent] == ["Position check is late"] and sent[0]["level"] == "urgent"
    alerts._beats["reconcile"] = now + 5
    w._positions({}, now + 6)
    assert [m["title"] for m in sent][1:] == ["Positions checked again"]
    state.write_json(trader.POSITIONS, {})         # nothing open: nothing to be told about
    w._positions({}, now + 500)
    assert len(sent) == 2


def test_the_command_line_says_it_first(live, capsys):
    from dashboard import cli
    live.trader.reconcile()
    saved = state.read_json(trader.CHECKS, {})
    saved["demo-exchange"]["checked_at"] = int(time.time()) - 960
    state.write_json(trader.CHECKS, saved)
    cli.main(["trading"])
    out = json.loads(capsys.readouterr().out)
    assert next(iter(out)) == "says" and "16 min ago" in out["says"] and out["position_check"]["late"] is True


# ------------------------------------------------------------------ the remote link goes by the same rules

def test_the_remote_link_shares_the_state_and_shows_none_from_before_its_last_action(live, monkeypatch):
    from dashboard import remote
    h = object.__new__(remote.make_handler(dash._Handler, live, 1, None))
    monkeypatch.setattr(type(h), "_hidden", lambda self: ["made-up-key-value"])
    builds, real = [], live._build_state
    monkeypatch.setattr(live, "_build_state", lambda: (builds.append(1), dash.busy.State({**real(), "x": "made-up-key-value"}))[1])
    got = []
    ts = [threading.Thread(target=lambda: got.append(h._state_part())) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    one = json.loads(got[0] + "}")
    assert len(got) == 8 and len(builds) <= 2 and "remote_link" not in one and "made-up-key-value" not in got[0]
    n = len(builds)
    h._state_part()
    assert len(builds) == n                    # served again for a moment
    type(h)._posted = time.time()              # an action over the link ended
    h._state_part()
    assert len(builds) == n + 1


# ------------------------------------------------------------------ the page says it, and asks again by itself

node = pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's own code")


def run_node(js):
    r = subprocess.run(["node", "--input-type=module", "-"], input=js, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@node
def test_the_page_says_a_late_check_and_old_numbers_and_nothing_when_all_is_well():
    import test_stop_feedback_render as render
    js = render.HARNESS[:render.HARNESS.index("(async () => {")]
    js = js.replace("__UTIL__", (STATIC / "util.js").read_text().replace("export ", ""))
    js = js.replace("__TRADING__", render._trading_module())
    says = "The position check is late: positions on demo-exchange were last checked 16 min ago. Stops <b>x</b>"
    out = run_node(js + f"""
const more = _el(); more.dataset = {{}}; more.lastChild = {{nodeValue: ""}};
document.querySelector("#moreSheet").querySelector = () => more;
S.view = "library"; const got = [];
const show = (late, behind) => {{ seed({{position_check: {{late, says: late ? {json.dumps(says)} : null}}}}); S.behind = behind; paintBar(); got.push(bar()); }};
show(false, 0); show(true, 0); show(false, 42);
console.log(JSON.stringify(got));""")
    assert "Position check late" not in out[0] and "busy" not in out[0]
    assert "<b>Position check late.</b> Positions on demo-exchange were last checked 16 min ago" in out[1]
    assert "<b>x</b>" not in out[1]
    assert "This computer is busy." in out[2] and "42 s ago" in out[2]


@node
def test_the_page_asks_again_by_itself_after_busy_and_gives_up_in_the_end():
    src = (STATIC / "app.js").read_text()
    fn = src[src.index("export async function getJSON"):src.index("export async function post")].replace("export ", "")
    out = run_node("""
let asked = 0, waited = [], busyFor = 2, status = 503, body = {error: "This computer is busy", busy: true, retry_after_s: 3};
globalThis.setTimeout = (f, ms) => { waited.push(ms); queueMicrotask(f); };
const TOKEN = "tok";
globalThis.fetch = async () => { asked++; return asked > busyFor ? {ok: true, status: 200, json: async () => ({fine: 1})}
  : {ok: false, status, json: async () => body}; };
""" + fn + """
const out = {first: await getJSON("/api/stages"), asked, waited: [...waited]};
asked = 0; busyFor = 1e9;
try { await getJSON("/api/stages"); } catch (e){ out.busy = [e.message, e.status, asked]; }
asked = 0; status = 500; body = {error: "broken"};
try { await getJSON("/api/stages"); } catch (e){ out.broken = [e.message, asked]; }
console.log(JSON.stringify(out));""")
    assert out["first"] == {"fine": 1} and out["asked"] == 3
    assert len(out["waited"]) == 2 and all(3000 <= ms <= 6000 for ms in out["waited"])
    assert out["busy"] == ["This computer is busy", 503, 13]
    assert out["broken"] == ["broken", 1]        # only "busy" is asked again


@node
def test_an_old_state_never_replaces_a_newer_one_on_the_page():
    src = (STATIC / "live.js").read_text()
    fn = src[src.index("export function applyState"):src.index("checkUiBuild(d.ui_build)")].replace("export ", "") + "render(); }"
    out = run_node("""
const S = {data: null}, isNum = v => typeof v === "number" && isFinite(v), active = () => [], render = () => {};
""" + fn + """
const t = Math.floor(Date.now() / 1000), got = [];
const send = d => { applyState(d); got.push([S.data.v, S.behind, Math.abs(S.offset) < 1500]); };
send({v: 1, server_time: t - 30, behind_s: 30}); send({v: 2, server_time: t}); send({v: 3, server_time: t - 20, behind_s: 20}); send({v: 4, server_time: t + 1});
console.log(JSON.stringify(got));""")
    assert out == [[1, 30, True], [2, 0, True], [2, 0, True], [4, 0, True]]
