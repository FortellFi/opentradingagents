"""The paper accounts and the paper test drawn in node (static/paperaccounts.js) from what
/api/paper-account serves, with the page's own formatters. The payloads come from the engine where
that is cheap, so a renamed field breaks the test and not only the page."""
import json
import shutil
import subprocess

import pytest

from test_desk_render import fmt_source, module
from test_paper_group import H, T0, Feed, fast, make, started, wave  # noqa: F401 - fixtures

from dashboard import paper_account as pa, paper_group as pg

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the page's render functions")

HARNESS = """
const document = {querySelector: () => null};
__UTIL__
const S = {data: {}, offset: 0};
__FMT__
const itip = t => t ? `<button class="itip" data-tip="${esc(t)}"></button>` : "";
const render = () => {}, getJSON = async () => ({});
__PAGE__
const IN = __IN__;
let html;
if (IN.test){ Object.assign(PT, IN.pt || {}); PA.data = {groups: IN.groups}; PT.data = IN.data; PT.key = ptQuery(); PT.at = now(); html = paperTestSection(); }
else html = paperAccountsSection(IN.data, IN.st);
console.log(JSON.stringify(html));
"""
EVIL = "<img src=x onerror=alert(1)>\"'"


def draw(**given):
    src = (HARNESS.replace("__UTIL__", module("util")).replace("__FMT__", fmt_source())
           .replace("__PAGE__", module("paperaccounts")).replace("__IN__", json.dumps(given)))
    p = subprocess.run(["node", "--input-type=module", "-e", src], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def account(**over):
    return {"id": "account-2", "rules": "example-evaluation", "status": "running", "reason": None, "start_ts": T0,
            "as_of": T0 + 60 * H, "stopped_at": None, "start_balance": 1000, "target_equity": 1200, "final_equity": 1050.5,
            "return_pct": 5.05, "floors": {"max_loss": 900, "daily_loss": 1008}, "worst_drop_pct": 1.23, "days": 2.5,
            "trades": 1, "wins": 1, "fees_usd": 1.5, "funding_usd": -0.25, "skipped": {"shared margin": 2}, "notes": [],
            "legs": [{"strategy": "sample-trend", "symbol": "ZEPH"}],
            "curve": [[T0, 1000], [T0 + 30 * H, 1020], [T0 + 60 * H, 1050.5]],
            "open_positions": [{"leg": "atr-breakout:NODE", "side": "short", "unrealized": -3.2}],
            "trade_list": [{"leg": "sample-trend:ZEPH", "side": "long", "entry": 12.5, "exit": 13.1, "pnl": 40.2, "r": 2.0,
                            "exit_reason": "target"}], **over}


def page(*accounts, **over):
    return {"accounts": list(accounts), "waiting": [], "damaged": [], "replays": [], "groups": [], "refreshed_at": T0, **over}


def test_a_running_account_shows_its_room_and_its_trades():
    html = draw(data=page(account()))
    for text in ("account-2", "Rules: example-evaluation", "Running", "$1,050.50", "+$50.50", "Room to the max loss", "$150.50",
                 "Room to today&#39;s limit", "$42.50", "$1,200", "$900",
                 "shared margin", "short NODE", "Closed trades (1)", "hit target", "+$40.20", "Paper"):
        assert text in html, text


@pytest.mark.parametrize("over, word", [
    ({"status": "passed", "reason": "profit_target"}, "Passed"),
    ({"status": "failed", "reason": "daily_loss"}, "Failed at the daily loss limit"),
    ({"status": "failed", "reason": "max_loss"}, "Failed at the max loss limit"),
    ({"stopped_at": T0 + H}, "Stopped"),
])
def test_an_account_that_is_over_shows_no_room(over, word):
    html = draw(data=page(account(**over)))
    assert f">{word}<" in html and "Room to" not in html and ">Running<" not in html


def test_a_target_held_back_by_the_best_day_is_said():
    html = draw(data=page(account(best_day={"share_pct": 41.2, "max_pct": 30, "held_bars": 4})))
    assert "Not a pass yet" in html and "41%" in html and "max 30%" in html


def test_empty_loading_error_and_damaged_states():
    assert "No paper account yet" in draw(data=page()) and "paper-account replay" in draw(data=page())
    assert "Loading the paper accounts" in draw(data=None)
    assert "Could not load the paper accounts: &lt;b&gt;" in draw(data=None, st={"err": "<b>"})
    html = draw(data=page(waiting=["fresh"], damaged=["torn"]))
    assert "Not worked out yet: fresh" in html and "the file is damaged: torn" in html


def test_a_replay_is_honest_beside_its_numbers(strategy_factory):
    from conftest import make_candles
    from test_paper_account import WAVE, leg, rules, settings
    s = strategy_factory(name="wave", lookback=50, body=WAVE)
    rep = pa.run_replays([leg(s, make_candles(n=900))], [rules(profit_target_pct=5, fees={"markets": {"BTC": 1}})], [1.0],
                         [None, 8], settings(), every_days=3, split_ts=500 * H, paths=200)
    pa.save_replay("first-look", rep)
    html = draw(data=pa.view())
    for text in ("Replay first-look", "Past data flatters strategies that were picked on it", "separate tries", "they overlap by",
                 "pass by luck", "wave:AAA", "by market", "0.08%", "no edge", "After the split"):
        assert text in html, text


@pytest.fixture
def group(make, tmp_path):  # noqa: F811
    feed, now = Feed({"AAA": wave(400)}), T0 + 400 * H
    g = started(make, tmp_path, feed, now)
    pg.refresh(g["id"], now_ms=now, fetch=feed)
    return g["id"]


def test_the_test_lists_opens_and_counts_luck(group):
    groups = pg.summaries()
    html = draw(test=True, groups=groups, data=pg.page({"group": group}))
    for text in ("Paper test g", "Luck check:", "would pass with no edge at all", "2 strategies were tried", "Past data: these strategies",
                 "a-one", "b-two", "too early", "of 30 trade days", "Status: all", "its refresh is not running"):
        assert text.lower() in html.lower(), text
    assert "Closed trades" in draw(test=True, groups=groups, data=pg.page({"group": group, "view": "strategy", "strategy": "a-one"}),
                                   pt={"open": {"kind": "strategy", "name": "a-one"}})
    html = draw(test=True, groups=groups, data=pg.page({"group": group, "view": "families"}), pt={"mode": "families"})
    assert 'data-ptfam="a-one"' in html and "Above zero" in html
    html = draw(test=True, groups=groups, data=pg.page({"group": group, "view": "family", "family": "b-two"}),
                pt={"open": {"kind": "family", "name": "b-two"}})
    assert 'data-ptopen="b-two"' in html and "Back to the list" in html


def test_a_test_whose_refresh_is_on_time_is_not_called_late(group):
    g = pg.summaries()[0]
    g["refresh"]["due_by"] = 4_000_000_000_000
    assert "refresh is not running" not in draw(test=True, groups=[g], data=pg.page({"group": group}))
    g.update(start_ts=T0 + 9000 * H, start="2027-01-01")
    html = draw(test=True, groups=[g], data=pg.page({"group": group}))
    assert "2027-01-01 00:00 UTC" in html and "Luck check" not in html
    assert draw(test=True, groups=[], data=None) == ""


def test_every_text_from_the_data_is_escaped(group):
    a = account(id=EVIL, rules=EVIL, skipped={EVIL: 1}, notes=[EVIL], legs=[{"strategy": EVIL, "symbol": EVIL}])
    a["trade_list"][0].update(leg=EVIL, side=EVIL, exit_reason=EVIL)
    a["open_positions"][0].update(leg=EVIL, side=EVIL)
    r = {"rules": EVIL, "risk_pct": 1, "fee_bps": 1, "starts": 1, "every_days": 7, "share": {}, "no_edge": {}}
    out = draw(data=page(a, waiting=[EVIL], damaged=[EVIL], replays=[{"name": EVIL, "markets": {EVIL: {}}, "results": [r]}]))
    d = pg.page({"group": group})
    d["rows"][0].update(strategy=EVIL, family=EVIL, variation=True, label=EVIL, label_why=EVIL, markets=[EVIL], status=EVIL)
    d["facets"]["status"] = [EVIL]
    g = {**pg.summaries()[0], "rules": EVIL}
    out += draw(test=True, groups=[g], data=d, pt={"q": EVIL})
    assert "<img" not in out and "&lt;img" in out


def test_the_texts_follow_the_house_style():
    text = (module("paperaccounts"))
    assert not {c for c in "\u2014\u2013\u00b7\u2022\u25cf" if c in text} and "pretend" not in text
