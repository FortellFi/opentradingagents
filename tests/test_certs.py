"""A certificate this computer cannot verify, told in plain words (dashboard/certs.py).

The errors are real ones: a TLS server on this computer shows a certificate made for these tests
(tests/fixtures/certs), and Python's own check refuses it. Nothing here reaches a venue."""
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from dashboard import certs, cli, dashboard, data, entry_retry, paper, practice, screen, sources, state, trader
from dashboard.adapters import AdapterError, NoFillError, ProtectionError, UnknownOrderError, fortell, orders

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "certs"
KEY = "sample-key-0123456789"


class Site(BaseHTTPRequestHandler):
    got = []

    def do_GET(self):
        self.got.append((self.path, dict(self.headers)))
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_POST = do_GET

    def log_message(self, *a):
        pass


@pytest.fixture
def site(monkeypatch):
    """``start(name, trusted)``: a TLS server showing ``name``.pem; its https address. The test's own
    process trusts the tests' CA only when ``trusted``."""
    up = []
    Site.got = []

    def start(name, trusted=True):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(FIX / f"{name}.pem"), str(FIX / "server.key"))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        srv.handle_error = lambda *a: None      # the client hangs up in the middle of the handshake
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        up.append(srv)
        ca = str(FIX / ("ca.pem" if trusted else "other-name.pem"))
        # the same full check as always, with this file in place of the computer's own certificates
        monkeypatch.setattr(ssl, "_create_default_https_context", lambda: ssl.create_default_context(cafile=ca))
        monkeypatch.setattr(urllib.request, "_opener", None)   # it keeps the certificates it read first
        return f"https://localhost:{srv.server_address[1]}"
    yield start
    for srv in up:
        srv.shutdown(), srv.server_close()


def refused(url):
    with pytest.raises(urllib.error.URLError) as e:
        urllib.request.urlopen(url, timeout=10)
    return e.value


CASES = [("expired", True, "expired"), ("early", True, "early"), ("other-name", True, "name"),
         ("self-signed", True, "issuer"), ("good", False, "issuer")]


@pytest.mark.parametrize("name, trusted, kind", CASES)
def test_what_python_reports_is_told_apart(site, name, trusted, kind):
    e = refused(site(name, trusted))
    c = certs.problem(e)
    assert isinstance(c, ssl.SSLCertVerificationError) and certs.kind(c) == kind
    del c.verify_code                                    # an error that carries only its text
    assert certs.kind(c) == kind
    said = certs.say(e)
    assert "_ssl.c" not in said and "SSL" not in said and "Most likely" in said
    assert "Open the site in a browser on another device" in said
    assert said.endswith("Nothing was sent on this connection: the certificate is checked first.")
    assert Site.got == []


def test_the_control_a_good_certificate_is_answered(site):
    url = site("good")
    assert urllib.request.urlopen(url, timeout=10).status == 200 and len(Site.got) == 1


def test_each_kind_says_its_own_next_step(site):
    say = {k: certs.say(refused(site(n, t))) for n, t, k in CASES}
    for k in ("expired", "early"):
        assert "date on this computer is wrong" in say[k] and "date and time to automatic" in say[k]
        assert "update the system and Python" in say[k] and "VPN" not in say[k]
    assert "as expired" in say["expired"] and "as not valid yet" in say["early"]
    assert "missing or old, or a VPN, an antivirus or an office network" in say["issuer"]
    assert "reached another server" in say["name"] and "Check the network" in say["name"]
    for text in say.values():   # the check is never something to switch off
        assert not any(w in text.lower() for w in ("turn off", "switch off", "disable", "ignore", "skip", "\u2014", "\u2022"))


def test_the_install_step_is_named_only_for_python_org_on_a_mac(site, monkeypatch):
    e, old = refused(site("good", trusted=False)), refused(site("expired"))
    step = "Install Certificates.command"
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "base_prefix", "/Library/Frameworks/Python.framework/Versions/3.12")
    assert step in certs.say(e) and step not in certs.say(old)
    monkeypatch.setattr(sys, "base_prefix", "/opt/homebrew/opt/python@3.12/Frameworks/Python.framework/Versions/3.12")
    assert step not in certs.say(e)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "base_prefix", "/usr")
    assert step not in certs.say(e)


# ------------------------------------------------------------------ connecting

@pytest.fixture
def post():
    """The dashboard's own server, asked as the page asks it."""
    class L:
        cfg = state.load_config()
        trader = trader.Trader(cfg)

        def __getattr__(self, name):
            return lambda *a, **k: None
    handler = type("H", (dashboard._Handler,), {"live": L(), "token": "tok"})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{handler.port}"

    def send(path, body):
        head = {"X-Opentradingagents-Token": "tok", "Content-Type": "application/json", "Origin": base}
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, json.dumps(body).encode(), head),
                                        timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    yield send
    srv.shutdown(), srv.server_close()


@pytest.mark.parametrize("name, trusted, words", [
    ("expired", True, "reads the site's security certificate as expired"),
    ("good", False, "cannot confirm who issued the site's security certificate"),
    ("other-name", True, "has a security certificate for another name")])
def test_connecting_says_it_in_plain_words_and_the_key_stays_here(site, post, monkeypatch, name, trusted, words):
    monkeypatch.setattr(fortell, "BASE", site(name, trusted))
    code, res = post("/api/connections/add", {"name": "demo", "kind": "fortell", "exchange": "fortell",
                                              "testnet": False, "api_key": KEY, "max_total_loss_usd": 50})
    assert code == 400 and words in res["error"]
    assert res["error"].endswith("Your key was not sent on this connection: the certificate is checked first.")
    assert "practice keys" not in res["error"] and "/whoami" not in res["error"] and "_ssl" not in res["error"]
    assert "GET /whoami failed" in res["technical"] and "CERTIFICATE_VERIFY_FAILED" in res["technical"]
    assert " ".join(x["text"] for x in res["steps"]) == res["error"]
    assert KEY not in json.dumps(res) and Site.got == []          # true, not only said
    assert state.read_json(trader.CONNECTIONS, {}) == {}


def test_the_control_with_a_good_certificate_the_key_is_sent(site, post, monkeypatch):
    monkeypatch.setattr(fortell, "BASE", site("good"))
    code, res = post("/api/connections/add", {"name": "demo", "kind": "fortell", "exchange": "fortell",
                                              "testnet": False, "api_key": KEY, "max_total_loss_usd": 50})
    assert Site.got[0][1]["Authorization"] == f"Bearer {KEY}"
    assert code == 400 and "technical" not in res and "scope" in res["error"]   # any other refusal is as it was


def test_the_card_of_a_connection_says_it_too(site, monkeypatch):
    e = refused(site("expired"))
    t = trader.Trader(state.load_config())
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fake", "exchange": "demo-exchange", "testnet": True}})

    def fails(self, *a):
        raise AdapterError(f"Demo GET /account failed: {e}") from e
    monkeypatch.setattr(trader.Trader, "adapter", lambda self, n: type("A", (), {"accounts": fails, "position": fails})())
    out = dashboard.finish_setup(t, "demo", state.load_config())
    assert "as expired" in out["account_error"] and "CERTIFICATE_VERIFY_FAILED" in out["account_technical"]
    err = AdapterError(f"Demo GET /account failed: {e.reason}")
    err.__cause__ = e
    assert "as expired" in dashboard.live_accounts._msg(err, "demo")


# ------------------------------------------------------------------ every venue and price source

def _adapters():
    from dashboard.adapters import bullet, imperial, jupiter_perps, pacifica, phoenix

    def bare(cls, **kw):
        a = cls.__new__(cls)
        a.__dict__.update(kw)
        return a
    rpc = {"rpc_url": f"https://rpc.example/?api-key={KEY}"}
    return {
        "fortell": lambda: bare(fortell.Adapter, key=KEY)._call("GET", "/whoami"),
        "imperial": lambda: bare(imperial.Adapter)._request("GET", "/x", auth=False),
        "pacifica": lambda: bare(pacifica.Adapter)._api("GET", "/x"),
        "phoenix": lambda: bare(phoenix.Adapter)._api("GET", "/x"),
        "phoenix rpc": lambda: bare(phoenix.Adapter, **rpc)._rpc("getSlot", []),
        "jupiter": lambda: bare(jupiter_perps.Adapter)._api("GET", "x"),
        "jupiter rpc": lambda: bare(jupiter_perps.Adapter, **rpc)._rpc("getSlot", []),
        "bullet": lambda: bare(bullet.Adapter)._get("/x"),
    }


def _sources():
    from dashboard.providers import (binance_futures, fortell as pf, hyperliquid, jupiter_perps as pj, pacifica as pp,
                                     phoenix as ph, polite, yahoo)
    from dashboard import reqbudget, secrets
    b = reqbudget.TokenBucket(1e9, 1e9)
    secrets.save("demo", {"api_key": KEY})
    return {
        "binance": lambda: data.fetch_binance("ZEPHUSDT", "1h", 5),
        "binance futures": lambda: binance_futures._get("/x", {}, b, 5),
        "fortell": lambda: pf._request("https://x.example", {}, "markets"),
        "hyperliquid": lambda: hyperliquid._post({}),
        "jupiter": lambda: pj._fetch("m", "1h", 5, 0),
        "pacifica": lambda: pp._fetch("https://x.example"),
        "phoenix": lambda: ph._fetch("https://x.example"),
        "yahoo": lambda: yahoo._fetch("ZEPH", 0, 1),
        "sec, treasury and calendars": lambda: polite.get("https://x.example/", source="demo", allow_hosts=("x.example",),
                                                             headers={}, bucket=b),
        "screener": lambda: screen._hl_meta(""),
    }


@pytest.mark.parametrize("which", ["adapters", "sources"])
def test_one_place_covers_every_venue_and_source(site, monkeypatch, which):
    """No adapter knows about it: each raises what it always raised, and the words come from certs.py."""
    from dashboard.providers import fortell as pf, polite
    bad = refused(site("expired"))
    calls = _adapters() if which == "adapters" else _sources()

    def urlopen(*a, **k):
        raise urllib.error.URLError(bad.reason)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(pf, "_key", lambda: KEY)
    monkeypatch.setattr(polite, "_opener", type("O", (), {"open": staticmethod(urlopen)}))
    for name, call in calls.items():
        with pytest.raises(Exception) as e:
            call()
        assert certs.problem(e.value), f"{name}: {e.value!r}"
        said = certs.fields(e.value, [KEY], key=True)
        assert "as expired" in said["error"] and "_ssl" not in said["error"], name
        assert "CERTIFICATE_VERIFY_FAILED" in said["technical"] and KEY not in json.dumps(said), name


def test_ccxt_whose_text_names_only_the_address(site):
    """CCXT raises from ``requests``, which keeps the real error inside ``args`` and ``reason``."""
    bad = refused(site("good", trusted=False)).reason
    inner = Exception("Max retries exceeded")
    inner.reason = Exception(bad)
    net = OSError(inner)
    try:
        try:
            raise type("ExchangeError", (Exception,), {})(f"demo GET https://api.example/v1?key={KEY}&sig=abc") from net
        except Exception as e:  # noqa: BLE001 - as ccxt_connector does
            raise AdapterError(f"Demo: balance failed: {e}") from e
    except AdapterError as e:
        said = certs.fields(e, key=True)
    assert "cannot confirm who issued" in said["error"] and "https://" not in said["error"]
    assert "CERTIFICATE_VERIFY_FAILED" in said["technical"] and "api.example" in said["technical"]
    assert KEY not in said["technical"] and "sig=" not in said["technical"]


def test_reads_that_list_what_failed_say_it_in_a_few_words(site, monkeypatch):
    bad = refused(site("expired"))

    def load(*a, **k):
        raise ValueError(f"Demo candles failed: {bad}") from bad
    monkeypatch.setattr(data, "load", load)
    with pytest.raises(ValueError) as e:
        data.load_many("binance", ["ZEPH", "NODE"], "1h", 100)
    assert str(e.value).endswith(f"ZEPH: {certs.SHORT['expired']}; NODE: {certs.SHORT['expired']}")
    monkeypatch.setattr(sources, "_TESTS", {**sources._TESTS, "us-treasury": load})
    monkeypatch.setattr(sources, "settings_for", lambda sid: {"on": True, "contact": "x"})
    res = sources.test("us-treasury")
    assert res["ok"] is False and "as expired" in res["error"] and "CERTIFICATE_VERIFY_FAILED" in res["technical"]
    monkeypatch.setattr(cli, "cmd_active", load)
    out = io.StringIO()
    with redirect_stdout(out), pytest.raises(SystemExit) as code:
        cli.main(["active"])
    told = json.loads(out.getvalue())
    assert code.value.code == 2 and "as expired" in told["error"] and "_ssl" in told["technical"]


# ------------------------------------------------------------------ orders are decided as before

def test_what_an_order_came_to_is_never_reworded(site):
    bad = refused(site("expired"))
    for cls in (UnknownOrderError, ProtectionError, NoFillError):
        try:
            raise cls("the reply was lost. It may be live, with no stop: check the venue") from bad
        except AdapterError as e:
            err = e
        assert certs.problem(err) is None
        assert certs.fields(err) == {"error": "the reply was lost. It may be live, with no stop: check the venue"}
        wrapped = trader.TradeError(f"not done: {err}")
        wrapped.__cause__ = err
        assert certs.say(wrapped) == str(wrapped)

    def find():
        raise AdapterError(f"Demo GET /orders failed: {bad}") from bad
    with pytest.raises(UnknownOrderError) as e:
        sent = AdapterError(f"Demo POST /orders failed: {bad}")
        orders.LOOKUP_WAIT, was = 0, orders.LOOKUP_WAIT
        try:
            orders.settle(find, sent, "the entry")
        finally:
            orders.LOOKUP_WAIT = was
    assert "It was not sent again" in certs.say(e.value) and certs.say(e.value) == str(e.value)


def test_wording_an_error_changes_nothing_an_order_is_decided_by(site):
    bad = refused(site("expired"))
    err = AdapterError(f"Demo POST /orders failed: {bad}")
    err.__cause__ = bad
    before = (str(err), dict(err.__dict__), orders.ambiguous(err), entry_retry.passing(err),
              entry_retry.classify(err, True), entry_retry.classify(err, False))
    assert before[2:] == (True, True, "retry", "unsure")          # as on every version before this one
    certs.fields(err, key=True), certs.brief(err)
    assert (str(err), dict(err.__dict__), orders.ambiguous(err), entry_retry.passing(err),
            entry_retry.classify(err, True), entry_retry.classify(err, False)) == before


# ------------------------------------------------------------------ what is left alone

def test_wording_an_error_loads_no_adapter_and_no_key_store():
    """Paper, the daily review and Auto ideas word their errors here too, and must stay apart from trading."""
    code = ("import sys, ssl\nfrom dashboard import certs\n"
            "e = ssl.SSLCertVerificationError(1, 'certificate has expired')\nassert certs.fields(e)['steps']\n"
            "print([m for m in sys.modules if m in ('dashboard.adapters', 'dashboard.secrets', 'dashboard.trader')])")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=str(ROOT),
                       env={**os.environ, "PYTHONPATH": str(ROOT)})
    assert r.stdout.strip() == "[]", r.stdout + r.stderr


@pytest.mark.parametrize("kind", [UnknownOrderError, ProtectionError, NoFillError])
def test_what_an_order_came_to_is_never_reworded(kind):
    e = kind("it may be live, with no stop")
    e.__cause__ = ssl.SSLCertVerificationError(1, "certificate has expired")
    assert certs.problem(e) is None and certs.fields(e) == {"error": "it may be live, with no stop"}


def test_what_the_rest_of_a_message_says_is_kept(site):
    bad = refused(site("other-name"))
    read = AdapterError(f"Demo GET /x failed: {bad}")
    read.__cause__ = bad
    e = trader.TradeError(f"the venue did not say (it could not be read: {read}), so nothing was changed. Try again")
    e.__cause__ = read
    assert certs.say(e) == ("the venue did not say (it could not be read: the site that answered has a security "
                            "certificate for another name), so nothing was changed. Try again")


def test_any_other_error_is_shown_as_it_was():
    http = urllib.error.HTTPError("https://x.example", 500, "x", {}, io.BytesIO(b""))
    text = "Demo GET /x failed (500): [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired"
    err = AdapterError(text)       # the venue answered with these words: it was reached, and the key was sent
    err.__cause__ = http
    assert certs.fields(err, key=True) == {"error": text}
    for e in (ssl.SSLError("handshake failure"), TimeoutError("timed out"), ValueError("x" * 500), OSError(28, "full")):
        assert certs.fields(e, limit=200) == {"error": str(e)[:200]}
    loop = ValueError("a")
    loop.__cause__, other = ValueError("b"), loop
    loop.__cause__.__cause__ = other
    assert certs.say(loop) == "a"


def test_a_practice_run_says_it(site, monkeypatch):
    bad = refused(site("expired"))
    monkeypatch.setattr(practice, "_secret_values", lambda tr, c: [])
    err = AdapterError(f"Demo GET /x failed: {bad}")
    err.__cause__ = bad
    out = practice._could_not_check({"checks": []}, None, "demo", err, "the account could not be read")
    assert "as expired" in out["says"] and "Your key was not sent" in out["says"]


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")
def test_the_page_shows_the_parts_and_folds_the_technical_text(site):
    static = Path(dashboard.__file__).parent / "static"
    lifted = re.search(r"export function toldSteps.*?\n}\n", (static / "trading.js").read_text(), re.S).group(0)
    util = re.sub(r"^import .*;$", "", (static / "util.js").read_text(), flags=re.M)
    said = certs.fields(AdapterError("Demo <b>GET</b> /x failed"), key=True)
    err = AdapterError("Demo <b>GET</b> /x failed")
    err.__cause__ = refused(site("expired"))
    told = certs.fields(err, key=True)
    js = (f"{util}\n{lifted}\nprocess.stdout.write(JSON.stringify([toldHTML({json.dumps(told)}, 'Not connected'), "
          f"toldHTML({json.dumps(said)}, 'Not connected'), toldHTML(undefined, 'x')]))")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out, other, none = json.loads(r.stdout)
    assert other == none == ""                         # any other error stays the one line it was
    assert [out.count(f"<dt>{x}</dt>") for x in ("Why", "Do this", "Check", "Your key")] == [1] * 4
    fold = out.index("<details")
    assert "as expired" in out[:fold] and "CERTIFICATE_VERIFY_FAILED" in out[fold:] and " open" not in out[fold:fold + 40]
    assert "CERTIFICATE_VERIFY_FAILED" not in out[:fold] and "<b>GET" not in out
