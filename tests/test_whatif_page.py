"""The v3 What-if page (static/whatif.js whatifPage): one plain sentence per question with its
control, three figures, a chart, and a Details disclosure that holds the full old working.

These tests run the page's real render functions in node, so a renamed field, a missing escape or
a lost part breaks the test, not only the live page. Two things are checked:

* the plain-language sentence for every edge case the mockup review called out (made and lost, no
  change, exactly even, too few to trust, no refused signals, no open trades, limits saved or cost
  money while trades are still open), and
* a NOTHING-LOST guard: with Details open, every part of today's page is still on the page, now
  inside the Details of its question. The sentence and the Details come from the same functions and
  the same pool, so a closed Details can never be "computed but wrong"; a filter in the list changes
  the list, never the sentence.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")


def _module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = """
const document = {querySelector: () => null, getElementById: () => null,
  createElement: () => ({innerHTML: "", querySelector: () => null}),
  addEventListener: () => {}, body: {appendChild: () => {}}};
const window = {addEventListener: () => {}};
__UTIL__
const fmtUsd = (v, d = 2) => "$" + Number(v).toFixed(d);
const fmtUsdS = (v, d = 2) => (v >= 0 ? "+$" : "-$") + Math.abs(Number(v)).toFixed(d);
const info = (t, l) => t ? `<button class="itip" data-tip="${esc(t)}"></button>` : "";
const itip = info;
const now = () => 1700600000;
const render = () => {};
const getJSON = async () => ({});
const writeHash = () => {};
const acDraft = () => {};
const acctScope = () => "all";
const DV = {gv: "all", heroMode: "whatif"};
const D = {paper: null, acc: []};
const loadPaper = () => {};
const trading = () => (__TRADING__);
const positionOpenPnl = p => (p.live || {}).unrealized_pnl ?? null;
const gvBar = () => '<div class="gvbar">venue</div>';
const acctBar = () => '<div class="acctbar">account</div>';
__WHATIF__
const S = __STATE__;
WI.data = __PAYLOAD__; WI.size.data = __SIZE__;
WI.choice = S.choice || "size"; WI.open = S.open || {};
WI.sizeRisk = (S.sizeRisk === undefined ? null : S.sizeRisk);
WI.stratOff = S.stratOff || {}; WI.q = S.q || ""; WI.fstrat = S.fstrat || "";
const out = whatifPage(WI.data, WI);
console.log(JSON.stringify({html: out, how: wiHowModal()}));
"""


def _run(payload, size, paper, state, trading=None):
    src = (HARNESS
           .replace("__UTIL__", _module("util"))
           .replace("__WHATIF__", _module("whatif"))
           .replace("__STATE__", json.dumps(state))
           .replace("__PAYLOAD__", json.dumps(payload))
           .replace("__SIZE__", json.dumps(size))
           .replace("__PAPER__", json.dumps(paper)))
    src = src.replace("__TRADING__", json.dumps(trading or {}))
    out = subprocess.run(["node", "--input-type=module", "-e", src],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# ---- fixtures: a size scenario and a trades-not-taken report, both self-consistent ----

def _trips(r, n=24, strat="s1"):
    return [{"strategy": strat if i % 2 else "s2", "symbol": "ABCUSDT",
             "at": 1700000000 + i * 3600, "r": r} for i in range(n)]


def size_fixture(**over):
    sz = {"bases": {"live": 24, "paper": 40, "backtest": 120}, "basis": "live", "default": "live",
          "used": 24, "enough": True, "trips": _trips(-0.5), "per_strategy": True,
          "room_left_usd": 5.0, "room_known": True, "now_risk_usd": 1.0, "now_risk_is_cap": False,
          "risk_usd": 0.5, "chance_now": 0.6, "chance_whatif": 0.4, "n_trades": 50,
          "note": "24 real trades behind this."}
    sz.update(over)
    return sz


def whatif_fixture(**over):
    wf = {"headline": {"signals": 14, "wins": 3, "losses": 9, "open": 1, "unclear": 1,
                       "finished": 12, "net_r": -7.43, "net_usd": -5.20, "open_r": 0.1,
                       "risk_per_trade_usd": 1.0, "risk_label": "x", "catching_up": 0,
                       "verdict": "cost you"},
          "period": {"from": 1700000000, "to": 1700600000},
          "by_rule": [{"rule": "max_open_positions", "label": "Too many open positions", "count": 9,
                       "wins": 2, "losses": 6, "open": 1, "unclear": 0, "finished": 8,
                       "net_r": -5.14, "net_usd": -3.60, "verdict": "cost you", "days": 4,
                       "best_day_share": 0.4, "best_strategy_share": 0.6, "net_without_best3_r": -2.0},
                      {"rule": "room_to_floor", "label": "Not enough room to the loss limit",
                       "count": 5, "wins": 1, "losses": 3, "open": 0, "unclear": 1, "finished": 4,
                       "net_r": -2.29, "net_usd": -1.60, "verdict": "too few to tell", "days": 3,
                       "best_day_share": 0.5, "best_strategy_share": 0.7, "net_without_best3_r": -1.0}],
          "signals": [{"at": 1700000000, "strategy": "box-fade", "symbol": "NODEUSDT", "side": "short",
                       "connection": "a", "entry": 100.0, "stop": 98.0, "target": 104.0,
                       "rule": "max_open_positions", "reason": "too many open", "ended": "stop",
                       "r": -1.2, "usd": -0.84, "estimated": False}],
          "all_at_once": {"trades": 14, "max_concurrent": 6, "worst_drawdown_r": -27.2,
                          "worst_drawdown_usd": -19.04, "floor_known": True, "worst_case_low_usd": -13.0,
                          "floor_usd": 6.0, "floor_breached": False, "worst_case_open": 6,
                          "worst_case_stop_usd": 4.2, "worst_case_connection": "a", "accounts": 1,
                          "open_now": 0, "real_open": 3, "not_counted": 0},
          "extra_slots": {"max_open_positions": 6, "earlier_limits": [4, 5],
                          "rows": [{"baseline": True, "limit": 6, "extra": 0, "taken": 142, "net_r": 0, "net_usd": 0},
                                   {"baseline": False, "limit": 7, "extra": 1, "taken": 145, "net_r": 2.0, "net_usd": 1.40},
                                   {"baseline": False, "limit": 8, "extra": 2, "taken": 146, "net_r": 2.71, "net_usd": 1.90}]},
          "open_positions": [{"strategy": "atr-breakout", "symbol": "NODEUSDT", "side": "long",
                              "connection": "a", "stop_loss_usd": 0.70},
                             {"strategy": "box-fade", "symbol": "GLIDUSDT", "side": "short",
                              "connection": "a", "stop_loss_usd": 0.70}],
          "real_trips": _trips(-0.5),
          "filters": {"strategy": None, "symbol": None, "connection": None, "since": None, "rule": None},
          "disclaimer": "An estimate from past prices, not advice.", "says": []}
    wf.update(over)
    return wf


def _say(html):
    m = re.search(r'<p class="wi-say3">(.*?)</p>', html, re.S)
    assert m, "no sentence found"
    return re.sub(r"<[^>]+>", "", m.group(1))


# ---- the sentence, per edge case ----

def test_size_sentence_made_and_lost():
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "size", "sizeRisk": 0.5})["html"]
    s = _say(html)
    # risk 0.5 of a now-risk 1.0, 24 trips at -0.5 R: now -12.00, what-if -6.00
    assert "If each trade risked $0.50 instead of $1.00" in s
    assert "lost $6.00" in s and "instead of losing $12.00" in s


def test_size_sentence_no_change():
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "size", "sizeRisk": 1.0})["html"]
    assert "the same as now, nothing changes" in _say(html)


def test_size_sentence_exactly_even():
    sz = size_fixture(trips=_trips(0.0), now_risk_usd=1.0)
    html = _run(whatif_fixture(), sz, None, {"choice": "size", "sizeRisk": 0.5})["html"]
    assert "exactly even" in _say(html)


def test_size_too_few_shows_no_chance_number():
    sz = size_fixture(enough=False, chance_now=None, chance_whatif=None)
    html = _run(whatif_fixture(), sz, None, {"choice": "size", "sizeRisk": 0.5, "open": {"size": True}})["html"]
    # the chance figure is replaced by a plain warning, never a made-up percentage
    assert "not enough trades" in html
    assert "Chance to hit the loss limit" in html


def test_strategies_sentence_one_off():
    html = _run(whatif_fixture(), size_fixture(), None,
                {"choice": "strategies", "stratOff": {"s2": True}})["html"]
    s = _say(html)
    assert "Without" in s and "s2" in s and "instead of" in s


def test_strategies_both_losses_never_say_made_more():
    # every trade lost, so turning one off still leaves a loss: the change must read "lost $X less"
    # or "more", never "made $X more" (nobody made anything).
    s = _say(_run(whatif_fixture(), size_fixture(), None,
                  {"choice": "strategies", "stratOff": {"s2": True}})["html"])
    assert "lost" in s
    assert "made $" not in s and "made the same" not in s


def test_strategies_cross_sign_states_both_sides():
    trips = ([{"strategy": "winner", "symbol": "X", "at": 1700000000 + i, "r": 1.0} for i in range(10)]
             + [{"strategy": "loser", "symbol": "X", "at": 1700000100 + i, "r": -1.5} for i in range(10)])
    sz = size_fixture(trips=trips, now_risk_usd=1.0)
    s = _say(_run(whatif_fixture(), sz, None, {"choice": "strategies", "stratOff": {"loser": True}})["html"])
    # without the loser: +10.00; with all on: -5.00
    assert "made $10.00 instead of losing $5.00" in s


def test_limit_no_refusals_says_so_with_no_stepper():
    wf = whatif_fixture()
    wf["extra_slots"] = {"max_open_positions": 6, "candidates": 0, "earlier_limits": [],
                         "rows": [{"baseline": True, "limit": 6, "extra": 0, "taken": 0, "net_r": 0, "net_usd": 0}]}
    html = _run(wf, size_fixture(), None, {"choice": "limit"})["html"]
    assert "has not refused any trade yet" in _say(html)
    assert "data-wilimitstep" not in html          # no stepper full of zeros


def test_face_shows_few_trades_warning():
    html = _run(whatif_fixture(), size_fixture(used=3), None, {"choice": "size"})["html"]
    assert "Only 3 trades behind this. Too few to trust." in html
    assert "wi-warn" in html


def test_pending_chance_greys_bar_and_table():
    # the slider is at a size the server has not answered for yet, so the what-if chance (bar and the
    # number in Details) is greyed, never shown as the current answer (item 7)
    html = _run(whatif_fixture(), size_fixture(), None,
                {"choice": "size", "sizeRisk": 0.9, "open": {"size": True}})["html"]
    assert "wi-bf-ac pending" in html          # the bar
    assert 'class="pending"' in html           # the number


def test_missed_no_refused_signals():
    wf = whatif_fixture(headline={"signals": 0, "wins": 0, "losses": 0, "open": 0, "unclear": 0,
                                  "finished": 0, "net_r": 0, "net_usd": 0, "catching_up": 0},
                        by_rule=[], signals=[])
    html = _run(wf, size_fixture(), None, {"choice": "nottaken"})["html"]
    assert _say(html) == "Every signal was traded. Nothing was left out."


def test_missed_saved_money_says_open_and_unclear():
    # net is negative (refused would have lost), and 1 is open + 1 unclear, so the verdict is hedged
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "nottaken"})["html"]
    s = _say(html)
    assert "saved me money so far" in s
    assert "1 is still open and 1 is unclear." in s


def test_missed_cost_money_when_refused_would_have_won():
    wf = whatif_fixture()
    wf["headline"].update({"net_usd": 4.2, "net_r": 6.0, "open": 0, "unclear": 0})
    html = _run(wf, size_fixture(), None, {"choice": "nottaken"})["html"]
    assert "cost me money" in _say(html)


def test_worst_no_open_trades():
    wf = whatif_fixture(open_positions=[])
    html = _run(wf, size_fixture(), None, {"choice": "worst"})["html"]
    assert "nothing is at risk this moment" in _say(html)


def test_worst_sentence_loss_from_entry_no_room():
    # room comes from equity, which already holds the open result, so no "room left" is claimed; the
    # loss is stated from entry. Two open trades at 0.70 each = 1.40.
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "worst"})["html"]
    s = _say(html)
    assert "lose $1.40 from entry" in s
    assert "room" not in s


def test_worst_one_trade_wording():
    wf = whatif_fixture(open_positions=[{"strategy": "atr", "symbol": "NODEUSDT", "side": "long",
                                         "connection": "a", "stop_loss_usd": 0.70}])
    assert "If my open trade hit its stop now" in _say(_run(wf, size_fixture(), None, {"choice": "worst"})["html"])


def _worst(rows, **live):
    """``rows``: (side, qty, entry, stop, open result, stop loss from entry) on connection a."""
    names = [("atr", "NODEUSDT"), ("box", "GLIDUSDT"), ("gap", "LUMAUSDT")]
    pos = [{"strategy": n, "symbol": m, "side": r[0], "connection": "a", "stop_loss_usd": r[5]}
           for (n, m), r in zip(names, rows)]
    held = [{"strategy": n, "symbol": m, "side": r[0], "connection": "a", "qty": r[1], "entry": r[2],
             "stop": r[3], "live": {"unrealized_pnl": r[4]}} for (n, m), r in zip(names, rows)]
    held += live.pop("more", [])
    t = {"positions": held, "live_accounts": {"a": {"loss_room": 3.0, "error": None}}, **live}
    return _run(whatif_fixture(open_positions=pos), size_fixture(), None, {"choice": "worst"}, t)["html"]


@pytest.mark.parametrize("row, says", [
    # a long bought at 100, one unit, stop at 99.5: 0.50 from entry
    (("long", 1, 100, 99.5, 0.0, 0.5), "lose $0.50 and have $2.50 room left"),
    (("long", 1, 100, 99.5, 1.0, 0.5), "lose $1.50 and have $1.50 room left"),    # the gain is lost too
    (("long", 1, 100, 99.5, -0.3, 0.5), "lose $0.20 and have $2.80 room left"),   # part is lost already
    (("long", 1, 100, 101, 2.0, 0.5), "lose $1.00 and have $2.00 room left"),     # a stop moved into profit
    (("long", 1, 100, 99.5, -0.9, 0.5), "lose $0.00 and have $3.00 room left"),   # the price is past the stop
    (("short", 2, 50, 51, 1.5, 2.0), "lose $3.50 and be $0.50 past my loss limit"),
])
def test_worst_counts_from_the_price_now_and_says_the_room(row, says):
    html = _worst([row])
    assert says in _say(html) and "from entry" not in _say(html)
    assert "Measured from the price now" in html and "the account's own loss limit" in html.replace("&#39;", "'")


def test_worst_rows_add_up_to_the_sentence_and_the_bar():
    html = _worst([("long", 1, 100, 99.5, 0.2, 0.5), ("short", 1, 50, 50.6, -0.1, 0.6)])
    assert "lose $1.20 and have $1.80 room left" in _say(html)
    assert "-$0.70" in html and "-$0.50" in html and "left:60.0%" in html


def test_worst_makes_no_claim_about_the_room_when_it_cannot():
    row = ("long", 1, 100, 99.5, 0.0, 0.5)
    other = {"strategy": "x", "symbol": "ORBTUSDT", "connection": "a", "qty": 1, "entry": 1, "stop": 0.9}
    assert "room" not in _say(_worst([row], more=[other]))                       # a trade that is not in the list
    assert "room" not in _say(_worst([row], live_accounts={"a": {"error": "x"}}))  # nobody knows the room
    s = _say(_worst([row, ("long", 1, 100, None, 0.0, None)]))
    assert "room" not in s and "no known stop, so it is not counted" in s
    assert "from entry" in _say(_worst([("long", 1, 100, 99.5, None, 0.5)]))     # no price now
    own = {"live_accounts": {}, "floor_odds": {"connections": {"a": {"room_left_usd": 2.0}}}}
    assert "have $1.50 room left" in _say(_worst([row], **own))


def test_worst_position_without_stop_is_named_not_counted():
    wf = whatif_fixture(open_positions=[{"strategy": "atr", "symbol": "NODEUSDT", "side": "long",
                                         "connection": "a", "stop_loss_usd": 0.70},
                                        {"strategy": "box", "symbol": "GLIDUSDT", "side": "short",
                                         "connection": "a", "stop_loss_usd": None}])
    s = _say(_run(wf, size_fixture(), None, {"choice": "worst"})["html"])
    # the known stop still totals 0.70, and the unknown one is named, never a silent zero
    assert "lose $0.70 from entry" in s
    assert "no known stop, so it is not counted" in s


def test_filter_does_not_change_the_sentence():
    a = _run(whatif_fixture(), size_fixture(), None, {"choice": "nottaken", "q": ""})["html"]
    b = _run(whatif_fixture(), size_fixture(), None, {"choice": "nottaken", "q": "zzz", "fstrat": "box-fade"})["html"]
    assert _say(a) == _say(b)


# ---- the page shell ----

def test_page_has_questions_how_and_ask():
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "size"})["html"]
    for k in ("size", "strategies", "nottaken", "limit", "worst"):
        assert f'data-wichoice="{k}"' in html
    assert "data-wihow" in html
    assert 'class="wi-say3"' in html
    assert "An estimate from past prices, not advice" in html


def test_how_it_works_modal_uses_the_shared_timeline():
    how = _run(whatif_fixture(), size_fixture(), None, {"choice": "size"})["how"]
    assert "ai-hstep" in how and "ai-hnum" in how          # the shared Auto-ideas timeline
    assert "How What if works" in how
    assert "Nothing changes" in how


# ---- NOTHING-LOST: every part of today's page is still here, now inside its Details ----

def _details_open(choice):
    return _run(whatif_fixture(), size_fixture(), None, {"choice": choice, "open": {choice: True}})["html"]


def test_nothing_lost_size_details_holds_now_whatif_table():
    html = _details_open("size")
    assert "wi-nowwi" in html                      # the now / what-if table
    assert "Worst drop" in html and "Chance to reach the loss limit" in html


def test_nothing_lost_strategies_details_holds_worst_and_all_on():
    html = _details_open("strategies")
    assert "WORST DROP" in html and "WITH ALL ON" in html


def test_nothing_lost_missed_details_holds_the_full_working():
    html = _details_open("nottaken")
    assert "data-wifstrat" in html and "data-wifmkt" in html       # the list's strategy + market filters
    assert 'type="date"' in html and "data-wisearch" in html        # the date filter and the search box
    assert "wi-listc" in html                                        # the signals-not-traded list
    assert "By rule" in html                                         # the by-rule table
    assert "1 R = what one trade risked" in html                     # the R hover is kept


def test_nothing_lost_limit_details_holds_extra_and_earlier():
    html = _details_open("limit")
    assert "EXTRA TRADES TAKEN" in html and "RESULT THEN" in html
    assert "Your max was" in html                                    # the earlier-limits note


def test_worst_details_judge_each_account_by_itself():
    """Two accounts: which one breaches, which one cannot be judged and which has no limit are each named."""
    def details(**aao):
        wf = whatif_fixture()
        wf["all_at_once"] = {**wf["all_at_once"], "accounts": 2, "worst_case_connection": "big", **aao}
        wf["headline"] = {**wf["headline"], "risk_per_trade_usd": None}
        return _run(wf, size_fixture(), None, {"choice": "worst", "open": {"worst": True}})["html"]
    html = details(floor_breached=True, accounts_breached=["big"], accounts_not_judged=["<b>small"])
    assert "would breach on big" in html and "not judged: &lt;b&gt;small" in html and "<b>small" not in html
    html = details(floor_known=False, accounts_not_judged=["small"])
    assert "cannot be judged for small: no real trade there to size it by" in html
    html = details(floor_known=False, accounts_not_judged=[], accounts_without_floor=["small"])
    assert "no loss limit set for small" in html


def test_nothing_lost_worst_details_holds_the_past_moment():
    html = _details_open("worst")
    assert "The worst past moment" in html
    assert "Most what-if open at once" in html and "Worst running drop" in html


def test_sentence_and_details_use_the_same_pool():
    # the Size sentence and the Size Details table are both built from wiSizeNums on the same pool, so
    # the what-if dollar in the sentence must also appear in the table
    html = _run(whatif_fixture(), size_fixture(), None, {"choice": "size", "sizeRisk": 0.5, "open": {"size": True}})["html"]
    assert "lost $6.00" in _say(html)       # sentence
    assert "-$6.00" in html                  # the table's what-if cell (fmtUsdS)


def test_parked_ideas_stay_at_the_end_of_the_page():
    """Parked Auto ideas are on the page whichever question is open, also when no signal was refused."""
    parked = {"says": "1 parked idea is being followed.", "note": "Followed on new prices only.",
              "rows": [{"id": "p1", "name": "squeeze-break on NODE", "markets": ["NODE-PERP"],
                        "change": "Needs 2 years of history.", "state": "parked", "trades": 7, "r": 1.3, "open": 0}]}
    for choice in ("size", "strategies", "limit", "nottaken", "worst"):
        html = _run({**whatif_fixture(), "parked_ideas": parked}, size_fixture(), None, {"choice": choice})["html"]
        assert "squeeze-break on NODE" in html, choice
        assert "Parked ideas" not in _run(whatif_fixture(), size_fixture(), None, {"choice": choice})["html"], choice
