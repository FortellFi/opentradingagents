"""Away alerts (dashboard/alerts.py): offline. Every receiver here is a server this test runs on
127.0.0.1; the TLS layer is swapped for plain HTTP to that same pinned address, and nothing reaches
an outside service, a venue or the real keychain (conftest ``no_keychain``)."""
import contextlib
import http.client
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from dashboard import alerts, cli, state, trader

SECRET = "ZEPHsecretPATH9f3k2"   # a made-up path part: it must never show anywhere


class _PlainPinned(http.client.HTTPConnection):
    """The test stand-in for ``_PinnedHTTPS``: the same pinned address, no TLS."""

    def __init__(self, host, port, addr, timeout):
        super().__init__(host, port, timeout=timeout)
        self._addr = addr

    def connect(self):
        self.sock = socket.create_connection((self._addr[0], self._addr[1]), self.timeout)


@pytest.fixture(autouse=True)
def quiet_alerts(monkeypatch):
    monkeypatch.setattr(alerts, "AUTOSTART", False)
    monkeypatch.setattr(alerts, "_worker", None)
    monkeypatch.setattr(alerts, "_beats", {})
    monkeypatch.setattr(alerts, "TIMEOUT", 0.6)
    monkeypatch.setattr(alerts, "_connection", lambda h, p, a, t: _PlainPinned(h, p, a, t))


@pytest.fixture
def receiver():
    """A webhook receiver on 127.0.0.1. ``mode`` is ok, hang, 500, redirect or 404."""
    box = {"mode": "ok", "got": [], "redirect_hit": 0, "release": threading.Event()}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _do(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if self.path.startswith("/elsewhere"):
                box["redirect_hit"] += 1
            mode = box["mode"]
            if mode == "hang":
                box["release"].wait(5)
                return
            if mode == "redirect":
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{srv.server_address[1]}/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = {"500": 500, "404": 404}.get(mode, 200)
            if code == 200:
                box["got"].append({"path": self.path, "body": body, "headers": dict(self.headers)})
            self.send_response(code)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        do_POST = do_GET = _do

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    box["port"] = srv.server_address[1]
    box["url"] = f"https://127.0.0.1:{box['port']}/hook/{SECRET}"
    yield box
    box["release"].set()
    srv.shutdown()


def _add(receiver, name="phone", service="json", **kw):
    return alerts.add_channel({"name": name, "service": service, "url": receiver["url"],
                               "allow_local": True, **kw})


def _added_long_ago():
    """For a test that plays events from before today: the channel was there already."""
    c = alerts._conf()
    for ch in c["channels"].values():
        ch["added_at"] = 0
    alerts._save_conf(c)


def _texts(receiver):
    return [json.loads(g["body"])["text"] for g in receiver["got"]]


def _start_cursors():
    w = alerts.Worker()
    w.tick()      # first round: what is already in the journals is history
    return w


# ------------------------------------------------------------------ mapping

ROWS = [
    ("trades.jsonl", {"event": "open_unprotected", "symbol": "ZEPH", "side": "long", "strategy": "sample-trend",
                      "connection": "demo-exchange"}, "urgent", "no_stop"),
    ("trades.jsonl", {"event": "open_confirmed", "symbol": "ZEPH", "side": "long", "stop_seen": False,
                      "connection": "demo-exchange"}, "urgent", "no_stop"),
    ("trades.jsonl", {"event": "close_failed", "symbol": "ZEPH", "side": "short", "attempts": 6,
                      "connection": "demo-exchange"}, "urgent", "close_failed"),
    ("trades.jsonl", {"event": "open_unknown", "symbol": "ZEPH", "side": "long", "connection": "demo-exchange"},
     "urgent", "unknown"),
    ("trades.jsonl", {"event": "rejected", "connection": "demo-exchange", "symbol": "ZEPH",
                      "reasons": ["today's loss $40.00 reached your daily max $30.00"]}, "urgent", "loss_limit"),
    ("trades.jsonl", {"event": "rejected", "connection": "demo-exchange", "symbol": "ZEPH",
                      "reasons": ["this account is down $90.00, which reached your limit of $80.00"]},
     "urgent", "loss_limit"),
    ("trades.jsonl", {"event": "kill_switch", "on": True, "source": "dashboard"}, "urgent", "kill_on"),
    ("trades.jsonl", {"event": "kill_switch", "on": False, "source": "cli"}, "urgent", "kill_off"),
    ("trades.jsonl", {"event": "approval_requested", "signal": "s1", "connection": "demo-exchange",
                      "order": {"symbol": "ZEPH", "side": "buy", "strategy": "sample-trend"}}, "decisions", "approval"),
    ("journal.jsonl", {"event": "news_check", "strategy": "sample-trend", "symbol": "ZEPH", "step": "live",
                       "result": "concern", "decision": None}, "decisions", "news_waiting"),
    ("trades.jsonl", {"event": "opened", "symbol": "ZEPH", "side": "long", "qty": 2, "entry": 10.0,
                      "connection": "demo-exchange"}, "trades", "opened"),
    ("trades.jsonl", {"event": "closed", "symbol": "ZEPH", "side": "long", "qty": 2, "pnl": 3.0,
                      "close_reason": "take_profit", "connection": "demo-exchange"}, "trades", "closed"),
]


@pytest.mark.parametrize("source,row,level,kind", ROWS, ids=[f"{r[1]['event']}-{i}" for i, r in enumerate(ROWS)])
def test_each_event_maps_to_its_level(source, row, level, kind):
    m = alerts.classify(source, {"at": int(time.time()), **row}, "id1", lambda: [])
    assert m and m["level"] == level and m["kind"] == kind
    assert alerts.EVENT_LEVELS[row["event"]] == level


@pytest.mark.parametrize("source,row", [
    ("trades.jsonl", {"event": "open_confirmed", "stop_seen": True}),
    ("trades.jsonl", {"event": "rejected", "reasons": ["risk $9 is above your max $5 per trade"]}),
    ("trades.jsonl", {"event": "skipped", "reason": "you skipped it"}),
    ("trades.jsonl", {"event": "failed", "action": "close"}),   # each retry: close_failed says it once
    ("journal.jsonl", {"event": "news_check", "result": "concern", "decision": "wait"}),
    ("journal.jsonl", {"event": "news_check", "result": "clear", "decision": "go"}),
    ("journal.jsonl", {"event": "deployment"}),
])
def test_other_events_send_nothing(source, row):
    assert alerts.classify(source, {"at": 1, **row}, "x", lambda: []) is None


def test_closed_trade_shows_r_and_amounts_only_when_switched_on():
    rows = [{"event": "opened", "connection": "demo-exchange", "symbol": "ZEPH", "entry": 10.0,
             "initial_stop": 9.0, "stop": 9.5, "qty": 2, "at": 1}]
    m = alerts.classify("trades.jsonl", {"event": "closed", "connection": "demo-exchange", "symbol": "ZEPH",
                                         "side": "long", "qty": 2, "pnl": 3.0, "at": 5,
                                         "close_reason": "take_profit"}, "c", lambda: rows)
    plain, money = alerts.text_of(m, False, now=5), alerts.text_of(m, True, now=5)
    assert "+1.50R" in plain and "target hit" in plain and "$" not in plain and "USD" not in plain
    assert "P&L +3.00 USD" in money


def test_approval_carries_its_expiry_and_is_dropped_once_expired(receiver):
    _add(receiver)
    w = _start_cursors()
    exp = int(time.time()) - 5
    state.write_json("approvals.json", {"s9@demo-exchange": {"status": "pending", "expires_at": exp}})
    trader._journal("approval_requested", signal="s9", connection="demo-exchange",
                    order={"symbol": "ZEPH", "side": "buy", "strategy": "sample-trend"})
    w.tick()
    assert receiver["got"] == []
    assert w.st["channels"]["phone"]["dropped_late"] == 1


# ------------------------------------------------------------------ off by default

def test_nothing_set_up_means_no_thread_and_no_network(monkeypatch):
    monkeypatch.setattr(alerts, "AUTOSTART", True)

    def no_net(*a, **k):
        raise AssertionError("alerts touched the network with nothing set up")
    monkeypatch.setattr(alerts.socket, "getaddrinfo", no_net)
    monkeypatch.setattr(alerts.socket, "create_connection", no_net)
    before = {t.name for t in threading.enumerate()}
    trader._journal("open_unprotected", symbol="ZEPH", connection="demo-exchange")
    assert alerts.start_if_needed() is None
    assert "alerts" not in {t.name for t in threading.enumerate()} - before
    assert not (state.home() / alerts.STATE).exists()
    assert "No alerts set up" in alerts.status()["says"]


def test_dashboard_start_calls_only_the_guarded_starter():
    src = (alerts.__file__).replace("alerts.py", "dashboard.py")
    text = open(src).read()
    assert "alerts.start_if_needed()" in text and "alerts.beat(\"reconcile\")" in text


# ------------------------------------------------------------------ delivery

def test_sends_new_events_only_once_and_not_twice_after_a_restart(receiver):
    trader._journal("open_unknown", symbol="OLD", connection="demo-exchange")   # history: never sent
    _add(receiver)
    _start_cursors()
    trader._journal("open_unprotected", symbol="ZEPH", side="long", strategy="sample-trend",
                    connection="demo-exchange")
    w = alerts.Worker()
    w.tick()
    assert len(receiver["got"]) == 1 and "Open without a stop" in _texts(receiver)[0]
    alerts.Worker().tick()                         # a restart: the saved cursor and sent ids
    st = state.read_json(alerts.STATE, {})
    st["cursor"] = {}                              # even reading the whole file again...
    st["cursor"]["trades.jsonl"] = {"ino": None, "pos": 0}
    state.write_json(alerts.STATE, st)
    alerts.Worker().tick()                         # ...sends nothing twice
    assert sum("ZEPH" in t for t in _texts(receiver)) == 1


def test_stale_dropped_and_late_shows_its_time(receiver, monkeypatch):
    _add(receiver)
    _added_long_ago()
    w = _start_cursors()
    now = int(time.time())
    with open(state.home() / "trades.jsonl", "a") as f:   # written then, read only now
        for sym, age in (("STALE", 7200), ("LATE", 600)):
            f.write(json.dumps({"at": now - age, "event": "close_failed", "symbol": sym,
                                "connection": "demo-exchange"}) + "\n")
    w.tick()
    texts = _texts(receiver)
    assert len(texts) == 1 and "LATE" in texts[0] and "sent late" in texts[0]
    assert json.loads(receiver["got"][0]["body"])["late"] is True
    assert w.st["channels"]["phone"]["dropped_late"] == 1


def test_cap_per_minute_then_one_and_n_more(receiver):
    _add(receiver)
    w = _start_cursors()
    for i in range(10):
        trader._journal("open_unknown", symbol=f"ZEPH{i}", connection="demo-exchange")
    now = time.time()
    w.tick(now)
    assert len(receiver["got"]) == alerts.CAP_PER_MINUTE
    w.tick(now + 61)
    texts = _texts(receiver)
    assert len(texts) == alerts.CAP_PER_MINUTE + 1 and texts[-1].startswith("And 4 more")
    w.tick(now + 130)
    assert len(receiver["got"]) == alerts.CAP_PER_MINUTE + 1


def test_queue_is_bounded(receiver, monkeypatch):
    _add(receiver)
    monkeypatch.setattr(alerts, "MAX_QUEUE", 5)
    w = alerts.Worker()
    for i in range(9):
        w.enqueue(alerts._msg(f"m{i}", time.time(), "urgent", "x", "t", []), alerts._conf())
    assert len(w.st["queue"]) == 5 and w.st["channels"]["phone"]["dropped"] == 4


@pytest.mark.parametrize("mode,words,retried", [
    ("hang", "did not answer in time", True),
    ("500", "answered 500", True),
    ("redirect", "redirect, which is not followed", False),
    ("404", "answered 404", False),
])
def test_a_bad_receiver_never_slows_the_engine(receiver, mode, words, retried, monkeypatch):
    _add(receiver)
    _start_cursors()
    receiver["mode"] = mode
    monkeypatch.setattr(alerts, "TICK", 0.05)
    sending, go_on, connect = threading.Event(), threading.Event(), alerts._connection

    def held(*args):      # the worker stays in the middle of its request until the engine is done
        sending.set()
        go_on.wait(30)
        return connect(*args)
    monkeypatch.setattr(alerts, "_connection", held)

    def engine():
        for i in range(30):
            trader._journal("skipped", reason="busy", symbol="ZEPH")
            alerts.beat("reconcile")
    w = alerts.Worker()
    th = threading.Thread(target=w.run, daemon=True)
    th.start()
    try:
        trader._journal("close_failed", symbol="ZEPH", connection="demo-exchange")
        assert sending.wait(20)
        # the engine writes and beats while the worker waits. No time limit in seconds: a slow computer is
        # not a fault. An engine that waited for the worker would still be waiting, for the worker goes on after it
        eng = threading.Thread(target=engine, daemon=True)
        eng.start()
        eng.join(20)
        assert not eng.is_alive() and not go_on.is_set()
        go_on.set()
        deadline = time.time() + 20
        while time.time() < deadline and not (w.st["channels"].get("phone") or {}).get("last_failure"):
            time.sleep(0.05)
        st = w.st["channels"]["phone"]
        assert words in st["last_failure"] and SECRET not in st["last_failure"]
        assert bool(w.st["queue"]) is retried          # retried later, or given up for good
        assert receiver["redirect_hit"] == 0            # a redirect is never followed
    finally:
        w.stop.set()
        go_on.set()
        receiver["release"].set()
        th.join(3)
    trader._journal("failed", action="close", symbol="ZEPH")
    rows = (state.home() / "trades.jsonl").read_text() + (state.home() / "journal.jsonl").read_text()
    assert words not in rows                            # a delivery failure is never journalled


def test_refused_connection_is_plain_words(receiver):
    _add(receiver)
    w = _start_cursors()
    with socket.socket() as s:                          # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    alerts.secrets.save(alerts._secret_name("phone"), {"url": f"https://127.0.0.1:{free}/hook/{SECRET}"})
    trader._journal("close_failed", symbol="ZEPH", connection="demo-exchange")
    w.tick()
    st = w.st["channels"]["phone"]
    assert "refused the connection" in st["last_failure"] and SECRET not in json.dumps(w.st)


def test_retries_wait_longer_each_time(receiver):
    _add(receiver)
    w = _start_cursors()
    receiver["mode"] = "500"
    trader._journal("close_failed", symbol="ZEPH", connection="demo-exchange")
    now = time.time()
    w.tick(now)
    waits = [w.st["queue"][0]["next"] - now]
    w.tick(w.st["queue"][0]["next"])
    waits.append(w.st["queue"][0]["next"] - (now + waits[0]))
    assert waits[0] < waits[1]
    receiver["mode"] = "ok"
    w.tick(w.st["queue"][0]["next"])
    assert len(receiver["got"]) == 1 and w.st["queue"] == []


# ------------------------------------------------------------------ addresses

def test_https_only_and_no_user_info():
    for bad in ("http://hooks.example/x", "ftp://a/b", "https://user:pw@hooks.example/x", "https:///x",
                "https://hooks.example/a b"):
        with pytest.raises(alerts.AlertError):
            alerts._parts(bad)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "192.168.1.5", "172.16.0.1", "169.254.169.254",
                                "100.64.0.1", "::1", "fe80::1", "fd00:ec2::254", "::ffff:127.0.0.1", "0.0.0.0"])
def test_private_and_metadata_addresses_refused(ip):
    assert alerts.refused(ip) is not None


def test_own_network_choice_never_opens_metadata():
    assert alerts.refused("192.168.1.5", True) is None
    assert alerts.refused("127.0.0.1", True) is None
    assert alerts.refused("169.254.169.254", True) is not None
    assert alerts.refused("fe80::1", True) is not None
    assert alerts.refused("93.184.216.34") is None


def test_add_refuses_a_private_address(monkeypatch):
    monkeypatch.setattr(alerts.socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", 443))])
    with pytest.raises(alerts.AlertError) as e:
        alerts.add_channel({"name": "home", "service": "slack", "url": f"https://hooks.example/{SECRET}"})
    assert "refused" in str(e.value) and SECRET not in str(e.value)
    assert alerts._conf()["channels"] == {} and alerts.secrets.load(alerts._secret_name("home")) is None


def test_rebinding_refused_and_the_connection_goes_to_the_checked_address(monkeypatch):
    answers = [[("93.184.216.34", 443)], [("93.184.216.34", 443), ("127.0.0.1", 443)]]
    calls, dialled = [], []

    def resolve(host, port, **k):
        calls.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", a) for a in answers[min(len(calls) - 1, 1)]]

    class Recorder(_PlainPinned):
        def connect(self):
            dialled.append(self._addr)
            raise ConnectionRefusedError()
    monkeypatch.setattr(alerts.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(alerts, "_connection", lambda h, p, a, t: Recorder(h, p, a, t))
    with pytest.raises(alerts._Delivery) as first:
        alerts._send(f"https://hooks.example/{SECRET}", b"{}", {}, False)
    assert dialled == [("93.184.216.34", 443)]          # exactly the checked address, no new lookup
    assert "refused the connection" in first.value.words
    with pytest.raises(alerts._Delivery) as second:   # the name now also answers loopback
        alerts._send(f"https://hooks.example/{SECRET}", b"{}", {}, False)
    assert "local or private" in second.value.words and len(dialled) == 1


def test_real_connection_checks_the_certificate_for_the_host():
    c = alerts._PinnedHTTPS("hooks.example", 443, ("93.184.216.34", 443), 1.0)
    assert c._context.verify_mode == alerts.ssl.CERT_REQUIRED and c._context.check_hostname


# ------------------------------------------------------------------ hostile text

HOSTILE = {"symbol": "*b*_i_`c`[a](https://z.io)", "strategy": "evil.com @everyone /kill #tag",
           "connection": "<!channel> <https://x.io|y>"}


@pytest.mark.parametrize("service", list(alerts.SERVICES))
def test_hostile_names_cannot_link_mention_or_format(service):
    m = alerts.classify("trades.jsonl", {"event": "open_unprotected", **HOSTILE, "at": int(time.time())}, "h", lambda: [])
    sec = {"url": f"https://hooks.example/{SECRET}", "token": "123456:" + "A" * 35, "chat_id": "42"}
    url, body, headers = alerts.payload(service, m, sec, True)
    raw = body.decode()
    text = raw if service == "ntfy" else json.dumps(json.loads(raw), ensure_ascii=False)
    for bad in ("@everyone", "://", "evil.com", "x.io", "/kill", "#tag"):
        assert bad not in text, (service, bad)
    if service == "slack":
        p = json.loads(raw)
        assert "<" not in p["text"] and p["mrkdwn"] is False and p["parse"] == "none"
    if service == "discord":
        p = json.loads(raw)
        assert p["allowed_mentions"] == {"parse": []} and p["flags"] == 4
        assert "\\*b\\*" in p["content"] and "\\[a\\]" in p["content"]
    if service == "telegram":
        p = json.loads(raw)
        assert "parse_mode" not in p and p["link_preview_options"] == {"is_disabled": True}
        assert url.startswith("https://api.telegram.org/bot123456:")
    if service == "ntfy":
        assert not any(k.lower() in ("markdown", "x-markdown", "click", "actions") for k in headers)
        assert headers["Title"].isascii()


def test_no_ids_or_accounts_in_messages():
    row = {"event": "opened", "symbol": "ZEPH", "side": "long", "qty": 1, "entry": 10.0, "order_id": "ORD-77731",
           "stop_order_id": "STP-55519", "account_id": "ACC-90001", "connection": "demo-exchange", "at": 1}
    m = alerts.classify("trades.jsonl", row, "o", lambda: [])
    for amounts in (False, True):
        t = alerts.text_of(m, amounts, now=1)
        assert "77731" not in t and "55519" not in t and "90001" not in t


# ------------------------------------------------------------------ the still-alive ping

def test_ping_only_while_the_engine_loops_really_work(receiver):
    alerts.set_ping({"url": receiver["url"].replace("/hook/", "/ping/"), "allow_local": True})
    w = alerts.Worker()
    now = time.time()
    alerts.beat("reconcile")
    alerts.beat("poll")
    w.tick(now)
    assert len(receiver["got"]) == 1 and receiver["got"][0]["path"].startswith("/ping/")
    alerts._beats["reconcile"] = now - 1000            # the reconcile loop is stuck
    w.tick(now + alerts.PING_EVERY + 1)
    assert len(receiver["got"]) == 1 and w.st["ping"]["held_since"]
    t2 = now + alerts.PING_EVERY + 2
    alerts._beats.update(reconcile=t2, poll=t2)
    w.tick(t2)
    assert len(receiver["got"]) == 2


def test_reconcile_loop_beats_only_after_a_finished_round():
    """The beat is tied to real work: a reconcile round stuck on a venue read gives none."""
    from dashboard import dashboard as dash
    live = dash.Live(state.load_config())
    gate, rounds = threading.Event(), []

    def stuck():
        rounds.append(1)
        gate.wait(5)
        return []

    def one_round():
        if rounds:
            raise SystemExit      # ends the loop: left running, it would write into later tests' homes
        return []
    live.trader.reconcile = stuck              # on this test's own object, so nothing puts the real ones back
    live.trader.check_switch_off = one_round

    def loop():
        with contextlib.suppress(SystemExit):
            live.reconcile_loop()
    threading.Thread(target=loop, daemon=True).start()
    deadline = time.time() + 3
    while not rounds and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.1)
    assert "reconcile" not in alerts._beats            # stuck inside the round: no beat
    gate.set()
    deadline = time.time() + 3
    while "reconcile" not in alerts._beats and time.time() < deadline:
        time.sleep(0.01)
    assert "reconcile" in alerts._beats

    def end():   # the loop has no stop: end its thread at the next round, or it writes into later tests' homes
        raise SystemExit
    live.trader.check_switch_off = end


def test_engine_stuck_is_an_urgent_message(receiver):
    _add(receiver)
    w = _start_cursors()
    now = time.time()
    w.started = now - 5000
    alerts._beats.update(reconcile=now - 4000, poll=now)
    w.tick(now)
    assert any("Engine stuck" in t for t in _texts(receiver))


def test_venue_that_keeps_failing_is_urgent_once(receiver):
    _add(receiver)
    w = _start_cursors()
    now = time.time()
    state.write_json("checks.json", {"demo-exchange": {"ok": False, "checked_at": int(now - 900),
                                                       "error": f"boom {SECRET}"}})
    alerts._beats.update(reconcile=now, poll=now)
    w.tick(now)
    w.tick(now + 5)
    texts = _texts(receiver)
    assert sum("Venue not answering" in t for t in texts) == 1 and all(SECRET not in t for t in texts)


def test_daily_summary_once_at_the_set_time(receiver):
    _add(receiver, levels={"daily": True})
    _added_long_ago()
    alerts.set_daily("08:30")
    w = _start_cursors()
    lt = time.localtime()
    due = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 8, 30, 0, 0, 0, -1))
    alerts._beats.update(reconcile=due, poll=due)
    w.tick(due + 60)
    w.tick(due + 120)
    assert sum(t.startswith("Daily summary") for t in _texts(receiver)) == 1


# ------------------------------------------------------------------ the secret stays secret

@pytest.fixture
def page(receiver):
    from dashboard import dashboard as dash
    live = dash.Live(state.load_config())
    handler = type("H", (dash._Handler,), {"live": live, "token": "tok", "port": 0, "bind_host": "127.0.0.1"})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    seen = []

    def call(path, body=None, origin=True):
        req = urllib.request.Request(f"http://127.0.0.1:{handler.port}{path}",
                                     method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("X-Opentradingagents-Token", "tok")
        if origin:
            req.add_header("Origin", f"http://127.0.0.1:{handler.port}")
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read().decode()
                code = r.status
        except urllib.error.HTTPError as e:
            raw, code = e.read().decode(), e.code
        seen.append(raw)
        return code, json.loads(raw)
    call.seen = seen
    call.live = live
    yield call
    srv.shutdown()


def test_setup_is_page_only(page, receiver):
    code, res = page("/api/alerts/add", {"name": "phone", "service": "json", "url": receiver["url"],
                                         "allow_local": True}, origin=False)
    assert code == 403 and alerts._conf()["channels"] == {}
    parser = cli.build_parser()
    sub = next(a for a in parser._subparsers._group_actions[0].choices["alerts"]._actions if a.dest == "action")
    assert set(sub.choices) == {"status", "test", "on", "off", "levels", "daily"}
    flags = {o for a in parser._subparsers._group_actions[0].choices["alerts"]._actions for o in a.option_strings}
    assert flags <= {"-h", "--help", "--set"}


def test_secret_never_shown_anywhere(page, receiver, capsys, no_keychain):
    code, res = page("/api/alerts/add", {"name": "phone", "service": "slack", "url": receiver["url"],
                                         "allow_local": True})
    assert code == 200, res
    assert res["channels"][0]["masked"] == f"127.0.0.1 …{SECRET[-4:]}"
    page("/api/alerts/test", {"name": "phone"})
    receiver["mode"] = "500"
    page("/api/alerts/test", {"name": "phone"})
    page("/api/alerts/add", {"name": "phone", "service": "slack", "url": receiver["url"], "allow_local": True})
    page("/api/alerts/add", {"name": "bad", "service": "slack", "url": receiver["url"] + "/x y"})
    page("/api/alerts/set", {"name": "phone", "levels": {"trades": True}})
    page("/api/alerts/ping", {"url": receiver["url"] + "PING", "allow_local": True})
    page("/api/alerts")
    page("/api/state")
    # the worker, with a failing receiver and an address error it must hide
    w = _start_cursors()
    trader._journal("close_failed", symbol="ZEPH", connection="demo-exchange")
    w.tick()
    for args in (["alerts"], ["alerts", "test"], ["alerts", "test", "phone"], ["alerts", "off", "phone"],
                 ["alerts", "levels", "phone", "--set", "urgent"], ["alerts", "on", receiver["url"]]):
        try:
            cli.main(args)
        except SystemExit:
            pass
    out = capsys.readouterr()
    files = "".join(p.read_text(errors="replace") for p in state.home().rglob("*") if p.is_file())
    blob = "\n".join(page.seen) + out.out + out.err + files + json.dumps(w.st)
    assert SECRET not in blob and receiver["url"] not in blob
    assert no_keychain[alerts._secret_name("phone")]["url"] == receiver["url"]   # it is in the key store only
    assert SECRET not in state.config_path().read_text()


def test_telegram_token_masked_and_checked(monkeypatch):
    monkeypatch.setattr(alerts.socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("149.154.167.220", 443))])
    tok = "123456789:" + "Zq" * 18
    res = alerts.add_channel({"name": "tg", "service": "telegram", "token": tok, "chat_id": "-1001"})
    assert res["channels"][0]["masked"] == "api.telegram.org …" + tok[-4:]
    assert tok not in json.dumps(res) and tok not in (state.home() / alerts.FILE).read_text()
    with pytest.raises(alerts.AlertError):
        alerts.add_channel({"name": "tg2", "service": "telegram", "token": "nope", "chat_id": "1"})


def test_cli_levels_on_off_and_status(receiver, capsys):
    _add(receiver)
    cli.main(["alerts", "levels", "phone", "--set", "urgent,trades"])
    cli.main(["alerts", "off", "phone"])
    cli.main(["alerts"])
    out = capsys.readouterr().out
    last = json.loads(out[out.rindex('{\n  "says"'):])
    ch = last["channels"][0]
    assert ch["on"] is False and ch["levels"] == {"urgent": True, "decisions": False, "trades": True, "daily": False}
    assert "1 channel, 1 off" in last["says"]


# ------------------------------------------------------------------ what a review found

def _event(ev="kill_switch", **kw):
    with open(state.home() / "trades.jsonl", "a") as f:
        f.write(json.dumps({"at": int(time.time()), "event": ev, **({"on": True} if ev == "kill_switch" else {}), **kw}) + "\n")


def test_the_status_never_waits_for_a_slow_receiver(receiver, monkeypatch):
    """The engine loops build the page's snapshot, and the snapshot asks for this status."""
    monkeypatch.setattr(alerts, "TIMEOUT", 3)
    _add(receiver)
    w = _start_cursors()
    monkeypatch.setattr(alerts, "_worker", w)
    receiver["mode"] = "hang"
    _event()
    sending = threading.Thread(target=w.tick, daemon=True)
    sending.start()
    time.sleep(0.3)
    t0 = time.time()
    alerts.status()
    assert sending.is_alive() and time.time() - t0 < 0.2
    receiver["release"].set()
    sending.join(5)


def test_a_stop_in_the_middle_of_a_round_sends_nothing_twice(receiver, monkeypatch):
    _add(receiver)
    w = _start_cursors()
    _event()
    _event("open_unprotected", symbol="ZEPH")
    real, n = alerts._send, []

    def dies_on_the_second(*a, **k):
        n.append(1)
        if len(n) == 2:
            raise KeyboardInterrupt      # the process is stopped here
        return real(*a, **k)
    monkeypatch.setattr(alerts, "_send", dies_on_the_second)
    with pytest.raises(KeyboardInterrupt):
        w.tick()
    monkeypatch.setattr(alerts, "_send", real)
    alerts.Worker().tick()
    assert len(receiver["got"]) == 2 and len(set(_texts(receiver))) == 2


def test_waking_from_sleep_is_not_a_stuck_engine(receiver):
    _add(receiver)
    w = _start_cursors()
    t = time.time()
    for loop in alerts.ENGINE_LOOPS:
        alerts.beat(loop)
    w.tick(t)
    w.tick(t + 8 * 3600)                 # the computer slept: neither this nor the engine ran
    w.tick(t + 8 * 3600 + 3)
    assert receiver["got"] == []
    for s in range(6, alerts.STALL_ALERT_AFTER + alerts.BEAT_FRESH + 60, 30):
        w.tick(t + 8 * 3600 + s)         # awake, and the loops still do not finish a round
    assert len(receiver["got"]) == 1 and "Engine stuck" in _texts(receiver)[0]


def test_a_new_channel_gets_nothing_from_before_it_was_added(receiver):
    _add(receiver, "first")
    _start_cursors()
    alerts.remove_channel("first")
    _event(at=int(time.time()) - 60)
    _add(receiver, "second")
    alerts.Worker().tick()
    assert receiver["got"] == []
    _event()
    alerts.Worker().tick()
    assert len(receiver["got"]) == 1


def test_the_next_checked_address_is_tried_when_the_first_is_unreachable(receiver, monkeypatch):
    bad, good, dialled = ("::2", 443), ("127.0.0.1", receiver["port"]), []
    monkeypatch.setattr(alerts, "_resolve", lambda *a: [bad, good])

    class Dial(_PlainPinned):
        def connect(self):
            dialled.append(self._addr)
            if self._addr == bad:
                raise OSError("no route to host")
            super().connect()
    monkeypatch.setattr(alerts, "_connection", lambda h, p, a, t: Dial(h, p, a, t))
    alerts._send("https://receiver.example/x", b"{}", {}, True)
    assert dialled == [bad, good] and len(receiver["got"]) == 1


def test_a_private_address_behind_an_ipv6_gateway_is_refused():
    assert alerts.refused("64:ff9b::a9fe:a9fe", True) and alerts.refused("64:ff9b::7f00:1")
    assert alerts.refused("64:ff9b::808:808") is None


def test_every_change_to_a_channel_says_who_made_it(receiver, monkeypatch):
    monkeypatch.setenv("OPENTRADINGAGENTS_AGENT", "grokbot")
    _add(receiver)
    cli.main(["alerts", "off", "phone"])
    cli.main(["alerts", "levels", "phone", "--set", "none"])
    rows = [json.loads(x) for x in (state.home() / "journal.jsonl").read_text().splitlines()]
    mine = [r for r in rows if r["event"] == "alerts_channel" and r["action"] in ("off", "levels")]
    assert [r["action"] for r in mine] == ["off", "levels"] and all(r["source"] == "grokbot" for r in mine)


def test_an_overlong_line_is_passed_over_and_said_not_a_dead_end(receiver, monkeypatch):
    monkeypatch.setattr(alerts, "READ_LIMIT", 600)
    _add(receiver)
    _start_cursors()
    _event("failed", error="x" * 2000)          # more than three rounds long
    _event("open_unprotected", symbol="ZEPH")
    for _ in range(8):
        alerts.Worker().tick()                  # also across restarts
    texts = _texts(receiver)
    assert len(texts) == 2
    assert any("could not be read" in t for t in texts) and any("without a stop" in t for t in texts)


@pytest.mark.parametrize("tail", [b"", b"x"], ids=["ends-with-the-round", "ends-later"])
def test_a_line_of_about_one_round_loses_nothing_after_it(receiver, monkeypatch, tail):
    monkeypatch.setattr(alerts, "READ_LIMIT", 400)
    _add(receiver)
    _start_cursors()
    with open(state.home() / "trades.jsonl", "ab") as f:
        f.write(b"y" * 400 + tail + b"\n")
    _event()
    w = alerts.Worker()
    for _ in range(5):
        w.tick()
    assert sum("Everything stopped" in t for t in _texts(receiver)) == 1


def test_the_mask_never_gives_a_short_secret_away():
    assert alerts._mask("ntfy.sh", "/mytopic") == "ntfy.sh"
    assert alerts._mask("receiver.example", "/hooks/incoming/abc123") == "receiver.example"
    assert alerts._mask("receiver.example", "") == "receiver.example"
    assert alerts._mask("hooks.slack.com", "/services/T0/B0/" + "a" * 20 + "WXYZ") == "hooks.slack.com …WXYZ"
    assert "zq81kf03mdla92hf" not in alerts._mask("zq81kf03mdla92hfx.receiver.example", "/")


@pytest.mark.parametrize("start,delivered", [(b"HTTP/1.1 ", False), (b"HTTP/1.1 200 OK\r\nX: ", True)],
                         ids=["before-the-answer", "after-the-answer"])
def test_a_receiver_that_drips_is_cut_off(monkeypatch, start, delivered):
    monkeypatch.setattr(alerts, "TOTAL_TIMEOUT", 0.8)
    srv = socket.create_server(("127.0.0.1", 0))

    def drip():
        c, _ = srv.accept()
        try:
            c.sendall(start)
            for _ in range(100):               # always inside the read timeout, never finished
                c.sendall(b"a")
                time.sleep(0.1)
        except OSError:
            pass
    threading.Thread(target=drip, daemon=True).start()
    t0 = time.time()
    url = f"https://127.0.0.1:{srv.getsockname()[1]}/x"
    if delivered:
        alerts._send(url, b"{}", {}, True)     # it said 200: sending again would repeat the message
    else:
        with pytest.raises(alerts._Delivery) as e:
            alerts._send(url, b"{}", {}, True)
        assert e.value.retry and "in time" in e.value.words
    srv.close()
    assert time.time() - t0 < 3


def test_one_bad_receiver_gets_one_try_a_round(receiver, monkeypatch):
    _add(receiver, "bad")
    w = _start_cursors()
    receiver["mode"], n, real = "500", [], alerts._send
    monkeypatch.setattr(alerts, "_send", lambda *a, **k: (n.append(1), real(*a, **k)))
    for i in range(5):
        _event("open_unprotected", symbol=f"M{i}")
    w.tick()
    assert len(n) == 1 and len(w.st["queue"]) == 5


@pytest.mark.parametrize("bare,has,hasnt", [(True, "NO stop", "stays"), (False, "stays at the venue", "NO stop"),
                                            (None, "Check it and its stop", "stays")])
def test_a_failed_close_never_claims_a_stop_that_is_not_there(bare, has, hasnt):
    row = {"at": int(time.time()), "event": "close_failed", "symbol": "ZEPH", "attempts": 6,
           **({} if bare is None else {"unprotected": bare})}
    text = " ".join(alerts.classify("trades.jsonl", row, "x")["lines"])
    assert has in text and hasnt not in text
