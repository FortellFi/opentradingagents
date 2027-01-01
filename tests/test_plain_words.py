"""Plain words for errors and refusals (dashboard/plain_words.py): the sentences, the hostile and
boundary inputs, the payload contract (same field, plain sentence, ``detail`` beside it), the
event stream and the CLI, and that nothing on disk is rewritten. No venue is called."""
import inspect
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from dashboard import plain_words as pw
from dashboard import state, trader
from dashboard import dashboard as dash
from dashboard.adapters import fortell

STOPPED = ('Fortell POST /perps/open failed (422): {"error":"New Perps positions are stopped now. Existing '
           'positions can still be closed.","code":"entries_stopped","ledger":"challenge"}')
NO_CHALLENGE = ('Fortell GET /perps/positions failed (422): {"error":"This wallet has no active Perps evaluation. '
                'Start one on fortell.finance.","code":"no_challenge","ledgers":{"challenge":{"active":false},'
                '"funded":{"seat":null}}}')


@pytest.mark.parametrize("raw,want", [
    (STOPPED, "Fortell paused new positions. No order was placed."),
    (NO_CHALLENGE, "No active account on Fortell. Start a new one there."),
    ("this trade could lose $4.14 at its stop, but only $3.71 is left on demo",
     "Not enough room: this trade needs $4.14, only $3.71 is left."),
    ("open trades could lose $2.00 at their stops and this one $1.50 more; with a 10% allowance for stops "
     "filling late that is $3.85, but nothing is left on demo",
     "Not enough room: this trade needs $3.85, nothing is left."),
    ("this trade would be $7.01, under Fortell's minimum of $7.13", "Too small: $7.01 is under the $7.13 minimum."),
    ("Fortell has rate-limited this key until 21:30; not calling it until then",
     "Fortell asked us to slow down. No calls until 21:30."),
    ("Fortell GET /perps/positions failed: <urlopen error timed out>", "Could not reach Fortell."),
    ('binance {"code":-2019,"msg":"Margin is insufficient."}', "Binance said: Margin is insufficient."),
])
def test_the_sentences(raw, want):
    assert pw.plain(raw) == want
    assert len(want) < 90


def test_a_status_says_it_tries_again_a_row_does_not():
    rate = "Fortell has rate-limited this key until 21:30; not calling it until then"
    assert pw.plain(rate, status_view=True) == "Fortell asked us to slow down. Trying again at 21:30."
    net = "Fortell GET /perps/positions failed: <urlopen error timed out>"
    assert pw.plain(net, status_view=True) == "Could not reach Fortell. Trying again."
    assert "Trying again" not in pw.fields({"event": "failed", "error": net})["error"]
    assert "Trying again" in pw.fields({"error": net, "as_of": 1})["error"]


def test_an_order_is_said_not_placed_only_for_the_answer_to_that_order():
    other = STOPPED.replace("POST /perps/open", "GET /perps/markets")
    assert pw.plain(other) == "Fortell paused new positions."
    for raw in ("Fortell GET /perps/positions failed (503): oops", NO_CHALLENGE,
                "Fortell GET /x failed: <urlopen error timed out>"):
        low = pw.plain(raw).lower()
        assert "placed" not in low and "sent" not in low


@pytest.mark.parametrize("raw", [
    'Fortell GET /x failed (418): {"weird":{"nested":[1,2,{"deep":"x"}]}}',
    '{"code": 7, "data": [1, 2]}',
    "AdapterError: {\"a\": 1}",
    "Traceback (most recent call last):\n  File \"x.py\", line 1\nKeyError: 'equityUsd'",
    'Fortell GET /x failed (422): {"error":"' + "x" * 5000,
])
def test_never_raw_json_and_never_long(raw):
    out = pw.plain(raw)
    assert "{" not in out and "}" not in out and '":' not in out and "Traceback" not in out
    assert len(out) < 120


def test_an_unknown_error_gets_the_safe_sentence():
    assert pw.plain('{"code": 7, "data": [1, 2]}') == pw.UNKNOWN
    assert pw.plain("Traceback (most recent call last):\nKeyError: 'x'") == pw.UNKNOWN


@pytest.mark.parametrize("ours", [
    "the kill switch was on", "signal expired before it could be traded", "kill switch",
    "you reached your max of 4 orders per hour", "stop_loss", "", "   ", "Ünïcode café ✓",
])
def test_our_own_sentences_and_codes_are_left_alone(ours):
    assert pw.plain(ours) == ours
    assert pw.fields({"reason": ours}) == {"reason": ours}


def test_non_text_is_left_alone():
    for v in (None, 3, 2.5, True, ["a"], {"a": 1}):
        assert pw.plain(v) == v


def test_numbers_that_matter_are_kept():
    out = pw.plain("Fortell GET /perps/positions failed (503): down")
    assert "503" in out
    out = pw.plain("open trades could lose $1,234.50 at their stops and this one $10.25 more, $1,244.75 in all, "
                   "but only $99.99 is left on demo")
    assert "$1,244.75" in out and "$99.99" in out


def test_a_lead_of_our_own_is_kept_as_its_own_sentence():
    out = pw.plain(f"the balance could not be read ({NO_CHALLENGE})")
    assert out == "The balance could not be read. No active account on Fortell. Start a new one there."


def test_the_detail_holds_the_original_with_anything_key_like_hidden():
    key = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
    raw = f'Fortell GET /x failed (401): {{"error":"bad key {key}"}}'
    out = pw.fields({"error": raw})
    assert out["error"].startswith("Fortell did not accept the key (401)")
    assert key not in out["detail"] and "failed (401)" in out["detail"]


def test_fields_keep_their_names_and_detail_only_when_it_differs():
    row = {"event": "failed", "error": STOPPED, "reasons": ["the kill switch was on", NO_CHALLENGE], "reason": "x"}
    out = pw.fields(row)
    assert set(out) == set(row) | {"detail"}
    assert out["error"] == "Fortell paused new positions. No order was placed."
    assert out["reasons"] == ["the kill switch was on", "No active account on Fortell. Start a new one there."]
    assert STOPPED in out["detail"] and NO_CHALLENGE in out["detail"]
    assert row["error"] == STOPPED, "the row itself is never changed"
    plain_row = {"event": "rejected", "reasons": ["the kill switch was on"]}
    assert pw.fields(plain_row) is plain_row


def test_payload_walks_nested_shapes_and_copies_only_what_changed():
    snap = {"trading": {"live_accounts": {"f": {"error": NO_CHALLENGE, "as_of": 1}},
                        "checks": {"f": {"error": "Fortell GET /perps/positions failed: <urlopen error timed out>"}},
                        "journal": [{"event": "rejected", "reasons": [STOPPED]}, {"event": "opened"}],
                        "approvals": [{"reason": "Fortell has rate-limited this key until 09:05; not calling it"}]},
            "untouched": {"a": [1, 2]}}
    out = pw.payload(snap)
    t = out["trading"]
    assert t["live_accounts"]["f"]["error"] == "No active account on Fortell. Start a new one there."
    assert t["checks"]["f"]["error"] == "Could not reach Fortell. Trying again."
    assert t["journal"][0]["reasons"] == ["Fortell paused new positions. No order was placed."]
    assert t["journal"][1] is snap["trading"]["journal"][1]
    assert t["approvals"][0]["reason"] == "Fortell asked us to slow down. Trying again at 09:05."
    assert out["untouched"] is snap["untouched"]
    assert snap["trading"]["live_accounts"]["f"]["error"] == NO_CHALLENGE


def test_venue_codes_live_in_the_adapter_not_the_core():
    src = inspect.getsource(pw)
    for code in ("no_challenge", "entries_stopped", "api_key_scope", "Fortell"):
        assert code not in src
    assert fortell.Adapter.plain_error(422, "no_challenge", {}, "GET", "/perps/positions")
    assert fortell.Adapter.plain_error(422, "something_new", {}, "GET", "/x") is None


# ---------------------------------------------------------------- the page and the CLI

@pytest.fixture
def server():
    live = dash.Live(state.load_config())

    class H(dash._Handler):
        token = "tok"
        port = 0

    H.live = live
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    H.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def get(path):
        req = urllib.request.Request(base + path, headers={"X-Opentradingagents-Token": "tok"})
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    get.live, get.base = live, base
    yield get
    srv.shutdown()


def test_old_journal_rows_read_for_the_page_are_plain_and_the_file_is_not_rewritten(server):
    trader._journal("failed", connection="f", strategy="s", symbol="BTCUSDT", action="open", error=STOPPED)
    trader._journal("rejected", connection="f", strategy="s", symbol="BTCUSDT", reasons=[NO_CHALLENGE])
    before = (state.home() / "trades.jsonl").read_bytes()
    snap = server("/api/state")
    rows = {r["event"]: r for r in snap["trading"]["journal"] if r.get("strategy") == "s"}
    assert rows["failed"]["error"] == "Fortell paused new positions. No order was placed."
    assert rows["failed"]["detail"] == STOPPED
    assert rows["rejected"]["reasons"] == ["No active account on Fortell. Start a new one there."]
    assert (state.home() / "trades.jsonl").read_bytes() == before


def test_the_event_stream_carries_plain_words(server):
    import queue
    q = queue.Queue()
    server.live.subscribers.append(q)
    server.live.publish("trade", {"event": "failed", "error": STOPPED})
    msg = q.get(timeout=2)
    data = json.loads(msg.split("data: ", 1)[1])
    assert data["error"] == "Fortell paused new positions. No order was placed." and data["detail"] == STOPPED


def test_the_first_copy_of_the_event_stream_carries_them_too(server, monkeypatch):
    """The page draws from it at once, so a raw text in it was shown until the next read, with any key in it."""
    from dashboard import secret_scan
    key = "ota_madeup_7d1e55b0c9f24a68"
    secret_scan.remember_exact([key])
    monkeypatch.setattr(server.live, "_build_state", lambda: dash.busy.State({"trading": {"journal": [
        {"event": "failed", "error": STOPPED}, {"event": "failed", "error": f"the key {key} was refused"}]}}))
    with urllib.request.urlopen(server.base + "/api/events", timeout=5) as r:
        r.readline()
        rows = json.loads(r.readline().decode().split("data: ", 1)[1])["trading"]["journal"]
    assert rows[0]["error"] == "Fortell paused new positions. No order was placed." and rows[0]["detail"] == STOPPED
    assert key not in json.dumps(rows)


def test_the_cli_prints_the_plain_sentence_and_the_detail(capsys):
    from dashboard import cli
    cli._print({"error": NO_CHALLENGE})
    out = json.loads(capsys.readouterr().out)
    assert out == {"error": "No active account on Fortell. Start a new one there.", "detail": NO_CHALLENGE}


def test_common_fortell_codes_read_as_one_whole_sentence():
    from dashboard import plain_words as pw
    from dashboard.adapters import fortell
    for code, want in (("unavailable", "problem on its side"), ("ledger_required", "Nothing was placed"),
                       ("invalid_arguments", "did not accept a value"), ("price_moved", "price moved"),
                       ("tier_limit", "more margin"), ("position_conflict", "Close it first")):
        raw = ('Fortell POST /perps/open failed (422): {"error":"A very long sentence from the server that '
               'goes on and on well past what fits in one row of a table.","code":"%s","retry":false}' % code)
        out = pw.plain(raw)
        assert want in out and "..." not in out and "{" not in out, (code, out)
    # a server fault on their side never says that no order was placed: that is not known
    assert "No order" not in fortell.Adapter.PLAIN_CODES["unavailable"]


def test_a_stop_on_the_wrong_side_shows_short_prices():
    from dashboard import plain_words as pw
    assert pw.plain("the stop 40.91823763855046 is on the wrong side of the price 40.9") == \
        "The stop (40.9182) is on the wrong side of the price (40.9)."


@pytest.mark.parametrize("code,said", [(10, "as expired"), (62, "for another name"), (20, "who issued")])
def test_a_certificate_error_keeps_its_cause_and_its_next_step(code, said):
    """certs.py words it first; this layer must not turn it into "could not reach", and a key an address
    carries in the technical text is hidden like in any other text."""
    import ssl

    from dashboard import certs
    from dashboard import plain_words as pw
    from dashboard import secret_scan
    c = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed (_ssl.c:1010)")
    c.verify_code = code
    key = "ota_madeup_4f9c2b7de1a84c03"
    secret_scan.remember_exact([key])
    for text in (f"Fortell GET /whoami failed: {c}",
                 f"Fortell GET /whoami failed: {c}. The balance was not read, so nothing was changed"):
        e = RuntimeError(text)
        e.__cause__ = c
        was = certs.fields(e, key=True)
        out = pw.payload({**was, "account_technical": f"/v1/{key}/me: {c}", "technical": f"/v1/{key}/me: {c}"})
        assert out["error"] == was["error"] and said in out["error"] and "detail" not in out
        assert out.get("steps") == was.get("steps")
        for k in ("technical", "account_technical"):
            assert key not in out[k] and "CERTIFICATE_VERIFY_FAILED" in out[k]
