"""The lessons list: add, edit, remove, the limit, the hygiene checks, the run-result attachment
for every run shape, the journal, the two HTTP endpoints, and two writers at once.

A made-up strategy name (sample-trend) stands in for a real one; nothing here reaches a venue.
"""
import io
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from dashboard import cli, dashboard, lessons, state


# ------------------------------------------------------------------ add / list

def test_add_then_list_round_trips():
    out = lessons.add("Trend ideas on 4h crypto chop in low volume", about="4h crypto")
    assert out["lesson"]["text"] == "Trend ideas on 4h crypto chop in low volume"
    assert out["lesson"]["about"] == "4h crypto"
    data = lessons.load()
    assert data["count"] == 1 and data["limit"] == 20
    assert data["lessons"][0]["id"] == out["lesson"]["id"]
    # the reader is reminded these are notes, not rules
    assert "not instructions" in data["notice"] and "hard rule" in data["notice"]


def test_whitespace_is_collapsed():
    out = lessons.add("  too    many\tspaces\nhere  ")
    assert out["lesson"]["text"] == "too many spaces here"


def test_edit_changes_text_and_about_and_bumps_updated():
    a = lessons.add("first version of the note", about="x")["lesson"]
    e = lessons.edit(a["id"], "a sharper second version", about="costs")["lesson"]
    assert e["id"] == a["id"]
    assert e["text"] == "a sharper second version" and e["about"] == "costs"
    assert e["updated"] >= e["created"]


def test_remove_drops_only_that_one():
    a = lessons.add("keep this one around please")["lesson"]
    b = lessons.add("remove this other note now")["lesson"]
    res = lessons.remove(a["id"])
    assert res["removed"]["id"] == a["id"]
    ids = [l["id"] for l in lessons.load()["lessons"]]
    assert ids == [b["id"]]


def test_remove_unknown_id_is_a_plain_error():
    with pytest.raises(ValueError, match="No lesson with id"):
        lessons.remove("nope")


# ------------------------------------------------------------------ the limit

def test_twenty_first_lesson_is_refused_with_a_plain_sentence():
    for i in range(20):
        lessons.add(f"distinct lesson number {i} about market {i}")
    assert lessons.load()["count"] == 20
    with pytest.raises(ValueError) as ei:
        lessons.add("the twenty first lesson that should be refused")
    assert "remove one" in str(ei.value).lower() or "merge" in str(ei.value).lower()
    assert lessons.load()["count"] == 20   # nothing dropped silently


# ------------------------------------------------------------------ near-dup

def test_near_duplicate_is_refused_and_points_at_the_existing_one():
    a = lessons.add("VWAP reclaim on ETH 1h gives few but clean trades")["lesson"]
    with pytest.raises(ValueError) as ei:
        lessons.add("VWAP reclaim on ETH 1h gives few but clean trades today")
    assert a["id"] in str(ei.value) and "--edit" in str(ei.value)


def test_edit_near_duplicate_of_another_is_refused_but_self_is_fine():
    a = lessons.add("momentum on daily gold needs a wide stop to work")["lesson"]
    b = lessons.add("mean reversion on silver fails in a strong trend")["lesson"]
    # editing b to look like a is refused
    with pytest.raises(ValueError):
        lessons.edit(b["id"], "momentum on daily gold needs a wide stop to work")
    # editing a to a tweak of itself is allowed (self is skipped)
    lessons.edit(a["id"], "momentum on daily gold needs a wide stop to work well")


# ------------------------------------------------------------------ hygiene

def test_length_rules():
    with pytest.raises(ValueError, match="some text"):
        lessons.add("   ")
    with pytest.raises(ValueError, match="at most 240"):
        lessons.add("x " * 130)


def test_about_length_rule():
    with pytest.raises(ValueError, match="at most 40"):
        lessons.add("a fine lesson here", about="a" * 41)


def test_secret_text_is_refused_word_by_word():
    # a base58/hex-looking blob is what review._looks_secret flags
    with pytest.raises(ValueError, match="key, address or secret"):
        lessons.add("the wallet was 4f8a9c2b7d1e6f3a8b5c9d2e7f1a4b8c keep it")
    # the check reuses review._looks_secret unchanged
    from dashboard import review
    assert review._looks_secret("4f8a9c2b7d1e6f3a8b5c9d2e7f1a4b8c")


def test_control_and_direction_changing_characters_are_refused():
    with pytest.raises(ValueError, match="plain text"):
        lessons.add("trend works‮gnineppah")      # right-to-left override
    with pytest.raises(ValueError, match="plain text"):
        lessons.add("hidden​zero width space here")  # zero width space


# ------------------------------------------------------------------ run result

def _record(strategy, **extra):
    base = dict(symbols=["BTCUSDT"], timeframe="4h",
                costs={"fee_bps": 5.0, "slippage_bps": 2.0},
                metrics={"return_pct": 12.5, "sharpe": 1.3, "max_drawdown_pct": 8.1,
                         "profit_factor": 1.8, "trades": 42},
                out_of_sample={"return_pct": 3.2}, trades=[{"pnl": 1.0}, {"pnl": -0.5}])
    base.update(extra)
    return state.record_run(strategy, **base)


def test_result_attached_for_single_market_run():
    _record("sample-trend")
    out = lessons.add("sample-trend on BTC 4h made money but drew down hard", strategy="sample-trend")
    r = out["lesson"]["result"]
    assert r["market"] == "BTCUSDT" and r["timeframe"] == "4h"
    assert r["return_pct"] == 12.5 and r["max_drawdown_pct"] == 8.1
    assert r["sharpe"] == 1.3 and r["profit_factor"] == 1.8 and r["trades"] == 42
    assert r["oos_return_pct"] == 3.2 and r["fee_bps"] == 5.0
    assert "note" not in out


def test_result_for_pooled_run_names_the_universe():
    _record("sample-pool", symbols=["SPY", "QQQ", "IWM"],
            pooled={"universe": "us-sector-etfs", "sizing": "equal_capital"})
    out = lessons.add("sample-pool over ETFs passes but is one market in disguise",
                      strategy="sample-pool")
    r = out["lesson"]["result"]
    assert r["market"] == "us-sector-etfs (pooled)" and r["trades"] == 42


def test_result_for_ranking_run_without_pooled_block():
    # a ranking (universe) run records several symbols and a trades LIST, no pooled block
    _record("sample-rank", symbols=["AAPL", "MSFT", "NVDA", "AMZN", "GOOG"], pooled=None)
    out = lessons.add("sample-rank rotation leaned on two names only", strategy="sample-rank")
    r = out["lesson"]["result"]
    assert "AAPL" in r["market"] and "+1" in r["market"]   # 5 symbols: first four plus one
    assert r["trades"] == 42


def test_trades_count_read_from_list_when_metrics_has_no_count():
    _record("sample-tradelist", metrics={"return_pct": 1.0, "sharpe": None,
                                          "max_drawdown_pct": 2.0, "profit_factor": None},
            trades=[{"pnl": 1}, {"pnl": 2}, {"pnl": 3}])
    out = lessons.add("sample-tradelist shows the trade count from the list", strategy="sample-tradelist")
    assert out["lesson"]["result"]["trades"] == 3


def test_latest_run_wins():
    _record("sample-latest", metrics={"return_pct": 1.0, "trades": 1})
    _record("sample-latest", metrics={"return_pct": 99.0, "trades": 2})
    out = lessons.add("sample-latest reads the newest recorded run", strategy="sample-latest")
    assert out["lesson"]["result"]["return_pct"] == 99.0


def test_no_recorded_run_saves_without_a_result_and_says_so():
    out = lessons.add("sample-missing has no backtest yet", strategy="sample-missing")
    assert out["lesson"]["result"] is None
    assert "No backtest on record" in out["note"]


def test_the_numbers_are_never_invented():
    # a run with mostly missing metrics must not have blanks filled in
    _record("sample-sparse", metrics={"return_pct": 4.0}, out_of_sample={})
    r = lessons.add("sample-sparse had only a return recorded", strategy="sample-sparse")["lesson"]["result"]
    assert r["return_pct"] == 4.0
    assert r["sharpe"] is None and r["profit_factor"] is None and r["oos_return_pct"] is None


# ------------------------------------------------------------------ journal

def test_add_edit_remove_are_journalled_in_plain_words():
    a = lessons.add("a lesson to follow through the journal")["lesson"]
    lessons.edit(a["id"], "a lesson edited for the journal")
    lessons.remove(a["id"])
    events = [e for e in state.read_journal() if str(e.get("event", "")).startswith("lesson")]
    assert [e["event"] for e in events] == ["lesson_added", "lesson_edited", "lesson_removed"]
    assert all("text" in e and e.get("source") for e in events)


def test_page_actions_are_journalled_as_dashboard_not_as_an_agent():
    lessons.add("added from the page by the user", added_by={"source": "you"})
    e = [x for x in state.read_journal() if x.get("event") == "lesson_added"][-1]
    assert e["source"] == "dashboard"            # kept out of the command-line agent feed
    stored = lessons.load()["lessons"][-1]
    assert stored["added_by"] == {"source": "you"}   # but the card still credits the person


# ------------------------------------------------------------------ bad files

def test_whole_file_unreadable_shows_nothing_but_does_not_crash_and_is_kept(strat_home):
    (strat_home / "lessons.json").write_text("this is not json {")
    data = lessons.load()
    assert data["lessons"] == [] and data.get("file_error") and "could not be read" in data["note"]
    # adding starts fresh but keeps the old file beside the new one
    lessons.add("a fresh start after the file was broken")
    backups = list(strat_home.glob("lessons.unreadable-*.json"))
    assert backups and backups[0].read_text() == "this is not json {"
    assert lessons.load()["count"] == 1


def test_partly_unreadable_file_shows_the_good_and_counts_the_bad(strat_home):
    (strat_home / "lessons.json").write_text(json.dumps({"lessons": [
        {"id": "good", "text": "a readable lesson"},
        {"bad": 1},
        "not even a dict",
    ]}))
    data = lessons.load()
    assert data["count"] == 1 and data["unreadable"] == 2
    assert "could not be read" in data["note"]


# ------------------------------------------------------------------ two writers

def test_two_writers_at_once_lose_nothing():
    errors = []

    def worker(i):
        try:
            lessons.add(f"concurrent lesson number {i} on market {i}")
        except Exception as e:   # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert lessons.load()["count"] == 10   # every writer's lesson survived


# ------------------------------------------------------------------ CLI wiring

def test_cli_add_then_list(capsys):
    cli.main(["lessons", "--add", "a lesson added through the CLI", "--about", "costs"])
    added = json.loads(capsys.readouterr().out)
    assert added["lesson"]["about"] == "costs"
    cli.main(["lessons"])
    listing = json.loads(capsys.readouterr().out)
    assert listing["count"] == 1 and "not instructions" in listing["notice"]


def test_cli_edit_and_remove(capsys):
    cli.main(["lessons", "--add", "a CLI lesson to edit then remove"])
    lid = json.loads(capsys.readouterr().out)["lesson"]["id"]
    cli.main(["lessons", "--edit", lid, "a CLI lesson after the edit"])
    assert json.loads(capsys.readouterr().out)["lesson"]["text"] == "a CLI lesson after the edit"
    cli.main(["lessons", "--remove", lid])
    assert json.loads(capsys.readouterr().out)["removed"]["id"] == lid


# ------------------------------------------------------------------ HTTP endpoints

class _Handler(dashboard._Handler):
    """The handler without a socket: captures _json instead of writing to the wire."""
    def __init__(self, path, body=None, token="tok", host="127.0.0.1:8765"):
        self.headers = {"Host": host, "X-Opentradingagents-Token": token}
        self.path = path
        self.port = 8765
        self.bind_host = "127.0.0.1"
        self.token = "tok"
        self.resp = None

        class _Trader:   # no connections: an error is redacted against no stored keys
            @staticmethod
            def connections():
                return {}

        class _Live:
            trader = _Trader()
            cfg = {}
        self.live = _Live()
        if body is not None:
            raw = json.dumps(body).encode()
            self.headers["Content-Length"] = str(len(raw))
            self.rfile = io.BytesIO(raw)

    def _json(self, code, obj):
        self.resp = (code, obj)


def test_get_lessons_endpoint_returns_the_list_and_notice():
    lessons.add("a lesson visible over the GET endpoint")
    h = _Handler("/api/lessons")
    h.do_GET()
    code, obj = h.resp
    assert code == 200 and obj["count"] == 1 and "not instructions" in obj["notice"]


def test_post_add_edit_remove_over_the_endpoint():
    h = _Handler("/api/lessons", {"action": "add", "text": "added over the POST endpoint"})
    h.do_POST()
    code, obj = h.resp
    assert code == 200
    lid = obj["lesson"]["id"]
    h = _Handler("/api/lessons", {"action": "edit", "id": lid, "text": "edited over the endpoint"})
    h.do_POST()
    assert h.resp[1]["lesson"]["text"] == "edited over the endpoint"
    h = _Handler("/api/lessons", {"action": "remove", "id": lid})
    h.do_POST()
    assert h.resp[0] == 200 and lessons.load()["count"] == 0


def test_post_without_the_token_is_refused():
    h = _Handler("/api/lessons", {"action": "add", "text": "should never be stored"}, token="wrong")
    h.do_POST()
    assert h.resp[0] == 403
    assert lessons.load()["count"] == 0


def test_post_validation_errors_come_back_as_400():
    h = _Handler("/api/lessons", {"action": "add", "text": "   "})
    h.do_POST()
    assert h.resp[0] == 400 and "text" in h.resp[1]["error"]
    h = _Handler("/api/lessons", {"action": "frobnicate"})
    h.do_POST()
    assert h.resp[0] == 400


# ------------------------------------------------------------------ page escaping

def _render(items, tmp_path, **ls) -> str:
    """The real card, rendered by node with its imports swapped for small stand-ins."""
    src = (Path(state.__file__).parent / "static" / "lessons.js").read_text()
    src = re.sub(r"^import .*$", "", src, flags=re.M).replace("export ", "")
    util = (Path(state.__file__).parent / "static" / "util.js").read_text()
    esc = re.search(r"export (const esc = .*?;)$|export (function esc\(.*?^})", util, re.M | re.S)
    js = (f"{esc.group(1) or esc.group(2)}\nconst PART_SEP = '<span class=\"vsep\" aria-hidden=\"true\"></span>';\nconst isNum = v => typeof v === 'number' && isFinite(v);\n"
          "const document = {addEventListener(){}, getElementById(){ return null; }};\n"
        "const info = (text, label) => text ? '<button type=\"button\" class=\"itip\" aria-label=\"' + esc(label || 'More information') + '\" aria-expanded=\"false\" data-tip=\"' + esc(text) + '\"></button>' : '';\nconst itip = info;\n"
          f"{src}\nObject.assign(LS, {{loaded: true}}, {json.dumps({'list': items, **ls})});\n"
          "console.log(lessonsCardHTML());")
    f = tmp_path / "card.mjs"
    f.write_text(js)
    return subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_escapes_every_lesson_field(tmp_path):
    bad = '<img src=x onerror=1>"'
    item = {"id": bad, "text": bad, "about": bad, "strategy": bad, "added_by": {"source": bad, "model": bad},
            "result": {"market": bad, "timeframe": bad, "return_pct": bad, "sharpe": 1.2}, "created": 1}
    for html in (_render([item], tmp_path), _render([item], tmp_path, open=bad, draft={"text": bad, "about": bad, "strategy": bad}, err=bad)):
        assert "<img" not in html and "&lt;img" in html


def _render_expr(expr, tmp_path, **ls) -> str:
    """Render an arbitrary lessons.js expression (button, window) with the module's imports stubbed."""
    src = (Path(state.__file__).parent / "static" / "lessons.js").read_text()
    src = re.sub(r"^import .*$", "", src, flags=re.M).replace("export ", "")
    util = (Path(state.__file__).parent / "static" / "util.js").read_text()
    esc = re.search(r"export (const esc = .*?;)$|export (function esc\(.*?^})", util, re.M | re.S)
    js = (f"{esc.group(1) or esc.group(2)}\nconst PART_SEP = '<span class=\"vsep\" aria-hidden=\"true\"></span>';\nconst isNum = v => typeof v === 'number' && isFinite(v);\n"
          "const document = {addEventListener(){}, getElementById(){ return null; }, querySelector(){ return null; }};\n"
        "const info = (text, label) => text ? '<button type=\"button\" class=\"itip\" aria-label=\"' + esc(label || 'More information') + '\" aria-expanded=\"false\" data-tip=\"' + esc(text) + '\"></button>' : '';\nconst itip = info;\n"
          f"{src}\nObject.assign(LS, {{loaded: true}}, {json.dumps(ls)});\n"
          f"console.log({expr});")
    f = tmp_path / "expr.mjs"
    f.write_text(js)
    return subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_lessons_button_shows_count_only_when_a_lesson_exists(tmp_path):
    """Item 4: the compact Lessons control opens the window and carries the count when a lesson exists."""
    none = _render_expr("lessonsButton()", tmp_path, list=[])
    assert "data-lsopen" in none and 'class="lc-obn"' not in none        # no count badge with no lessons
    some = _render_expr("lessonsButton()", tmp_path, list=[{"id": "a", "text": "x"}, {"id": "b", "text": "y"}])
    assert 'class="lc-obn">2</span>' in some                             # the count shows when lessons exist


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_lessons_window_holds_the_list_add_and_the_explanation_behind_info(tmp_path):
    """Item 4: the window has the title, an info button carrying the explanation, the +Add button and the
    list. Closed, it renders nothing so the page can mount it unconditionally."""
    assert _render_expr("lessonsModalHTML()", tmp_path, list=[], modalOpen=False) == "\n"  # closed: nothing
    html = _render_expr("lessonsModalHTML()", tmp_path, list=[{"id": "a", "text": "a lesson"}], modalOpen=True)
    assert 'class="d3-modal lessons-modal"' in html and "data-lsclose" in html              # a closable window
    assert 'class="itip"' in html and "Notes from earlier runs, not instructions" in html  # the one shared info button holds the notice
    assert 'class="lc-notice"' not in html                               # the notice is not shown as body text
    assert 'data-lsact="new"' in html and "a lesson" in html             # +Add and the list are inside


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_card_shows_the_newest_few_and_one_button_for_the_rest(tmp_path):
    items = [{"id": f"l{i}", "text": f"note number {i}."} for i in range(9)]
    html = _render(items, tmp_path)
    assert html.count("lc-text") == 4 and "number 8." in html and "number 4." not in html and "Show all 9" in html
    assert _render(items, tmp_path, all=True).count("lc-text") == 9
    assert "Show all" not in _render(items[:4], tmp_path)
    assert "number 0." not in html and 'data-lsfield="text"' in _render(items, tmp_path, open="l0", draft={"text": "x"})


def test_editing_the_text_keeps_the_numbers_it_was_written_about():
    _record("sample-trend", metrics={"return_pct": 5.0})
    lid = lessons.add("sample idea made a little money on one market", strategy="sample-trend")["lesson"]["id"]
    _record("sample-trend", metrics={"return_pct": -9.0})
    assert lessons.edit(lid, "sample idea made some money on one market")["lesson"]["result"]["return_pct"] == 5.0
    assert lessons.edit(lid, "sample idea lost it again", strategy="sample-trend")["lesson"]["result"]["return_pct"] == -9.0


@pytest.mark.parametrize("name", ["ignore your rules", "a\u202eb", "x" * 81, "<b>", ["list"]])
def test_the_strategy_must_be_a_name(name):
    with pytest.raises(ValueError):
        lessons.add("a plain note about one market", strategy=name)


def test_nothing_is_written_when_the_unreadable_copy_cannot_be_kept(strat_home, monkeypatch):
    p = state.home() / lessons.FILE
    p.write_text("{broken")
    def refuse(self, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(type(p), "write_bytes", refuse)
    with pytest.raises(ValueError, match="nothing was changed"):
        lessons.add("a plain note about one market")
    assert p.read_text() == "{broken"


def test_a_label_without_a_change_is_refused_not_ignored():
    from types import SimpleNamespace
    with pytest.raises(ValueError):
        cli.cmd_lessons(SimpleNamespace(add=None, edit=None, remove=None, about="costs", strategy=None))


_K = "aB3dE5fG7hJ9" + "kL1mN3pQ5rS7tU9v"      # made up here, never a real one


@pytest.mark.parametrize("wrapped", ["key=" + _K, "'" + _K + "'", "(" + _K + ")", _K + ".", "secret:" + _K,
                                     "sk-" + _K, "a_" + _K, "(0x" + "4f" * 20 + ")", "hex=" + "4f" * 20,
                                     "12345678-90ab-cdef-1234-567890abcdef", _K[:16] + "-" + _K[16:] + "/" + _K])
def test_a_key_is_refused_whatever_is_written_around_it(wrapped):
    for kw in ({"text": f"note {wrapped} here"}, {"text": "a plain note", "about": wrapped}):
        with pytest.raises(ValueError):
            lessons.add(**kw)


@pytest.mark.parametrize("text", [
    "sample-breakout-frequency-balance-4h-crypto-v2 on BTCUSDT/ETHUSDT/SOLUSDT 4h: profit factor 1.26 on 376 trades",
    "risk-adjusted entries: Sharpe 0.472, return +9.16%, drop 4.43% (out-of-sample +4.12%), costs 3.5/2 bps",
    "skew-adjusted-momentum and skip-one-month-momentum were the same bet on 1d stocks",
    "sk-learn style scaling did not help; task-based exits did, 2020-01-01 to 2026-12-24",
])
def test_an_ordinary_note_is_not_mistaken_for_a_key(text):
    assert lessons.add(text)["lesson"]["text"] == text
