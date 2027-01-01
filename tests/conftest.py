import math
import os
import socket
import tempfile

import textwrap
import threading

import pytest

# Before the app is imported: whatever a test undoes, it falls back to this empty folder and never to
# the real ~/.opentradingagents of the person who runs the tests.
os.environ["OPENTRADINGAGENTS_HOME"] = tempfile.mkdtemp(prefix="opentradingagents-tests-")


# No test reaches a computer other than this one. The suite talks to its own dashboard server over
# loopback (the ``api`` fixture binds 127.0.0.1), so loopback is allowed; every other address is
# refused at ``socket.connect``, the one choke point every HTTP client (urllib, ccxt's requests,
# the providers) passes through. A test that reaches Phoenix, Binance or Fortell therefore fails
# loudly, with a message that says to give it a stand-in, instead of quietly hitting the real
# service, pacing on its rate limit or flaking when the network is down. Installed once, at import,
# so it covers every test and every thread they start.
#
# This guards THIS process only. A test that shells out (``subprocess``) starts a new process the
# patch does not reach; none in this suite fetches over the network that way, but a future one
# would not be caught here.
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "0.0.0.0", "::"}


def _is_on_this_computer(address) -> bool:
    """True when ``address`` is loopback (or not an IP address at all, e.g. an AF_UNIX path, which
    is already on this computer). Only AF_INET/AF_INET6 destinations are ever refused."""
    host = address[0] if isinstance(address, tuple) and address else address
    if not isinstance(host, str):
        return True
    host = host.strip("[]")
    return host in _LOOPBACK_HOSTS or host.startswith("127.")


def _network_guard(real):
    def guarded(self, address, *args, **kwargs):
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_on_this_computer(address):
            raise AssertionError(
                f"a test tried to reach the network at {address!r}. Off-computer addresses are "
                f"refused in the test process (tests/conftest.py); give the test a stand-in for "
                f"the fetch instead.")
        return real(self, address, *args, **kwargs)
    return guarded


socket.socket.connect = _network_guard(socket.socket.connect)      # type: ignore[assignment]
socket.socket.connect_ex = _network_guard(socket.socket.connect_ex)  # type: ignore[assignment]

from dashboard import state  # noqa: E402


@pytest.fixture(autouse=True)
def phoenix_budget():
    """Phoenix's shared token bucket is process-global, so without this a drained bucket from
    one test would make the next test's calls sleep in real time. Swap in a non-blocking
    bucket for the suite and clear the in-memory price/forming state and request counter; the
    bucket's pacing is proven on its own in test_phoenix_poll_budget. The Yahoo and Binance
    buckets are process-global the same way, so they are swapped too (their pacing is proven
    in test_pooled)."""
    from dashboard import data, reqbudget
    from dashboard.providers import phoenix, yahoo
    phoenix._bucket = reqbudget.TokenBucket(1e9, 1e9)
    yahoo._bucket = reqbudget.TokenBucket(1e9, 1e9)
    data._binance_bucket = reqbudget.TokenBucket(1e9, 1e9)
    phoenix._reset_state()
    yield
    phoenix._reset_state()


@pytest.fixture(autouse=True)
def no_absence_waits(monkeypatch):
    """After a close order an adapter confirms the position is gone with one more fresh read,
    ABSENT_GAP_SECONDS later (``BaseAdapter.confirm_closed``). The read still happens in the
    tests; only the real wait is skipped. tests/test_close_confirm.py checks it is asked for."""
    from dashboard.adapters import BaseAdapter
    monkeypatch.setattr(BaseAdapter, "_absence_sleep", lambda self, seconds: None)


@pytest.fixture(autouse=True)
def no_real_agent(monkeypatch, tmp_path_factory):
    """No test ever asks a real AI: only a stand-in program in the tests' own temporary folder is
    found, and starting anything else but Python itself is an error."""
    import sys

    from dashboard import agent_program
    base = os.path.realpath(str(tmp_path_factory.getbasetemp())) + os.sep
    find, run = agent_program.find, agent_program.run

    def only_ours():
        got = find()
        return got if got and os.path.realpath(got["path"]).startswith(base) else None

    def guarded(cmd, *a, **k):
        if cmd[0] != sys.executable and not os.path.realpath(cmd[0]).startswith(base):
            raise AssertionError(f"a test tried to start the real {cmd[0]}")
        return run(cmd, *a, **k)
    monkeypatch.setattr(agent_program, "INSTALL_DIRS", ())
    monkeypatch.setattr(agent_program, "find", only_ours)
    monkeypatch.setattr(agent_program, "run", guarded)


@pytest.fixture(autouse=True)
def no_real_tunnel(monkeypatch, tmp_path_factory):
    """No test ever opens a public tunnel: the usual install folders are not searched, and a
    cloudflared outside the tests' own temporary folder is an error instead of being started."""
    from dashboard import remote
    base = os.path.realpath(str(tmp_path_factory.getbasetemp()))
    real = remote.Tunnel._try

    def only_a_stand_in(self, protocol):
        if not os.path.realpath(self.exe).startswith(base + os.sep):
            raise AssertionError(f"a test tried to start the real {self.exe}")
        return real(self, protocol)

    monkeypatch.setattr(remote, "INSTALL_DIRS", ())
    monkeypatch.setattr(remote.Tunnel, "_try", only_a_stand_in)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_secrets: run the real secrets functions (with a fake "
                                       "`security` tool of the test's own); every other test gets an "
                                       "in-memory key store")
    config.addinivalue_line("markers", "no_per_trade_choice: start with the per-trade loss NOT yet "
                                       "chosen, to exercise the go-live gate; by default a test acts "
                                       "as an account that already chose it (see per_trade_chosen).")


@pytest.fixture(autouse=True)
def no_keychain(request, monkeypatch):
    """No test ever reaches the macOS Keychain or a key file: secrets.save, load and delete
    are an in-memory store for every test. A test that checks those functions themselves is
    marked ``real_secrets`` and replaces ``subprocess.run`` with its own fake instead."""
    from dashboard import secrets
    if request.node.get_closest_marker("real_secrets"):
        return {}
    store = {}
    monkeypatch.setattr(secrets, "save", lambda n, s: store.__setitem__(n, dict(s)))
    monkeypatch.setattr(secrets, "load", lambda n: dict(store[n]) if n in store else None)
    monkeypatch.setattr(secrets, "delete", lambda n: store.pop(n, None))
    return store


@pytest.fixture(autouse=True)
def strat_home(tmp_path, monkeypatch):
    home = tmp_path / ".opentradingagents"
    monkeypatch.setenv("OPENTRADINGAGENTS_HOME", str(home))
    home.mkdir(parents=True, exist_ok=True)
    # trading is blocked until a total loss limit is chosen; tests choose one
    (home / "config.yaml").write_text("limits:\n  max_total_loss_usd: 1000.0\n")
    return home


@pytest.fixture(autouse=True)
def per_trade_already_chosen(request, strat_home):
    """Live cannot start until the user has chosen their per-trade loss on the dashboard
    (deployments.go_live / state.per_trade_chosen), the same way the floor must be chosen. Just as
    strat_home writes a default floor so most tests are not blocked by it, record the per-trade
    choice by default so most tests act as an account that is already set up to trade. A test that
    exercises the gate itself is marked ``no_per_trade_choice`` and starts without it."""
    if request.node.get_closest_marker("no_per_trade_choice"):
        return
    from dashboard import state
    prof = state.read_json("profile.json", {})
    answered = list(prof.get("answered", []))
    if "risk_per_trade_usd" not in answered:
        answered.append("risk_per_trade_usd")
    prof["answered"] = answered
    state.write_json("profile.json", prof)


@pytest.fixture(autouse=True)
def never_a_real_home(strat_home):
    """No test reads or writes an app home outside the computer's temporary folders. A guard of its own,
    outside the test's monkeypatch, so ``monkeypatch.undo()`` or ``delenv`` in a test cannot lift it."""
    real_home = state.home
    allowed = [os.path.realpath(p) + os.sep for p in (tempfile.gettempdir(), str(strat_home.parent.parent))]
    mp = pytest.MonkeyPatch()

    def guarded():
        p = os.path.realpath(os.environ.get("OPENTRADINGAGENTS_HOME") or str(state.Path.home() / ".opentradingagents"))
        if not any((p + os.sep).startswith(a) for a in allowed):
            raise AssertionError(f"a test reached an app home outside a temporary folder: {p}")
        return real_home()
    mp.setattr(state, "home", guarded)
    yield
    mp.undo()


def make_candles(n=400, start=100.0, tf_ms=3_600_000, wave=True):
    out, price = [], start
    for i in range(n):
        drift = 0.6 * math.sin(i / 15.0) if wave else 0.1
        o = price
        c = max(1.0, o + drift)
        out.append({"ts": i * tf_ms, "open": o, "high": max(o, c) + 0.5, "low": min(o, c) - 0.5,
                    "close": c, "volume": 1.0})
        price = c
    return out


@pytest.fixture
def candles():
    return make_candles()


@pytest.fixture
def strategy_factory(tmp_path, monkeypatch):
    """Create a throwaway strategy folder from a signal body."""
    def make(name="t-strategy", body="return {'action': 'hold'}", mode="algo", risk=None, lookback=50,
             skill=False, extra="", extra_front=""):
        folder = tmp_path / "strategies" / name
        folder.mkdir(parents=True)
        risk = risk or {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
        risk_yaml = "\n".join(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}" for k, v in risk.items())
        (folder / "strategy.md").write_text(
            f"---\nname: {name}\nmode: {mode}\nmarkets: [TESTUSDT]\ntimeframe: 1h\nlookback: {lookback}\n"
            f"params: {{}}\nrisk:\n{risk_yaml}\n{extra_front}---\n\nA throwaway strategy for the tests.\n")
        (folder / "signal.py").write_text(
            textwrap.dedent(extra) + "\ndef generate(candles, params, position):\n    " + body + "\n")
        if skill:
            (folder / "SKILL.md").write_text("# review\n")
        monkeypatch.setenv("OPENTRADINGAGENTS_PATH", str(tmp_path / "strategies"))
        from dashboard.spec import load_strategy
        return load_strategy(folder)
    return make


@pytest.fixture
def built(strategy_factory):
    """A runnable strategy that exists only for this test. The repo ships ideas, not code,
    so nothing here may depend on a repo strategy having a signal.py."""
    return strategy_factory(name="a-built-one")


@pytest.fixture
def api():
    """The dashboard's own HTTP server, so the page's endpoints are tested as the page
    reaches them rather than as Python calls."""
    import json as _json
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    from dashboard import dashboard as dash

    live = dash.Live(state.load_config())
    handler = type("H", (dash._Handler,), {"live": live, "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{handler.port}"

    def call(path, body=None, page=True):
        req = urllib.request.Request(
            base + path, method="POST" if body is not None else "GET",
            data=_json.dumps(body).encode() if body is not None else None)
        req.add_header("X-Opentradingagents-Token", "tok")
        if body is not None and page:   # page=False: a script that only holds the token
            req.add_header("Origin", base)   # as a browser sends with every POST
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, _json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, _json.loads(e.read())

    yield call
    srv.shutdown()


@pytest.fixture(autouse=True)
def no_remembered_keys():
    """The exact key values one test\x27s adapters held are forgotten before the next test."""
    from dashboard import secret_scan
    secret_scan._EXACT.clear()
    yield
    secret_scan._EXACT.clear()


@pytest.fixture(autouse=True)
def paper_progress_done(monkeypatch):
    """A state read starts the paper replay on its own thread. It is waited for before the
    test's environment is undone, so it never reads or writes another home."""
    yield
    for t in threading.enumerate():
        if t.name == "paper-progress":
            t.join(10)


@pytest.fixture(autouse=True)
def no_funding_network(monkeypatch):
    """No test reads funding history from the network: every reader fails as a venue with no
    history would, so a run falls back to its stated typical rate. A test that wants rows passes
    them to ``funding.events_for(fetch=...)`` or puts its own reader in ``funding.READERS``."""
    from dashboard import funding

    def offline(*a, **k):
        raise ValueError("no network in tests")

    monkeypatch.setattr(funding, "READERS", {k: (offline, *v[1:]) for k, v in funding.READERS.items()})
