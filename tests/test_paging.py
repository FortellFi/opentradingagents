"""Pages for the Activity list and the Agents page's actions, and the whole record behind them.

The snapshot carries only the newest signals and journal rows. GET /api/activity answers with all of
them, once, to an open page; paging.js holds them, adds what arrives later (each row once), cuts pages
and holds a later page still while new events come in. The shipped modules run in node.
"""
import copy
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

import test_desk_v3_render as v3
from test_desk_v3_render import d, module, page  # noqa: F401 - fixtures and the module reader

from dashboard import accounts, dashboard as dash, state, trader

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
node = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the page's modules")
NOW = int(time.time())


# ------------------------------------------------------------------ the record, on the server

def _write(home, name, rows):
    (home / name).write_text("".join(json.dumps(r) + "\n" for r in rows))


def _seed(home, n):
    _write(home, "signals.jsonl", [{"strategy": "sample-trend", "symbol": "ZEPHUSDT", "action": "long",
                                    "bar_ts": i * 1000, "logged_at": NOW - n + i} for i in range(n)])
    _write(home, "trades.jsonl", [{"at": NOW - n + i, "event": "opened", "connection": "demo-exchange", "strategy": "box-fade",
                                   "symbol": "NODEUSDT", "side": "long", "qty": i} for i in range(n)])
    _write(home, "journal.jsonl", [{"at": NOW - n + i, "event": "backtest", "source": "claude-code", "strategy": "gap-go",
                                    "symbol": "GLIDUSDT", "bars": i} for i in range(n)])


def test_the_record_reaches_every_row_and_the_snapshot_lists_do_not_grow(strat_home):
    _seed(state.home(), 700)
    rec = dash.activity_record()
    assert len(rec["signals"]) == 700 and len(rec["journal"]) == 1400
    assert [r["logged_at"] for r in rec["signals"]] == sorted((r["logged_at"] for r in rec["signals"]), reverse=True)
    assert [r["at"] for r in rec["journal"]] == sorted((r["at"] for r in rec["journal"]), reverse=True)
    assert len(dash.signal_log()) == 200                                          # what the snapshot sends
    snap = dash._with_agent_actions(accounts.attribute(trader.journal(200)), 500)
    assert len(snap) == 500
    held = [json.dumps(r, sort_keys=True) for r in rec["journal"]]
    assert all(json.dumps(r, sort_keys=True) in held for r in snap)               # row for row the same shape


def test_the_record_leaves_out_what_the_snapshot_leaves_out(strat_home):
    _write(state.home(), "journal.jsonl", [{"at": 1, "event": "remote_login"}, {"at": 2, "event": "built", "source": "codex"}])
    assert [r["event"] for r in dash.activity_record()["journal"]] == ["built"]


def test_the_record_attributes_accounts_as_the_snapshot_does(strat_home, monkeypatch):
    _write(state.home(), "trades.jsonl", [{"at": 5, "event": "closed", "connection": "demo-exchange"}])
    monkeypatch.setattr(accounts, "account_of", lambda row, data=None: "demo-1")
    assert dash.activity_record()["journal"][0]["account"] == "demo-1"


def test_the_record_is_quick_with_twenty_thousand_rows(strat_home):
    _seed(state.home(), 7000)
    t = time.time()
    body = json.dumps(dash.activity_record())
    assert time.time() - t < 5 and len(body) > 1_000_000      # about 0.15 s here; the bound is for a busy machine


# ------------------------------------------------------------------ paging.js on its own

def _js(code):
    src = "\n".join([
        "const document = undefined, esc = s => String(s), render = () => {}, getJSON = async () => ({});",
        "const S = {data: null};", module("paging"),
        "const sig = (i, at) => ({strategy: 's', symbol: 'ZEPH', action: 'long', bar_ts: i, logged_at: at === undefined ? i : at});",
        "const row = (i, x) => ({at: i, event: 'opened', qty: i, ...x});",
        "const snap = (s, j) => { S.data = {signal_log: s, trading: {journal: j}}; return lpgRecord(); };",
        "const out = {};", code, "console.log(JSON.stringify(out));"])
    p = subprocess.run(["node", "-e", src], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


@node
def test_the_record_merges_without_doubles():
    out = _js("""
    snap([sig(9), sig(8)], [row(9), row(8)]);
    lpgTake({signals: [9, 8, 7, 6].map(i => sig(i)), journal: [row(9, {account: 'a'}), row(8), row(7), row(7), row(6)]});
    out.a = [LPG_REC.signals.length, LPG_REC.journal.length, LPG_REC.seq];
    snap([sig(10), sig(9), sig(8)], [row(10), row(9), row(8)]);        // one new of each, the rest known
    out.b = [LPG_REC.signals.map(r => r.bar_ts), LPG_REC.journal.map(r => r.at), LPG_REC.seq];
    lpgTake({signals: [10, 9, 8, 7, 6].map(i => sig(i)), journal: [row(10), row(9), row(8), row(7), row(7), row(6)]});
    out.c = [LPG_REC.signals.length, LPG_REC.journal.length, LPG_REC.seq];""")
    assert out["a"] == [4, 5, 0]                       # two equal rows in the log are two events
    assert out["b"] == [[10, 9, 8, 7, 6], [10, 9, 8, 7, 7, 6], 1]
    assert out["c"] == [5, 6, 1]                       # read again: nothing doubled, nothing taken for new


@node
def test_only_what_came_later_is_new_never_the_older_rows():
    out = _js("""
    snap([sig(9)], []);
    lpgTake({signals: [sig(11), sig(9), sig(5)], journal: [row(3)]});      // 11 came while the answer was made
    out.held = lpgUpto(LPG_REC, 0).signals.map(r => r.bar_ts);
    out.fresh = lpgUpto(LPG_REC, 0, true).signals.map(r => r.bar_ts);
    out.old = lpgUpto(LPG_REC, 0).journal.length;
    snap([sig(12), sig(11)], [row(3)]);
    lpgTake({signals: [sig(11), sig(9), sig(5)], journal: [row(3)]});      // an answer older than the snapshot
    out.kept = LPG_REC.signals.map(r => r.bar_ts);""")
    assert out == {"held": [9, 5], "fresh": [11], "old": 1, "kept": [12, 11, 9, 5]}


@node
def test_page_numbers_first_last_current_and_neighbours():
    out = _js("out.n = [[1,2],[1,6],[2,6],[4,6],[6,6],[5,9],[1,22]].map(([p, n]) => lpgNumbers(p, n));")
    assert out["n"] == [[1, 2], [1, 2, 0, 6], [1, 2, 3, 0, 6], [1, 2, 3, 4, 5, 6], [1, 0, 5, 6], [1, 0, 4, 5, 6, 0, 9], [1, 2, 0, 22]]


@node
def test_the_bar_the_address_and_what_goes_back_to_page_one():
    out = _js("""
    const rec = snap([], []), items = n => Array.from({length: n}, (_, i) => i);
    lpgState("ap", "a", rec);
    out.none = lpgBar(lpgCut("ap", items(50)), "Events"); out.top1 = lpgTop(lpgCut("ap", items(271)), 3);
    const c1 = lpgCut("ap", items(271)); out.bar1 = lpgBar(c1, "Events"); out.h1 = lpgHash("ap");
    lpgRead("ap", "3"); lpgState("ap", "a", rec); const c3 = lpgCut("ap", items(271));
    out.rows = [c3.rows[0], c3.rows.length, lpgHash("ap")]; out.bar3 = lpgBar(c3, "Events"); out.top3 = lpgTop(c3, 3); out.top0 = lpgTop(c3, 0);
    lpgRead("ap", "99"); out.last = [lpgCut("ap", items(271)).p, lpgCut("ap", items(271)).rows.length];
    lpgRead("ap", "2"); lpgState("ap", "b", rec); out.reset = LPG.ap.p;             // a filter changed
    lpgRead("ap", "2"); lpgHome("activity"); out.home = LPG.ap.p;
    out.bad = ["0", "-1", "x", "2x", "", undefined].map(v => { lpgRead("ap", v); return LPG.ap.p; });
    lpgRead("cp", "2"); out.apart = [LPG.ap.p, lpgHash("cp")];
    LPG_REC.loading = true; out.wait = [lpgCut("cp", items(20)).wait, LPG.cp.p];     // older events on their way
    LPG_REC.loading = false; LPG_REC.err = true; out.err = lpgBar(lpgCut("cp", items(20)), "Actions");""")
    assert out["none"] == "" and out["top1"] == "" and out["h1"] == ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", out["bar1"]))
    assert "1 to 50 of 271" in text and "1 2 ... 6" in text and "Per page 25 50 100" in text
    assert re.search(r'lpg-prev" data-lpggo="ap:0" disabled', out["bar1"]) and out["bar1"].count("<button") == 8
    assert out["rows"] == [100, 50, "/3"]
    assert out["bar3"].count('aria-current="page"') == 1 and 'aria-label="Page 3" aria-current="page"' in out["bar3"]
    assert "disabled" not in out["bar3"]
    assert "Page 3 of 6" in out["top3"] and ">3 new<" in out["top3"] and "Go to page 1" in out["top3"]
    assert "new<" not in out["top0"] and "Go to page 1" in out["top0"]        # the line is there before there is news: no jump
    assert out["last"] == [6, 21] and out["reset"] == 1 and out["home"] == 1 and out["bad"] == [1] * 6
    assert out["apart"] == [1, "/2"] and out["wait"] == [True, 2]
    assert "could not be loaded" in out["err"] and "Try again" in out["err"]


# ------------------------------------------------------------------ both pages, rendered

def _render(pg, d, tmp_path, monkeypatch, code):  # noqa: F811
    end = "console.log(JSON.stringify(out));"
    assert v3.HARNESS.count(end) == 1
    monkeypatch.setattr(v3, "HARNESS", v3.HARNESS.replace(end, "const px = {}; S.data = " + json.dumps(pg) + ";\n"
                                                          "Object.assign(LPG_REC, {signals: [], journal: [], seq: 0, srcS: null, srcJ: null, loaded: true, loading: false, at: Date.now()});"
                                                          "lpgKnown = {signals: new Map(), journal: new Map()}; LPG.ap.sig = LPG.cp.sig = null;\n"
                                                          "DV.ap.type = 'all'; DV.ap.q = ''; DV.cp.type = 'all'; DV.cp.q = '';\n"
                                                          + code + "\nout.px = px;\n" + end))
    return v3.render(pg, d, tmp_path)["px"]


@pytest.fixture
def long_page(page):  # noqa: F811
    pg = copy.deepcopy(page)
    day = 86400
    pg["signal_log"] = [{"strategy": "sample-trend", "symbol": "ZEPHUSDT", "action": "long", "bar_ts": i, "reason": f"why{i}end",
                         "logged_at": NOW - 2 * day - i} for i in range(120)]
    pg["trading"]["journal"] = [{"at": NOW - 2 * day - i, "event": "built", "source": "claude-code", "strategy": f"idea{i}end"} for i in range(120)]
    return pg


@node
def test_activity_pages_filters_and_live_events(long_page, d, tmp_path, monkeypatch):  # noqa: F811
    px = _render(long_page, d, tmp_path, monkeypatch, """
    px.one = activityPage(); lpgRead("ap", "2"); px.two = activityPage();
    S.data = {...S.data, signal_log: [{strategy: "gap-go", symbol: "NODEUSDT", action: "long", bar_ts: 9e9, reason: "late", logged_at: Date.now() / 1000}, ...S.data.signal_log]};
    px.held = activityPage(); DV.ap.q = "sample"; px.search = activityPage(); DV.ap.q = ""; px.back = activityPage();""")
    rows = lambda h: re.findall(r"why(\d+)end", h)                                                    # noqa: E731
    uniq = lambda h: sorted(set(map(int, rows(h))))                                               # noqa: E731
    assert uniq(px["one"]) == list(range(50)) and uniq(px["two"]) == list(range(50, 100))
    assert px["one"].count('class="ap-dayh"') >= 1 and px["two"].count('class="ap-dayh"') >= 1    # the heading again
    assert "Signal 120" in px["one"] and "Signal 120" in px["two"]
    assert uniq(px["held"]) == list(range(50, 100)) and ">1 new<" in px["held"] and "Signal 121" in px["held"]
    assert "51 to 100 of 120" in px["held"]
    assert "1 to 50 of 120" in px["search"] and "120 of 121 events" in px["search"] and "Signal 121" in px["search"]
    assert "late" in px["back"] and "1 to 50 of 121" in px["back"]


@node
def test_agents_actions_page_the_same_way_and_pinned_stay(long_page, d, tmp_path, monkeypatch):  # noqa: F811
    long_page["trading"]["journal"].insert(0, {"at": NOW - 60, "event": "limits_set", "source": "claude-code",
                                               "changed": {"max_open_positions": 4}})
    px = _render(long_page, d, tmp_path, monkeypatch, """
    px.one = claudePage(); lpgRead("cp", "3"); px.three = claudePage(); DV.cp.type = "build"; px.build = claudePage();""")
    built = lambda h: len(set(re.findall(r"idea(\d+)end", h)))                                         # noqa: E731
    assert built(px["one"]) == 49 and built(px["three"]) == 21 and "101 to 121 of 121" in px["three"]
    assert "Pinned risk changes" in px["one"] and "Pinned risk changes" in px["three"]
    assert "Build 120" in px["three"] and "<b>121</b>" in px["three"]                             # true totals, card too
    assert "1 to 50 of 120" in px["build"]


# ------------------------------------------------------------------ Past positions and Order history

@pytest.fixture
def traded(page):  # noqa: F811
    """120 closed trades, each an open (entry, stop, take profit) and later its close."""
    pg = copy.deepcopy(page)
    con = pg["trading"]["connections"][0]["name"]
    pg["trading"]["positions"], rows = [], []
    for i in range(120):
        b = {"connection": con, "strategy": "sample-trend", "symbol": "ZEPHUSDT", "side": "long", "entry": 10 + i, "qty": 1}
        rows.append({**b, "at": NOW - 9000 - i * 1000, "event": "opened", "order_id": f"o{i}", "stop": 9, "target": 12,
                     "stop_order_id": f"s{i}", "target_order_id": f"t{i}"})
        rows.append({**b, "at": NOW - 8500 - i * 1000, "event": "closed", "open_order_id": f"o{i}", "exit": 11 + i, "pnl": 1.0,
                     "exit_reason": "target", "reason": f"trade{i}end"})
    pg["trading"]["journal"] = sorted(rows, key=lambda e: -e["at"])
    return pg


@node
def test_together_keeps_rows_on_one_page():
    out = _js("""
    LPG.per = 25; const rec = snap([], []); lpgState("ph", "a", rec);
    const items = Array.from({length: 60}, (_, i) => ({i, t: i >= 23 && i <= 26 ? "x" : i}));
    const cut = () => { const c = lpgCut("ph", items, (a, b) => a.t === b.t); return [c.from, c.rows.length, c.pages, c.total]; };
    out.p = [1, 2, 3].map(p => { lpgRead("ph", String(p)); return cut(); });
    out.hash = lpgHash("ph");""")
    assert out["p"] == [[0, 27, 3, 60], [27, 25, 3, 60], [52, 8, 3, 60]] and out["hash"] == "/3"


@node
def test_past_positions_and_order_history_have_pages_over_the_record(traded, d, tmp_path, monkeypatch):  # noqa: F811
    px = _render(traded, d, tmp_path, monkeypatch, """
    DV.heroMode = "real"; DV.gv = "all"; DV.pos = {ven: "", strat: "", mkt: "", side: "", kind: "", q: "", trade: ""};
    DV.posTab = "past"; px.past1 = positionsPage(); lpgRead("pp", "3"); px.past3 = positionsPage();
    S.data = {...S.data, trading: {...S.data.trading, journal: [{at: Date.now() / 1000, event: "closed", connection: S.data.trading.journal[0].connection,
      strategy: "gap-go", symbol: "NODEUSDT", side: "short", entry: 5, exit: 4, pnl: 2}, ...S.data.trading.journal]}};
    px.held = positionsPage(); DV.pos.strat = "gap-go"; px.filter = positionsPage(); DV.pos.strat = "";
    DV.posTab = "history"; px.hist1 = positionsPage(); lpgRead("ph", "2"); px.hist2 = positionsPage();
    DV.pos.trade = "o100"; px.trade = positionsPage(); DV.pos.trade = ""; DV.heroMode = "paper"; px.paper = positionsPage();""")
    body = lambda h: h.split("<tbody>")[1].split("</tbody>")[0].split("<tr")[1:]                   # noqa: E731
    assert len(body(px["past1"])) == 50 and "1 to 50 of 120" in px["past1"]
    assert len(body(px["past3"])) == 20 and "101 to 120 of 120" in px["past3"]
    assert all("Orders</button>" in r and 'data-label="Held">8m' in r for r in body(px["past3"]))    # each close found its open
    assert "101 to 120 of 120" in px["held"] and ">1 new<" in px["held"]
    assert len(body(px["filter"])) == 1 and "lpg-bar" not in px["filter"]
    ids = [re.search(r'data-tradefilter="(\w+)"', r) for r in body(px["hist1"]) + body(px["hist2"])]
    first, second = ([m and m.group(1) for m in ids[:len(body(px["hist1"]))]], [m and m.group(1) for m in ids[len(body(px["hist1"])):]])
    assert first[-1] != second[0] and len(first) >= 50 and "of 481" in px["hist1"]
    assert "Showing the most recent" not in px["hist1"]                                             # the record has no cap
    assert len(body(px["trade"])) == 4 and "Showing one trade" in px["trade"]                        # an old trade, whole
    assert "keep no order journal" in px["paper"] or "No order journal on paper" in px["paper"]
