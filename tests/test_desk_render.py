"""The Desk's four steps, rendered in node against the real payloads.

The page is one HTML file with no build step, so a renamed backend field breaks it silently:
the JavaScript still parses, the step just throws while rendering and the user gets a blank
panel. `node --check` cannot see that and neither can a screenshot of a page that happens to
have no data in it.

So this feeds the step renderers the shapes the API actually serves -- computed here by
calling the same functions the endpoints call -- and fails if one of them throws or stops
saying what it is for.
"""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "dashboard" / "dashboard.html"
STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"


def module(name: str) -> str:
    """One view's module, ready to inline in a harness: imports dropped because the harness
    stubs what they provide, and `export` dropped because the harness is not a module."""
    src = (STATIC / f"{name}.js").read_text()
    # no re.S: with it, ".*?;" spans lines and swallows the code after the imports
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)
pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")

HARNESS = """
// the real util module, so these tests cannot drift from what the page actually formats with
const document = {querySelector: () => null};   // util's $ is real; there is just no page
__UTILSRC__
const scrollTo = () => {};
const S = {data: null, offset: 0};      // the page's own state, stubbed to what the Desk reads
__FMTSRC__                              // the real price/clock/ago formatters, from state.js
// the shared feed, rendered elsewhere in the page. `keep` is the Desk's own filter, so the
// stub runs it against the seeded strategy rather than ignoring it.
const feedHTML = (n, keep) => keep && !keep({strategy: "a-real-one", symbol: "BTCUSDT"}) ? "" : __FEED__;
const famWord = f => String(f || "").replace(/-/g, " · ");   // lives with the Library code
// the real connection helpers from trading.js (logos, stakes tag, account label, price feed),
// lifted so step 4's blocks cannot drift from what the Connections page uses for the same data
__TRADING__
const conns = () => (S.data && S.data.trading && S.data.trading.connections) || [];
const trading = () => (S.data && S.data.trading) || {};
const positions = () => (S.data && S.data.trading && S.data.trading.positions) || [];
const askConfirm = () => {};
__DESK__
__DETAIL__
Object.assign(D, __STATE__);
S.data = __PAGE__;
const out = {};
for (const [name, fn] of [["strip", deskStrip], ["describe", stepDescribe],
                          ["backtest", stepBacktest], ["paper", stepPaper], ["live", stepLive],
                          ["feed", deskFeed], ["error", deskErrorHTML]]) {
  try { out[name] = fn(); } catch (e){ out[name] = "THREW: " + e.message; }
}
// step 4's feed is a different feed: real money only, so it is rendered on its own
const wasStep = D.step;
D.step = 3;
try { out.feed_live = deskFeed(); } catch (e){ out.feed_live = "THREW: " + e.message; }
D.step = wasStep;
out.paper_symbol = Object.fromEntries((D.stages || []).map(s => [s.strategy, paperSymbol(s)]));
// the two detail pages, each handed what its endpoint serves rather than fetching it
for (const [name, set] of [["bt_detail", __BT_DETAIL__], ["paper_detail", __PAPER_DETAIL__]]) {
  if (!set) { out[name] = ""; continue; }
  Object.assign(DET, {kind: null, strategy: "", symbol: "", n: null, filter: "all"}, set);
  try { out[name] = detailHTML(); } catch (e){ out[name] = "THREW: " + e.message; }
}
Object.assign(DET, {kind: null, data: null});
out.open = {};
for (const id of [...(D.paper || []).map(t => t.strategy + ":" + t.symbol), "never-tested:BTCUSDT"]) {
  openStrategy(id);
  out.open[id] = [D.step, S.view, D.focus && D.focus.symbol];
}
console.log(JSON.stringify(out));
"""


def detail_source() -> str:
    """The detail pages. No document listeners of their own: the Desk owns the clicks."""
    return module("detail")


def desk_source() -> str:
    """The Desk, without the listeners that need a document."""
    src = module("desk")
    return src[:src.index("document.addEventListener")]


def trading_source() -> str:
    """The connection helpers step 4 calls, lifted from trading.js by name so the test runs the
    real ones (not a copy that can drift). `export` is stripped; esc/isNum/fmtUsd come from the
    util and state formatters the harness already defines."""
    src = (STATIC / "trading.js").read_text()

    def balanced(start: int, opener: str, closer: str) -> str:
        i = src.index(opener, start)
        depth = 0
        for j in range(i, len(src)):
            if src[j] == opener:
                depth += 1
            elif src[j] == closer:
                depth -= 1
                if depth == 0:
                    return src[start:j + 1]
        raise AssertionError("unbalanced")

    out = []
    for name, pair in (("VENUES", ("[", "]")), ("VENUE_LOGOS", ("{", "}"))):
        m = re.search(r"export const %s = " % name, src)
        assert m, f"trading.js no longer exports {name}"
        decl = balanced(m.start(), *pair)          # "export const NAME = [ ... ]" / "{ ... }"
        out.append(decl.replace("export ", "", 1) + ";")
    # single-line consts (arrow or template literal), taken whole up to their terminating ;
    for name in ("isEvaluation", "EVAL_TAG", "isLive", "venueOf", "priceFeed", "connBy", "sideOf", "tsMs", "when"):
        m = re.search(r"^((?:export )?const %s = .*?;)\s*$" % re.escape(name), src, re.M)
        assert m, f"trading.js no longer exports {name}"
        out.append(m.group(1).replace("export ", "", 1))
    # brace-balanced functions
    for name in ("exName", "markHTML", "stakesTag", "accountLabel", "paperVsLive", "lastMiss",
                 "liveStateWord"):
        m = re.search(r"(?:export )?function %s\(" % re.escape(name), src)
        assert m, f"trading.js no longer exports {name}"
        out.append(balanced(m.start(), "{", "}").replace("export ", "", 1))
    return "\n".join(out)


def fmt_source() -> str:
    """The price, clock and "x ago" formatters the Desk imports from state.js. Pulled out by
    name rather than stubbed, so a test that asserts "46,816.91" is asserting what the page
    really prints. state.js itself cannot be inlined: it installs document listeners."""
    src = module("state")              # module() has already stripped the export keyword
    out = []
    for name in ("p2", "MON", "fmtP", "fmtUsd", "fmtUsdS", "fmtDay", "fmtDT", "fmtClock",
                 "now", "ago", "itip"):
        m = re.search(r"^(const %s = |function %s\()" % (name, name), src, re.M)
        assert m, f"state.js no longer exports {name}"
        start = m.start()
        if src[start:].startswith("function"):
            # count braces: fmtClock closes on its own line, and "the next line that is
            # only a brace" would swallow everything down to the next multi-line function
            depth, i = 0, start
            while True:
                if src[i] == "{":
                    depth += 1
                elif src[i] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            end = i + 1
        else:
            end = src.index("\n", start) + 1
        out.append(src[start:end])
    return "\n".join(out)


def render(stages, runs, paper, deps, state, tmp_path, feed="", teaser=None, error=None,
           bt_detail=None, paper_detail=None) -> dict:
    # plain replacement, not %-formatting: the harness is JavaScript and full of % and `
    src = (HARNESS
           .replace("__DESK__", desk_source())
           .replace("__DETAIL__", detail_source())
           .replace("__BT_DETAIL__", json.dumps(bt_detail) if bt_detail else "null")
           .replace("__PAPER_DETAIL__", json.dumps(paper_detail) if paper_detail else "null")
           .replace("__STATE__", json.dumps({"stages": stages, "runs": runs, "paper": paper,
                                             "deps": deps, "error": error,
                                             "teaser": None if teaser == "unloaded" else teaser if teaser is not None else [
                                                 {"slug": "vwap", "name": "VWAP",
                                                  "family": "volume-orderflow", "image": "/x.png"}]}))
           .replace("__PAGE__", json.dumps(state))
           .replace("__FEED__", json.dumps(feed))
           .replace("__UTILSRC__", module("util"))
           .replace("__TRADING__", trading_source())
           .replace("__FMTSRC__", fmt_source()))
    f = tmp_path / "desk.js"
    f.write_text(src)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"the Desk's render functions crashed:\n{r.stderr}"
    return json.loads(r.stdout)


@pytest.fixture
def seeded(strategy_factory, strat_home):
    """A strategy with two tries on record and a paper deployment, as a real desk would be."""
    from dashboard import deployments, paper as paper_mod, state, trader
    s = strategy_factory(name="a-real-one", lookback=50,
                         body="return {'action': 'long', 'stop': candles[-1]['close'] * 0.97}"
                              " if position == 'flat' else {'action': 'flat'}")
    state.answer("rules", {"trades_min": 1})
    state.record_run(s.name, symbols=["BTCUSDT"],
                     metrics={"return_pct": 12.1, "sharpe": 0.62, "max_drawdown_pct": 18.3,
                              "trades": 268, "profit_factor": 1.12},
                     verdict="fail", missed=["max_drawdown_pct"],
                     says=["Worst drop 18.3% is deeper than your 15.0% limit."],
                     changed_from_previous=["First version, straight from your description"])
    state.record_run(s.name, symbols=["BTCUSDT"],
                     metrics={"return_pct": 31.2, "sharpe": 1.62, "max_drawdown_pct": 6.8,
                              "trades": 214, "profit_factor": 1.71},
                     verdict="pass", missed=[], says=[],
                     changed_from_previous=["Volume filter added: breakout needs 1.5x average volume",
                                            "Take profit moved from 1.5R to 2R"])
    deployments.send_to_paper(s.name, "BTCUSDT")
    items = deployments.load()
    items[0]["since"] = int(time.time()) - 60 * 86_400
    state.write_json(deployments.FILE, items)
    state.write_json(trader.CONNECTIONS,
                     {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    return s


@pytest.fixture
def payloads(seeded, monkeypatch):
    """Exactly what the four endpoints serve, from the functions they call."""
    from dashboard import dashboard as dash, deployments, paper as paper_mod, state
    monkeypatch.setattr(paper_mod, "track", lambda st, sy, cfg: {
        "strategy": st, "symbol": sy, "since": 0, "days": 60.0, "timeframe": "1h",
        "bars": 1400, "complete": True, "trades": 41,
        "metrics": {"return_pct": 6.4, "trades": 41, "sharpe": 1.31, "max_drawdown_pct": 4.1},
        "says": "Running 60 days, 41 trades, up 6.4% on pretend money."})
    cfg = state.load_config()
    return {
        "stages": deployments.stages(),
        "runs": {"runs": state.read_runs(), "rules": cfg["rules"],
                 "rules_chosen_by_you": not state.rules_are_default()},
        "paper": paper_mod.tracks(cfg),
        "deps": deployments.summary(),
        "state": {"trading": dash.Live(cfg).trading_snapshot()},
    }


@pytest.fixture
def details(payloads):
    """What the two detail endpoints serve: one run with its trades, one paper track with
    its closed trades. Both are the shapes the server builds, not hand-written ones."""
    from dashboard import backtest, paper as paper_mod, spec, state
    s = spec.get("a-real-one")
    candles = [{"ts": 1_700_000_000_000 + i * 3_600_000, "open": 100 + i % 7, "high": 103 + i % 7,
                "low": 97 + i % 7, "close": 100 + (i * 3) % 11, "volume": 10.0} for i in range(400)]
    res = backtest.run(s, candles, fee_bps=4, slippage_bps=2)
    run = state.read_runs("a-real-one")[-1]
    run = {**run, "trades": res["trades"], "equity_curve": res["equity_curve"],
           "from_ts": res["from_ts"], "to_ts": res["to_ts"], "out_of_sample": res["out_of_sample"],
           "skipped_entries": res["skipped_entries"], "version": s.version}
    t = payloads["paper"][0]
    track = {**t, "closed": res["trades"], "equity_curve": res["equity_curve"],
             "readiness": {"ready": False, "says": "Not yet - needs 2 more trades.",
                           "days": 60, "days_need": 30, "trades": 41, "trades_need": 43},
             "also_live_on": []}
    return {"bt_detail": {"kind": "bt", "strategy": run["strategy"], "n": run["n"], "data": run},
            "paper_detail": {"kind": "paper", "strategy": t["strategy"], "symbol": t["symbol"],
                             "data": track}}


def test_every_step_renders_from_the_real_payloads(payloads, details, tmp_path):
    out = render(**payloads, **details, tmp_path=tmp_path)
    out.pop("paper_symbol")
    assert out.pop("feed_live") == ""      # nothing is live in the fixture, so step 4 is quiet
    out.pop("open")
    # nothing failed here, so the error panel is correctly empty
    assert out.pop("error") == ""
    for name, html in out.items():
        assert not html.startswith("THREW:"), f"step {name}: {html}"
        assert len(html) > 100, f"step {name} rendered almost nothing"


def test_the_feed_is_on_the_desk_whichever_step_is_open(payloads, tmp_path):
    """What a strategy decided is the thing a user came to look at, so it is not buried in
    one step. It is one function with the rail, not a second feed."""
    out = render(**payloads, tmp_path=tmp_path, feed='<div class="frow">LONG BTCUSDT</div>')
    assert "What just happened" in out["feed"]
    assert "LONG BTCUSDT" in out["feed"]
    assert "1 strategy watching" in out["feed"]


def test_an_empty_feed_says_when_to_expect_something(payloads, tmp_path):
    """It used to say a signal appears the moment a candle closes, which reads as one line
    per candle. Only a change is logged, so a 1-minute strategy can sit quiet for ten
    minutes and look broken."""
    out = render(**payloads, tmp_path=tmp_path, feed="")
    assert "changes its mind" in out["feed"]
    assert "not that something is wrong" in out["feed"]


def test_no_strategies_and_no_signals_means_no_feed_card(payloads, tmp_path):
    payloads["paper"] = []
    out = render(**payloads, tmp_path=tmp_path, feed="")
    assert out["feed"] == ""


def test_each_step_says_up_front_whether_money_is_involved(payloads, tmp_path):
    """The audience constraint: a step opens with one sentence saying what it is and whether
    money is at stake, before anything else on the panel."""
    out = render(**payloads, tmp_path=tmp_path)
    assert "No money is involved" in out["describe"]
    assert "no money is involved" in out["backtest"]
    assert "pretend money" in out["paper"]
    assert "Real money" in out["live"]


def test_the_verdict_and_its_reason_reach_the_row(payloads, tmp_path):
    out = render(**payloads, tmp_path=tmp_path)
    bt = out["backtest"]
    assert "passed" in bt
    assert "a-real-one" in bt
    assert "+$3,120" in bt          # the latest try, not the first, in money and signed
    assert "6.8%" in bt and "worst drop" in bt


def test_a_failing_run_names_the_rule_it_missed_in_the_users_numbers(payloads, tmp_path):
    """Step 2 has to say why, in the user's own numbers, not just show a red tag."""
    payloads["runs"]["runs"] = [payloads["runs"]["runs"][0]]        # only the failing try
    payloads["stages"][0]["latest_run"] = payloads["runs"]["runs"][0]
    out = render(**payloads, tmp_path=tmp_path)
    assert "failed" in out["backtest"]
    assert "deeper than your 15.0% limit" in out["backtest"]


def test_a_row_says_which_market_it_was_tested_on_and_whether_costs_were_on(payloads, tmp_path):
    """An idea lists several markets and a run tests one. "Passed" next to "trades BTCUSDT,
    ETHUSDT" reads as passing on both. And a number tested without fees has to say so where
    the number is, not in a footer that cannot know."""
    payloads["stages"][0]["markets"] = ["ETHUSDT", "BTCUSDT"]
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "tested on BTCUSDT" in bt
    assert "no fees or slippage" in bt
    payloads["stages"][0]["latest_run"]["costs"] = {"fee_bps": 3.5, "slippage_bps": 2}
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "fees 3.5 bps + slippage 2 bps" in bt


def test_try_it_on_paper_sends_the_market_that_passed(payloads, tmp_path):
    """Not the first market the idea happens to list: that one may never have been tested."""
    row = payloads["stages"][0]
    row["markets"] = ["ETHUSDT", "BTCUSDT"]          # tested on BTCUSDT only
    assert render(**payloads, tmp_path=tmp_path)["paper_symbol"][row["strategy"]] == "BTCUSDT"
    row["latest_run"]["symbols"] = ["ETHUSDT", "BTCUSDT"]   # a run over several: no single answer
    assert render(**payloads, tmp_path=tmp_path)["paper_symbol"][row["strategy"]] == "ETHUSDT"


def test_every_reason_a_run_failed_is_on_the_row(payloads, tmp_path):
    """Each number carries its own rule's reason, so all of them are reachable -- not one in
    a sentence with the rest folded into "(and 2 more)"."""
    run = payloads["stages"][0]["latest_run"]
    run.update(verdict="fail",
               missed=["sharpe_min", "trades_min", "profit_factor_min"],
               says=["Steadiness 0.3 is below the 1.0 you asked for.",
                     "Only 49 trades, and you asked for at least 80.",
                     "Wins outweigh losses by 0.8x, under the 1.2x you asked for."])
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    for reason in run["says"]:
        assert reason.replace('"', "&quot;") in bt, reason
    assert bt.count("btstat miss") == 3          # and only the three that actually missed


def test_a_losing_return_keeps_its_minus_sign(payloads, tmp_path):
    """The old row said "lost 3.5%" in words; a bare $350 under "return" reads as a gain."""
    payloads["stages"][0]["latest_run"]["metrics"]["net_pnl"] = -350.0
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "$350" in bt and "+$350" not in bt


def test_a_passing_number_is_not_marked_as_a_miss(payloads, tmp_path):
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "btstat miss" not in bt


def test_open_a_strategy_lands_on_its_row_on_the_desk(payloads, tmp_path):
    """The feed's "Open <strategy> ->" set the view to "active", a page Desk 2 removed, so
    every view was hidden and the user got a blank page. It now opens the step the strategy
    is on, with the row marked."""
    out = render(**payloads, tmp_path=tmp_path)
    assert out["open"]["a-real-one:BTCUSDT"] == [2, "desk", "BTCUSDT"]       # on paper
    assert out["open"]["never-tested:BTCUSDT"] == [1, "desk", "BTCUSDT"]     # its backtest row
    assert 'data-row="a-real-one|BTCUSDT"' in out["paper"]
    # clicked before the Desk has loaded: the step waits for the data instead of guessing
    payloads["paper"], payloads["deps"] = None, None
    out = render(**payloads, tmp_path=tmp_path)
    assert out["open"]["never-tested:BTCUSDT"][0] == 0        # unchanged, not "step 2"
    assert 'data-row="a-real-one"' in out["backtest"]


def test_the_four_pass_rules_are_editable_with_the_jargon_underneath(payloads, tmp_path):
    out = render(**payloads, tmp_path=tmp_path)
    bt = out["backtest"]
    for plain, jargon in (("Steadiness", "Sharpe ratio"), ("Worst drop", "max drawdown"),
                          ("Trades tested", "trade count"), ("Wins outweigh losses", "profit factor")):
        assert plain in bt, plain
        assert jargon in bt, jargon           # a quiet sub-label, never the headline
    assert 'data-rule="sharpe_min"' in bt     # editable, not a readout


def test_compare_two_tries_leads_with_what_changed(payloads, tmp_path):
    """For this audience the diff is the product; the numbers are decoration without it."""
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "What Claude changed" in bt
    assert "Volume filter added" in bt
    assert "Take profit moved from 1.5R to 2R" in bt


def test_paper_says_how_long_and_whether_it_is_ready(payloads, tmp_path):
    payloads["paper"][0]["metrics"]["net_pnl"] = 640.0
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "60 days" in p
    assert "+$640" in p and ">41<" in p
    assert "Ready for real money" in p or "Not yet" in p


def test_a_paper_row_says_what_the_strategy_is_doing_right_now(payloads, tmp_path):
    """A strategy can hold a position inherited from the history it was handed, so the feed
    is empty and the track says 0 trades while it is in fact short. The row has to say so,
    or three true statements read as "nothing is running"."""
    t = payloads["paper"][0]
    payloads["state"]["active"] = [{"strategy": t["strategy"], "symbol": t["symbol"],
                                    "state": "In SHORT", "price": 46816.91}]
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "In SHORT" in p
    assert "46,816.91" in p


def test_a_waiting_strategy_is_not_dressed_up_as_a_position(payloads, tmp_path):
    t = payloads["paper"][0]
    payloads["state"]["active"] = [{"strategy": t["strategy"], "symbol": t["symbol"],
                                    "state": "Waiting", "price": 1.0}]
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "Waiting" in p
    assert '<i class="on">' not in p


def test_a_paper_row_says_what_it_has_done_and_when(payloads, tmp_path):
    """"0 trades" and nothing else cannot be told apart from "not running"."""
    t = payloads["paper"][0]
    t["trades"] = 7
    t["last_trade"] = {"side": "short", "exit_ts": int(time.time() * 1000) - 12 * 60_000,
                       "exit_reason": "target", "pnl": 4.37, "pnl_pct": 0.47, "r": 0.28}
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert ">7<" in p                                  # the count, under its own label
    assert "12 minutes ago" in p                       # and when the last one closed
    assert "target" in p and "short" in p


def test_a_paper_row_with_no_closed_trade_says_so_plainly(payloads, tmp_path):
    payloads["paper"][0]["trades"] = 0
    payloads["paper"][0]["last_trade"] = None
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "Nothing has closed yet" in p


def test_the_gates_to_step_four_show_what_you_have_not_only_what_is_missing(payloads, tmp_path):
    """"Needs 30 more days and 20 more trades" never says how far along you are."""
    payloads["paper"][0]["readiness"] = {"ready": False, "says": "Not yet - needs 1 more day.",
                                         "days": 29, "days_need": 30,
                                         "trades": 14, "trades_need": 20}
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "14 / 20 trades" in p
    assert "29 / 30 days" in p


def test_an_open_position_shows_its_entry_and_where_it_stands(payloads, tmp_path):
    t = payloads["paper"][0]
    payloads["state"]["active"] = [{
        "strategy": t["strategy"], "symbol": t["symbol"], "state": "In SHORT", "price": 46724.86,
        "open_trade": {"side": "short", "entry": 46853.06, "unrealized_pct": 0.27,
                       "entry_ts": 1796984340000}}]
    p = render(**payloads, tmp_path=tmp_path)["paper"]
    assert "SHORT" in p and "holding" in p
    assert "46,853.06" in p
    assert "+0.27%" in p


def test_a_live_strategy_keeps_its_paper_row_as_the_control(payloads, tmp_path):
    """The mock drops live strategies from step 3, which contradicts the model. Paper is the
    control for the live result, so it stays listed and says where else it runs."""
    payloads["paper"][0]["also_live_on"] = ["demo"]
    out = render(**payloads, tmp_path=tmp_path)
    assert "also live on demo" in out["paper"]
    assert "Live · paper continues" in out["paper"]


def taken_live(payloads, venue="demo", approval="ask"):
    """Step 4 lists only what the user took live, so a test about it has to put it there."""
    payloads["deps"][0]["live"] = [{"venue": venue, "approval": approval}]
    payloads["deps"][0]["trading_on"] = [venue] if approval != "off" else []
    return payloads


def test_live_is_empty_until_you_take_something_live(payloads, tmp_path):
    """Every paper deployment used to be listed here, under "Real money", each with its own
    "Switch on an exchange to start" - three strategies looking one click from real money
    when the user had only ever pressed "Try it on paper"."""
    live = render(**payloads, tmp_path=tmp_path)["live"]
    assert "Nothing is trading yet" in live
    assert payloads["deps"][0]["strategy"] not in live
    assert "Stop everything" not in live


def test_live_lists_a_strategy_once_it_is_taken_live(payloads, tmp_path):
    live = render(**taken_live(payloads), tmp_path=tmp_path)["live"]
    assert payloads["deps"][0]["strategy"] in live


def test_live_has_one_switch_per_connected_exchange(payloads, tmp_path):
    """Step 4 is one block per strategy×market, a child row per exchange, each with its own
    Off / Ask / Auto segmented switch and the price feed it reads."""
    live = render(**taken_live(payloads), tmp_path=tmp_path)["live"]
    assert 'role="radiogroup"' in live and live.count("segb") >= 3   # Off / Ask / Auto
    assert "demo" in live
    assert "prices from" in live
    assert "of 1 exchange" in live                                   # the "On N of M" summary
    assert "Stop everything" in live


def test_step4_shows_one_block_per_strategy_with_a_row_per_exchange(payloads, tmp_path):
    """The multi-exchange step 4: one block per strategy×market, a child row per connection,
    each with its own stakes, price feed, live state and Off/Ask/Auto switch, and a summary
    of how many of the entry's exchanges are switched on."""
    d = payloads["deps"][0]
    d["live"] = [{"venue": "Eval 100", "approval": "auto"},
                 {"venue": "HL test", "approval": "ask"},
                 {"venue": "Phoenix", "approval": "off"}]
    d["trading_on"] = ["Eval 100", "HL test"]            # 2 of 3 switched on
    tr = payloads["state"]["trading"]
    tr["connections"] = [
        {"name": "Eval 100", "kind": "fortell", "exchange": None, "testnet": False,
         "capital_usd": 100, "account_id": "9XYV", "baseline_equity": 100, "leverage": 1},
        {"name": "HL test", "kind": "ccxt", "exchange": "hyperliquid", "testnet": True, "leverage": 1},
        {"name": "Phoenix", "kind": "phoenix", "exchange": "phoenix", "testnet": False, "leverage": 1},
        {"name": "Binance demo", "kind": "ccxt", "exchange": "binanceusdm", "testnet": True, "leverage": 1},
    ]
    tr["positions"] = [{"connection": "Eval 100", "symbol": d["symbol"],
                        "strategy": d["strategy"], "side": "long"}]
    live = render(**payloads, tmp_path=tmp_path)["live"]
    # the summary and one block
    assert "On 2" in live and "of 3 exchange" in live
    # the three stakes, each from the shared helper and never "Real money" for the evaluation
    assert "Evaluation" in live and "Paper" in live and "Real money" in live
    # the price feed each row reads
    assert "prices from Fortell" in live
    assert "prices from Hyperliquid" in live
    assert "prices from Phoenix" in live
    # the account label built from saved fields, no venue call
    assert "Eval $100 · #9XYV" in live
    # live state and the selected mode per row
    assert "In a trade · long" in live
    assert "segb sel auto" in live                       # the evaluation is on Auto
    # a connection not yet on the entry can be added
    assert "+ Trade it on another exchange" in live
    assert "Binance demo" in live
    # each strategy's name opens its own strategy page, the market carried along
    assert ('class="mxopen" href="#strategy/' + d["strategy"] + "/" + d["symbol"]) in live


def test_live_shows_the_switch_off_rule_and_where_it_stands(payloads, tmp_path):
    taken_live(payloads, approval="auto")
    payloads["deps"][0]["live"][0]["switch_off_status"] = {
        "rule": {"max_drawdown_usd": 50.0, "max_losing_streak": 4}, "source": "deployment",
        "now": {"trades": 3, "drawdown_usd": 12.4, "losing_streak": 1, "win_rate_pct": 33.33},
        "switched_off": None, "problems": []}
    live = render(**payloads, tmp_path=tmp_path)["live"]
    assert "Switch-off rule" in live and "drawdown $50.00 · 4 losses in a row" in live
    assert "now 3 trades · drawdown $12.40 · streak 1 · win 33.33%" in live
    assert "mxrule fired" not in live


def test_live_says_why_the_rule_switched_it_off(payloads, tmp_path):
    taken_live(payloads, approval="off")
    payloads["deps"][0]["live"][0]["switch_off_status"] = {
        "rule": {"max_losing_streak": 4}, "source": "config", "now": {"trades": 4},
        "switched_off": {"at": 1796984340, "reason": "4 losing trades in a row reached your limit of 4"},
        "problems": []}
    live = render(**payloads, tmp_path=tmp_path)["live"]
    assert "mxrule fired" in live and "4 losing trades in a row reached your limit of 4" in live


def test_live_has_no_rule_line_without_a_rule(payloads, tmp_path):
    assert "Switch-off rule" not in render(**taken_live(payloads), tmp_path=tmp_path)["live"]


def test_live_says_the_stop_is_at_the_exchange(payloads, tmp_path):
    """Stronger reassurance than anything else on the page, and it was not on screen before."""
    live = render(**taken_live(payloads), tmp_path=tmp_path)["live"]
    assert "stop sits at the exchange" in live
    assert "Only you can switch these on" in live


def test_without_a_floor_the_toggles_are_disabled_and_say_why(payloads, tmp_path):
    payloads["state"]["trading"]["limits"]["max_total_loss_usd"] = None
    live = render(**taken_live(payloads), tmp_path=tmp_path)["live"]
    assert "until you set a floor" in live
    assert "disabled" in live


def test_the_strip_counts_what_is_at_each_step(payloads, tmp_path):
    strip = render(**payloads, tmp_path=tmp_path)["strip"]
    assert 'data-step="0"' in strip and 'data-step="3"' in strip
    assert "Describe" in strip and "Backtest" in strip and "Paper" in strip and "Live" in strip


def test_empty_steps_teach_instead_of_going_blank(payloads, tmp_path):
    for k in ("stages", "runs", "paper", "deps"):
        payloads[k] = {"runs": [], "rules": {"sharpe_min": 1.0, "max_drawdown_pct": 15.0,
                                             "trades_min": 80, "profit_factor_min": 1.2},
                       "rules_chosen_by_you": False} if k == "runs" else []
    out = render(**payloads, tmp_path=tmp_path)
    assert "Describe an idea in step 1" in out["backtest"]
    assert 'press "Try it on paper"' in out["paper"]
    assert "Nothing is trading yet" in out["live"]


# ----------------------------------------------------------------- the Library

LIB_HARNESS = """
const document = {querySelector: () => null};   // util's $ is real; there is just no page
__UTILSRC__
const scrollTo = () => {};
const getJSON = async () => ({});
__LIB__
Object.assign(L, __STATE__);
const out = {grid: null, detail: null};
try { out.grid = paintLibraryHTML(); } catch (e){ out.grid = "THREW: " + e.message; }
L.item = __ITEM__;
try { out.detail = libDetail(); } catch (e){ out.detail = "THREW: " + e.message; }
// the pure extractors and the schematic chooser, exercised directly
try {
  out.fn = {schem: {
      profile: schematicKey({family: "volume-orderflow", cluster: "Volume profile", name: "Value Area"}),
      oscillator: schematicKey({family: "momentum", name: "RSI"}),
      bands: schematicKey({family: "volatility", name: "Bollinger Bands"}),
      trend: schematicKey({family: "trend", name: "EMA Crossover"}),
      structure: schematicKey({family: "market-structure", name: "1-2-3 Reversal"}),
      glyph: schematicKey({family: "zzz-nope", name: "mystery"})}};
  const sec = {text: "The **Swing Length** (default 5) pins the pivot. The band holds 70% of volume with a close-based break.", bullets: []};
  out.fn.chips = sectionChips(sec);
  out.fn.take = sectionTakeaway(sec);
  out.fn.schemHasTitle = schematic("profile").indexOf("<title>") >= 0 && schematic("profile").indexOf("<desc>") >= 0;
} catch (e){ out.fn = "THREW: " + e.message; }
console.log(JSON.stringify(out));
"""


def library_source() -> str:
    src = module("library")
    src = src[:src.index("document.addEventListener")]
    # paintLibrary writes to the document; the HTML it builds is what is under test
    src = src.replace('function paintLibrary(force){\n  const el = $("#library");\n  if (!el) return;',
                      "function paintLibraryHTML(){")
    src = src.replace("  if (!L.data && !L.loading && !L.err) libLoad();\n", "")
    src = src.replace("""  if (force) el._h = null;
  if (setHTML(el, html)){
    const q = $("#libq");
    if (q && L.focusQ){ q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
  }
}""", "  return html;\n}")
    return src


def render_library(state, item, tmp_path) -> dict:
    src = (LIB_HARNESS.replace("__LIB__", library_source())
                      .replace("__STATE__", json.dumps(state))
                      .replace("__ITEM__", json.dumps(item))
                      .replace("__UTILSRC__", module("util")))
    f = tmp_path / "lib.js"
    f.write_text(src)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"the Library's render crashed:\n{r.stderr}"
    return json.loads(r.stdout)


@pytest.fixture
def lib_payloads():
    from dashboard import library
    if not library.available():
        pytest.skip("library/ is not installed in this checkout")
    return {
        "state": {"kind": "indicators", "q": "", "family": None, "sort": "popular",
                  "limit": 36, "about": library.summary(), "data": library.search(limit=6)},
        "item": {"kind": "concepts", **library.get("concepts", "value-area")},
    }


def test_the_library_renders_real_items(lib_payloads, tmp_path):
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    for k, html in out.items():
        assert not str(html).startswith("THREW:"), f"{k}: {html}"
    assert "Relevant" in out["grid"]
    assert "Indicators" in out["grid"] and "Concepts" in out["grid"]


def test_a_family_slug_is_never_shown_raw(lib_payloads, tmp_path):
    """Nobody reads "volume-orderflow"."""
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert ">volume-orderflow<" not in out["grid"]        # never as the label
    assert 'data-libfam="volume-orderflow"' in out["grid"]  # still the value sent back
    assert "Volume &amp; Flow" in out["grid"]               # as people read it


def test_the_library_never_calls_these_strategies(lib_payloads, tmp_path):
    """You cannot trade VWAP. Calling the Library strategies would fill step 2 with rows
    that cannot be backtested."""
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert "None is tradeable on its own" in out["grid"]      # in the tab's hover term
    assert "ready-made tools Claude can wire into a strategy" in out["grid"]
    assert 'class="tipterm"' in out["grid"] and "libintro" not in out["grid"]


def test_every_row_credits_luxalgo_and_the_page_links_back(lib_payloads, tmp_path):
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert "LuxAlgo" in out["grid"]
    assert "luxalgo.com/library" in out["grid"]
    assert "library/LICENSE" in out["grid"]


def test_an_item_says_what_to_ask_claude_for(lib_payloads, tmp_path):
    """The Library cannot build anything itself; the one useful action is the sentence to
    say in the chat."""
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert "Ask Claude for it in the chat" in out["detail"]
    assert "Build me a strategy that uses Value Area" in out["detail"]
    assert "data-libask=" in out["detail"]


def test_an_items_article_is_rendered_not_dumped(lib_payloads, tmp_path):
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert "<h1>Value Area</h1>" in out["detail"]
    assert "<pre>" in out["detail"]            # the calculation block
    assert "## What is a" not in out["detail"]  # not raw markdown


def test_an_items_licence_travels_with_it(lib_payloads, tmp_path):
    from dashboard import library
    item = {"kind": "indicators", **library.get("indicators", "1-2-3-reversal")}
    out = render_library({**lib_payloads["state"], "kind": "indicators"}, item, tmp_path)
    assert "CC BY-NC-SA 4.0" in out["detail"]
    assert "not from the code" in out["detail"]


def test_the_glance_extractors_only_use_the_articles_own_words(lib_payloads, tmp_path):
    """"How it reads" is a takeaway plus chips, both lifted from the article - the chips from
    its bold terms, defaults and numbers, never invented, and each short."""
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    fn = out["fn"]
    assert not isinstance(fn, str), fn       # the extractors did not throw
    chips = fn["chips"]
    assert 1 <= len(chips) <= 3
    assert all(len(c.split(" ")) <= 8 for c in chips)
    assert any("Swing Length" in c and "5" in c for c in chips)   # bold term + its default
    assert any("70%" in c for c in chips)                         # a number with context
    joined = " ".join(chips).lower()
    for token in joined.replace("%", " ").split():
        assert token in "the swing length default 5 pins the pivot the band holds 70 of volume with a close-based break"
    assert fn["take"] and fn["take"].endswith(".") and len(fn["take"]) <= 121


def test_the_schematic_is_chosen_by_family_and_is_marked_as_an_illustration(lib_payloads, tmp_path):
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    schem = out["fn"]["schem"]
    assert schem["profile"] == "profile"        # value area -> a volume-profile diagram
    assert schem["oscillator"] == "oscillator"
    assert schem["bands"] == "bands"
    assert schem["trend"] == "trend"
    assert schem["structure"] == "structure"
    assert schem["glyph"] == "glyph"            # a family with no schematic gets the default
    assert out["fn"]["schemHasTitle"]           # title + desc, so it is not read as real data
    # a concept has no image, so its hero is the schematic illustration
    assert 'class="lheromedia schem"' in out["detail"]
    assert "Illustration" in out["detail"]


def test_the_map_does_not_show_a_node_identical_to_the_centre(lib_payloads, tmp_path):
    """The 1-2-3 Reversal indicator implements the 1-2-3 Reversal concept: the two must not
    appear as two identical labels; the twin is prefixed with its kind."""
    from dashboard import library
    item = {"kind": "indicators", **library.get("indicators", "1-2-3-reversal")}
    out = render_library({**lib_payloads["state"], "kind": "indicators"}, item, tmp_path)
    d = out["detail"]
    assert "Concept: 1-2-3 Reversal" in d                         # the twin, kind-prefixed
    # no map node (a button) repeats the centre's bare name
    assert "<span>1-2-3 Reversal</span></button>" not in d
    assert 'title="1-2-3 Reversal"' in d                          # the twin still shows its full name
    assert 'title="Smart Money Concepts (SMC)"' in d              # a long label keeps its full name on hover


def test_an_empty_search_teaches_instead_of_going_blank(lib_payloads, tmp_path):
    state = {**lib_payloads["state"], "q": "zzzznothing",
             "data": {"kind": "indicators", "total": 0, "offset": 0, "items": []}}
    out = render_library(state, lib_payloads["item"], tmp_path)
    assert "Nothing matches" in out["grid"]
    assert "or just ask Claude" in out["grid"]


def test_the_tail_is_reachable_without_showing_all_of_it(lib_payloads, tmp_path):
    """1,657 rows at once is noise. The count says how many are left."""
    out = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)
    assert "Show more" in out["grid"]
    assert "left)" in out["grid"]


# ----------------------------------------------------------------- your profile

PROF_HARNESS = """
const document = {querySelector: () => null};
__UTILSRC__
const RULE_ROWS = __RULES__;
__PROF__
Object.assign(P, {data: __DATA__});
try { console.log(JSON.stringify({html: paintProfileHTML()})); }
catch (e){ console.log(JSON.stringify({html: "THREW: " + e.message})); }
"""


def profile_source() -> str:
    src = module("profile")
    src = src[:src.index("document.addEventListener")]
    src = src.replace('function paintProfile(force){\n  const el = $("#profile");\n  if (!el) return;',
                      "function paintProfileHTML(){")
    src = src.replace("  if (!P.data && !P.loading && !P.err) profLoad();\n", "")
    src = src.replace("  if (force) el._h = null;\n  setHTML(el, html);\n}", "  return html;\n}")
    return src


def rule_rows() -> str:
    src = module("desk")
    i = src.index("const RULE_ROWS = [")
    return src[src.index("[", i):src.index("];", i) + 1]


def render_profile(data, tmp_path) -> str:
    src = (PROF_HARNESS.replace("__PROF__", profile_source())
                       .replace("__RULES__", rule_rows())
                       .replace("__DATA__", json.dumps(data))
                       .replace("__UTILSRC__", module("util")))
    f = tmp_path / "prof.js"
    f.write_text(src)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"the profile render crashed:\n{r.stderr}"
    return json.loads(r.stdout)["html"]


def test_the_profile_shows_the_same_six_questions_the_chat_asks(strat_home, tmp_path):
    from dashboard import state
    html = render_profile(state.onboarding(), tmp_path)
    assert not html.startswith("THREW:"), html
    for q in state.ONBOARDING:
        assert q["ask"] in html, q["key"]
        assert q["why"] in html, q["key"]


def test_an_unanswered_question_is_marked_and_counted(strat_home, tmp_path):
    from dashboard import state
    html = render_profile(state.onboarding(), tmp_path)
    assert "7 still unanswered" in html
    assert "not answered" in html
    assert "never re-asks something you have already told it" in html


def test_an_answer_given_in_the_chat_shows_up_here(strat_home, tmp_path):
    """The requirement in one test: answered in the chat, visible on the dashboard."""
    from dashboard import state
    state.answer("experience", "none")
    state.answer("trader_type", "swing")
    html = render_profile(state.onboarding(), tmp_path)
    assert 'data-prof="experience" data-val="none" aria-pressed="true"' in html
    assert 'data-val="swing" aria-pressed="true"' in html
    assert "from your chat" in html          # pre-filled, shown for confirmation
    assert "2 still unanswered" not in html  # five left, not two


def test_the_money_questions_take_a_number(strat_home, tmp_path):
    from dashboard import state
    state.answer("max_total_loss_usd", 250)
    html = render_profile(state.onboarding(), tmp_path)
    assert 'data-profmoney="max_total_loss_usd"' in html
    assert 'value="250"' in html      # JSON 250.0 is a JS number, so String() drops the .0
    assert 'data-profmoney="capital"' in html


def test_the_pass_rules_are_editable_here_too_and_point_at_the_desk(strat_home, tmp_path):
    """Step 2 and this page read and write the same four values, so they cannot disagree."""
    from dashboard import state
    html = render_profile(state.onboarding(), tmp_path)
    assert 'data-rule="sharpe_min"' in html
    assert "Steadiness" in html and "Sharpe ratio" in html
    assert "Also on step 2 of the Desk" in html


def test_several_venues_can_be_chosen(strat_home, tmp_path):
    from dashboard import state
    state.answer("venues", ["binance", "fortell"])
    html = render_profile(state.onboarding(), tmp_path)
    assert html.count('aria-pressed="true"') >= 2
    assert "Pick as many as you like" in html
    assert "with your own login" in html


def test_the_page_says_the_answers_never_leave_the_machine(strat_home, tmp_path):
    from dashboard import state
    html = render_profile(state.onboarding(), tmp_path)
    assert "Nothing here is sent anywhere" in html


# ----------------------------------------------------------------- the address bar

HASH_HARNESS = """
const S = {view: "desk", sel: null, idea: null};
const D = {step: 0};
const L = {kind: "indicators", item: null};
const LIB_KINDS = [["indicators"], ["concepts"], ["repos"]];
const T = {sub: "overview"};
const setPane = () => {};
const libOpen = () => {};
const location = {hash: ""};
const DET = {kind: null, strategy: "", symbol: "", n: null};
const openDetail = (kind, strategy, key) => {
  DET.kind = kind; DET.strategy = strategy;
  if (kind === "paper") DET.symbol = String(key || "").toUpperCase(); else DET.n = key == null ? null : +key;
};
const closeDetail = () => { DET.kind = null; };
const history = {replaceState: (a, b, h) => { location.hash = h.replace(/^#?/, "#"); }};
const decodeURIComponent_ = decodeURIComponent;
__HASH__
const out = [];
for (const view of ["desk", "library", "profile", "trading"]) {
  S.view = view;
  if (view === "desk") D.step = 2;
  writeHash();
  const written = location.hash;
  // forget everything, then read the address back
  S.view = null; D.step = 0;
  readHash();
  out.push([view, written, S.view, D.step]);
}
// a detail page is a place: the address has to bring it back, not the step behind it
S.view = "desk"; D.step = 1; openDetail("bt", "a-real-one", 3);
writeHash();
const btHash = location.hash;
closeDetail(); D.step = 0;
readHash();
out.push(["detail/bt", btHash, DET.kind + "/" + DET.strategy + "/" + DET.n, D.step]);
D.step = 2; openDetail("paper", "a-real-one", "BTCUSDT");
writeHash();
const pHash = location.hash;
closeDetail();
readHash();
out.push(["detail/paper", pHash, DET.kind + "/" + DET.strategy + "/" + DET.symbol, D.step]);
closeDetail();
S.view = "library";
for (const kind of LIB_KINDS.map(k => k[0])) {
  L.kind = kind;
  writeHash();
  const written = location.hash;
  L.kind = null;
  readHash();
  out.push(["library/" + kind, written, S.view, L.kind]);
}
console.log(JSON.stringify(out));
"""


def hash_source() -> str:
    src = module("app")
    w = src.index("function writeHash(){")
    r = src.index("function readHash(){")
    return src[w:src.index("\n}", w) + 2] + "\n" + src[r:src.index("\n}", r) + 2]


def test_every_view_survives_a_reload(tmp_path):
    """writeHash used to fall through for anything it did not know about, so opening the
    Desk rewrote the address to another view and the next reload landed there instead. The
    Desk could be reached and never returned to."""
    f = tmp_path / "hash.js"
    f.write_text(HASH_HARNESS.replace("__HASH__", hash_source()))
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = json.loads(r.stdout)
    for view, written, got, step in rows:
        if view == "detail/bt":
            assert written == "#desk/1/bt/a-real-one/3", written
            assert got == "bt/a-real-one/3" and step == 1
            continue
        if view == "detail/paper":
            assert written == "#desk/2/paper/a-real-one/BTCUSDT", written
            assert got == "paper/a-real-one/BTCUSDT" and step == 2
            continue
        if view.startswith("library/"):
            # the router knew two library kinds while the address bar wrote three, so the
            # Repos tab came back as Indicators on every reload
            assert "library/" + str(step) == view, f"{view} wrote {written}, came back {step}"
            continue
        assert got == view, f"{view} wrote {written} and came back as {got}"
    # and the Desk remembers which step was open
    desk = next(x for x in rows if x[0] == "desk")
    assert desk[1] == "#desk/2" and desk[3] == 2


def test_compare_draws_both_curves_on_one_axis(payloads, tmp_path):
    """Same window, same start, so the only difference is the rules beside them. Two numbers
    without their curves is a table, not a comparison."""
    for i, r in enumerate(payloads["runs"]["runs"]):
        r["equity_curve"] = [[j * 1000, 10000 + j * (10 + i * 5)] for j in range(60)]
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "<svg class=\"chart\"" in bt
    assert bt.count("<path d=\"M") >= 2          # one line per try
    assert "swatch" in bt                        # and a way to tell them apart


def test_runs_without_a_curve_say_so_rather_than_drawing_nothing(payloads, tmp_path):
    bt = render(**payloads, tmp_path=tmp_path)["backtest"]
    assert "before curves were kept" in bt


def test_an_empty_desk_leads_with_the_hero(payloads, tmp_path):
    """An empty desk is the one moment the product has to explain itself, so it is the
    biggest thing on the page."""
    payloads["stages"] = [{"strategy": "x", "stage": "describe", "built": False, "runs": 0,
                           "latest_run": None, "markets": [], "timeframe": "1h"}]
    out = render(**payloads, tmp_path=tmp_path)
    assert "Let's find your first strategy" in out["describe"]
    assert "before any money is involved" in out["describe"]
    assert "class=\"prompt\"" in out["describe"]
    assert "locked" in out["strip"]              # later steps are visibly not reachable yet


def test_a_desk_with_strategies_drops_the_hero_for_a_header(payloads, tmp_path):
    out = render(**payloads, tmp_path=tmp_path)
    assert "Let's find your first strategy" not in out["describe"]
    assert "locked" not in out["strip"]


def test_describe_is_the_two_column_layout_the_design_has(payloads, tmp_path):
    """Ideas to start from IS the thumbnail teaser, with Claude's status beside it -- not
    three cards stacked, and not a list of rows."""
    d = render(**payloads, tmp_path=tmp_path)["describe"]
    # the card headings, not the word anywhere: "Claude" is in the lead sentence too
    assert d.index("<h2>Ideas to start from</h2>") < d.index("<h2>Claude</h2>")
    assert 'class="g2"' in d
    assert "See the whole library" in d
    assert "Waiting for you in the chat" in d


def test_the_claude_panel_shows_what_claude_did_recently(payloads, tmp_path):
    """Step 1's Claude panel is a feed of what Claude actually did, read from the trade
    journal (source "claude"), newest first and in plain words - not a static placeholder
    with a decorative orb."""
    now = int(time.time())
    payloads["state"]["trading"]["journal"] = [
        {"at": now - 120, "event": "trade_settings", "source": "claude", "mode": "auto",
         "strategy": "gap-fade", "symbol": "WLD"},
        {"at": now - 600, "event": "trade_settings", "source": "claude", "mode": "off",
         "strategy": "gap-fade", "symbol": "CRV"},
        {"at": now - 900, "event": "limits_set", "source": "claude",
         "changed": {"max_total_loss_usd": 6}},
        {"at": now - 1200, "event": "kill_switch", "source": "claude", "on": True},
        {"at": now - 1500, "event": "trade_settings", "source": "dashboard", "mode": "auto",
         "symbol": "ZRXUSDT"},     # the user did this one in the dashboard, not Claude
    ]
    d = render(**payloads, tmp_path=tmp_path)["describe"]
    assert "Switched WLD to auto" in d
    assert "Stopped watching CRV" in d
    assert "Set the loss floor to $6" in d
    assert "Turned the kill switch on" in d
    assert "cwait-orb" not in d                 # the decorative orb is gone
    assert "ZRXUSDT" not in d                   # a dashboard action is not Claude's


def test_the_claude_panel_waits_quietly_when_claude_has_done_nothing(payloads, tmp_path):
    payloads["state"]["trading"]["journal"] = []
    d = render(**payloads, tmp_path=tmp_path)["describe"]
    assert "Waiting for you in the chat" in d
    assert "what it changes shows up here" in d
    assert "sees on its next" in d               # the kept point: Claude reads the page's state
    assert "cwait-orb" not in d


def test_describe_opens_with_the_three_cards_then_the_grid(payloads, tmp_path):
    d = render(**payloads, tmp_path=tmp_path)["describe"]
    assert d.index("steps3") < d.index('class="g2"')
    for heading in ("You say it", "Claude writes and tests it", "Then it runs on pretend money"):
        assert heading in d


def test_the_nav_is_the_four_the_design_has():
    """Signals and Ideas are gone. The old three-column screen and the ideas tab were the
    architecture this replaces, so leaving them in the rail left two products in one page.

    Connections joined them: it is where you hand the thing your money, which is not a tab
    under Trading. Trading itself is out of the rail for now -- #trading still answers, and
    the kill switch and approvals ride the bar on every screen."""
    html = PAGE.read_text() + "".join(f.read_text() for f in sorted(STATIC.glob("*.js")))
    views = sorted(set(re.findall(r'data-view="([a-z]+)"', html)))
    assert views == ["connections", "desk", "library", "profile"]
    assert 'id="v-active"' not in html and 'id="v-ideas"' not in html
    assert "paintWatch" not in html and "paintIdeas" not in html


def test_nothing_in_a_scrolling_pane_is_allowed_to_shrink():
    """The panes are flex columns inside a viewport-bounded main. Without this the four-step
    strip collapses to a line on any step tall enough to overflow -- it is the most
    compressible thing on the page, so it goes first, and only on the tall steps."""
    assert "#desk > *,#library > *,#profile > *{flex:0 0 auto}" in PAGE.read_text()


def test_an_indicator_card_credits_and_dates_it(lib_payloads, tmp_path):
    """The author row the design has: a mark, who made it, and when - not the family, which
    is already a filter above the grid."""
    grid = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)["grid"]
    assert 'class="indcard"' in grid
    assert '<span class="lux">LuxAlgo</span>' in grid
    assert re.search(r"<span>[A-Z][a-z]{2} \d{1,2}, \d{4}</span>", grid), "no date on the card"
    assert "View indicator" in grid
    assert 'class="addbtn"' in grid           # the one action: hand it to Claude


def test_a_concept_card_says_how_many_tools_use_it(lib_payloads, tmp_path):
    state = {**lib_payloads["state"], "kind": "concepts"}
    from dashboard import library
    state["data"] = library.search(kind="concepts", limit=6)
    grid = render_library(state, lib_payloads["item"], tmp_path)["grid"]
    assert 'class="concard"' in grid
    assert "implementation" in grid or "Reference entry" in grid
    assert "thumb" not in grid                # a picture of an idea is decoration


def test_every_family_is_offered_and_empty_ones_are_dimmed(lib_payloads, tmp_path):
    """Somebody looking for Wyckoff should see that it exists and is empty, rather than
    wonder whether they searched it wrong."""
    grid = render_library(lib_payloads["state"], lib_payloads["item"], tmp_path)["grid"]
    assert 'data-libfam=""' in grid and ">All<" in grid
    assert "Wyckoff" in grid and "SMC / ICT" in grid
    assert 'class="n"' in grid                # each chip carries its count


def test_every_icon_in_a_card_is_sized_and_stroked():
    """An svg with no size and no fill is a black triangle the height of the card: the
    browser defaults to filling it and scaling it to whatever room there is."""
    css = PAGE.read_text()
    rule = re.search(r"\.indcard svg,\.concard svg\{([^}]*)\}", css)
    assert rule, "no sizing rule for icons inside cards"
    for need in ("width:14px", "height:14px", "fill:none", "stroke:currentColor"):
        assert need in rule.group(1), need


def test_concepts_get_their_own_family_counts(lib_payloads, tmp_path):
    """A family can be full of indicators and empty of concepts, so the chips cannot share
    one set of counts."""
    from dashboard import library
    state = {**lib_payloads["state"], "kind": "concepts",
             "data": library.search(kind="concepts", limit=6)}
    grid = render_library(state, lib_payloads["item"], tmp_path)["grid"]
    assert "Implementations" in grid                  # the filter that ranks a concept
    assert 'data-libimpl="5"' in grid
    assert "Relevant" not in grid                     # sorting by chart-adds means nothing here


def test_the_desk_and_the_library_use_the_width_they_are_given():
    """Both are made of rows and a grid, and both read worse broken in half. Only the
    profile is capped, because a form is read rather than scanned."""
    css = PAGE.read_text()
    for pane in ("#desk", "#library"):
        rule = re.search(re.escape(pane) + r"\{([^}]*)\}", css).group(1)
        assert "max-width" not in rule, f"{pane} is capped: {rule}"
    assert "max-width:720px" in re.search(r"#profile\{([^}]*)\}", css).group(1)


def test_a_repo_card_says_what_it_is_and_why_it_is_here(lib_payloads, tmp_path):
    """Two sentences, because a link and a name is a bookmark: what the project is, and
    what it is worth to somebody building a strategy in this tool."""
    from dashboard import library
    state = {**lib_payloads["state"], "kind": "repos",
             "data": library.search(kind="repos", limit=6)}
    grid = render_library(state, lib_payloads["item"], tmp_path)["grid"]
    assert 'class="repocard"' in grid
    assert 'class="reposays"' in grid and 'class="repowhy"' in grid
    assert 'href="https://github.com/' in grid
    assert 'rel="noopener noreferrer"' in grid         # a link out, opened safely
    assert 'class="addbtn"' in grid                    # and the sentence to hand Claude
    assert "Repos" in grid                             # the fourth segment


def test_a_desk_that_has_not_loaded_does_not_claim_to_be_empty(payloads, tmp_path):
    """D.stages is null until the first load lands, which is "not known yet", not "nothing
    here". Treating the two the same showed the empty-desk hero and locked steps 2 to 4 for
    as long as the endpoints took -- on a cold start, long enough to read as "my strategies
    are gone"."""
    out = render(**{**payloads, "stages": None}, tmp_path=tmp_path, teaser="unloaded")
    assert "Let's find your first strategy" not in out["describe"]
    assert "locked" not in out["strip"]
    assert "Loading the library" in out["describe"]       # honest about what it is doing


def test_a_desk_that_has_loaded_and_is_empty_still_leads_with_the_hero(payloads, tmp_path):
    out = render(**{**payloads, "stages": []}, tmp_path=tmp_path, teaser="unloaded")
    assert "Let's find your first strategy" in out["describe"]
    assert "locked" in out["strip"]


def test_a_desk_that_could_not_be_read_says_so(payloads, tmp_path):
    """Otherwise a server that stopped answering looks exactly like a desk with nothing on
    it, and the user is told to describe their first strategy."""
    out = render(**{**payloads, "stages": None}, tmp_path=tmp_path, error="server answered 500")
    assert "Could not read the Desk" in out["error"]
    assert "server answered 500" in out["error"]
    assert "Nothing has been changed" in out["error"]


# ── the detail pages: a row, opened ──────────────────────────────────────────────────

def test_a_row_is_a_door_to_its_detail_page(payloads, tmp_path):
    """Clicking a strategy used to do nothing at all, which is the whole reason these pages
    exist. Both steps open the same way."""
    out = render(**payloads, tmp_path=tmp_path)
    assert 'data-detopen="bt|a-real-one"' in out["backtest"]
    assert 'data-detopen="paper|a-real-one|BTCUSDT"' in out["paper"]
    assert "rowopen" in out["backtest"] and "rowopen" in out["paper"]
    # in step 3 the row opens the paper track but the name opens the strategy's own page,
    # carrying the market; the whole row still opens the paper screen
    assert 'class="rowopen stratlink" href="#strategy/a-real-one/BTCUSDT"' in out["paper"]


def test_the_backtest_detail_shows_what_the_row_cannot(payloads, details, tmp_path):
    bt = render(**payloads, **details, tmp_path=tmp_path)["bt_detail"]
    assert not bt.startswith("THREW:"), bt
    assert "Step 2 · Backtest" in bt                     # the way back
    assert "Did it pass your rules?" in bt               # the verdict, rule by rule
    assert "On the months it never saw" in bt            # out of sample
    assert "How the trades went" in bt                   # the spread of wins and losses
    assert "Every trade" in bt and "<table>" in bt
    assert '<svg class="chart"' in bt                    # the equity curve
    assert "Tested on" in bt and "Costs charged" in bt


def test_the_backtest_detail_judges_a_run_by_the_rules_it_was_judged_on(payloads, details, tmp_path):
    """A rule moved last week did not judge a run made last month. The thresholds come from
    the run record, so an old run never reports against today's numbers."""
    details["bt_detail"]["data"]["rules"] = {"sharpe_min": 2.5, "max_drawdown_pct": 4.0,
                                             "trades_min": 500, "profit_factor_min": 3.0}
    payloads["runs"]["rules"] = {"sharpe_min": 0.1, "max_drawdown_pct": 99.0,
                                 "trades_min": 1, "profit_factor_min": 0.1}
    bt = render(**payloads, **details, tmp_path=tmp_path)["bt_detail"]
    assert "at least 2.5" in bt and "no more than 4" in bt


def test_a_run_made_before_trades_were_kept_says_so(payloads, details, tmp_path):
    """Old runs in runs.jsonl have no trades and no curve. That is a different thing from a
    strategy that took none, and the page must not read as the second."""
    details["bt_detail"]["data"].pop("trades")
    details["bt_detail"]["data"]["equity_curve"] = []
    bt = render(**payloads, **details, tmp_path=tmp_path)["bt_detail"]
    assert "before curves were kept" in bt
    assert "trade list was not kept" in bt


def test_the_paper_detail_reads_paper_against_the_backtest(payloads, details, tmp_path):
    """The comparison is the only reason paper runs at all, so it is the centre of the page
    rather than a footnote."""
    p = render(**payloads, **details, tmp_path=tmp_path)["paper_detail"]
    assert not p.startswith("THREW:"), p
    assert "Step 3 · Paper" in p                         # the way back
    assert "Paper against the backtest" in p
    assert "Holding right now" in p and "Last closed trade" in p
    assert "Ready for real money?" in p
    assert "Where it came from" in p                     # and the run it is a forward test of
    assert "Every trade on paper" in p and "<table>" in p


def test_the_paper_detail_waits_rather_than_inventing_numbers(payloads, details, tmp_path):
    """Before 50 candles the track has no metrics at all. Five dashes and a drawn curve
    would both be claims; the page says what it is waiting for instead."""
    d = details["paper_detail"]["data"]
    d["metrics"], d["trades"], d["equity_curve"], d["closed"] = None, None, [], []
    d["bars"], d["bars_need"], d["timeframe"] = 11, 50, "4h"
    d["says"] = "Started yesterday. Too early to say anything yet."
    p = render(**payloads, **details, tmp_path=tmp_path)["paper_detail"]
    assert "Too early to say anything yet." in p
    assert "11 / 50 candles" in p
    assert "about 7 more days" in p                      # 39 candles x 4 hours
    assert "Nothing to compare yet" in p


def test_a_paper_track_longer_than_the_price_history_says_where_it_starts(payloads, details, tmp_path):
    d = details["paper_detail"]["data"]
    d["complete"] = False
    d["from_ts"] = (d["since"] + 86_400 * 5) * 1000
    p = render(**payloads, **details, tmp_path=tmp_path)["paper_detail"]
    assert "part of the run" in p
    assert "no price history on hand" in p


def test_step_four_shows_no_feed_while_nothing_trades_real_money(payloads, tmp_path):
    """Paper lines under "Real money, your say-so" read as money moving, which is the one
    mistake this page must never make. Three strategies on paper and nothing live is a step
    with nothing to report."""
    out = render(**payloads, tmp_path=tmp_path)
    assert out["feed"] != ""                     # the other steps still have their feed
    assert out["feed_live"] == ""


def test_step_four_reports_only_what_real_money_did(payloads, tmp_path):
    out = render(**taken_live(payloads), tmp_path=tmp_path, feed='<div class="frow">LONG</div>')
    assert "trading live" in out["feed_live"]
    assert "watching on paper" not in out["feed_live"]
    assert "watching on paper" in out["feed"]    # and step 3's wording is untouched


# ------------------------------------------------- a strategy that is not ready asks first

NOT_READY_HARNESS = """
const document = {querySelector: () => null};
__UTILSRC__
const log = [];
let dialog = null, calls = [];
const conns = () => [{name: "fortell-eval", testnet: false}];
const askConfirm = d => { dialog = d; };
const getJSON = async u => { log.push(["load", u]); return {stages: [], paper: [], deployments: []}; };
const loadState = async () => {};
const S = {data: null, offset: 0}; const scrollTo = () => {};
let replies = [];
const post = async (path, body) => {
  calls.push(body);
  const r = replies.shift();
  if (r) { const e = new Error(r.error); e.data = r; throw e; }
  return {promoted: {}};
};
__DESK__
(async () => {
  const notReady = {error: "x is not ready", not_ready: true, missing: {days: 30, trades: 18}};
  replies = [notReady];
  const asked = await tradeLive("x", "ETHUSDT", "fortell-eval", false);
  const first = {asked, dialog, calls: calls.slice()};
  dialog.onOk(); await new Promise(r => setTimeout(r, 10));
  // a plain refusal is still an error, and never opens the dialog
  dialog = null; replies = [{error: "no such venue"}];
  let thrown = null;
  try { await tradeLive("x", "ETHUSDT", "fortell-eval", false); } catch (e) { thrown = e.message; }
  console.log(JSON.stringify({first, calls, thrown, dialogAfterPlain: dialog, log}));
})();
"""


def test_not_ready_asks_in_plain_words_then_goes_anyway_on_yes(tmp_path):
    src = (NOT_READY_HARNESS.replace("__UTILSRC__", module("util"))
           .replace("__DESK__", desk_source()))
    f = tmp_path / "notready.js"
    f.write_text(src)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["first"]["asked"] is True and "anyway" not in out["first"]["calls"][0]
    d = out["first"]["dialog"]
    assert d["danger"] is True and d["ok"] == "Trade it anyway" and d["cancel"] == "Not yet"
    assert "30 more days and 18 more trades" in d["body"]
    assert "--anyway" not in d["body"] and ".py" not in d["body"]
    assert out["calls"][1]["anyway"] is True        # only the yes sends it again
    assert len(out["calls"]) == 3 and "anyway" not in out["calls"][2]   # asking alone sent nothing more
    assert out["thrown"] == "no such venue" and out["dialogAfterPlain"] is None


# ── the strategy page ─────────────────────────────────────────────────────────
# The page is rendered in node against the real /api/strategy payload, the way the Desk's
# own steps are, so a renamed field breaks the test rather than blanking the panel. It reuses
# the Library's schematic and glance helpers, so those are inlined too (its private `sico` is
# renamed to dodge the one name it shares with the strategy module -- separate modules in the
# browser, one scope in this harness).

STRAT_HARNESS = """
const document = {querySelector: () => null, addEventListener: () => {}};
__UTILSRC__
const scrollTo = () => {};
const history = {length: 1, back: () => {}};
const location = {hash: ""};
const S = {data: __PAGE__, offset: 0};
__FMTSRC__
const feedHTML = () => "";
const askConfirm = () => {};
const trading = () => (S.data && S.data.trading) || {};
const conns = () => (S.data && S.data.trading && S.data.trading.connections) || [];
const positions = () => (S.data && S.data.trading && S.data.trading.positions) || [];
const getJSON = async () => ({});
const post = async () => ({});
const writeHash = () => {};
const paint = () => {};
const loadState = async () => {};
const qs = {get: () => null};
__TRADING__
__LIBRARY__
__DESK__
__STRATEGY__
Object.assign(D, __DESK_STATE__);
Object.assign(STRAT, __STRAT_STATE__);
const out = {};
try { out.html = strategyHTML(__STRAT_DATA__); }
catch (e){ out.html = "THREW: " + e.message; }
console.log(JSON.stringify(out));
"""


def strat_library_source() -> str:
    """The Library's pure helpers, without its document listeners. Its private ``sico`` is
    renamed: it is the one identifier it shares with the strategy module, and in this one
    script scope two ``const``s of a name collide (the browser keeps the modules apart)."""
    src = module("library")
    src = src[:src.index("document.addEventListener")]
    return src.replace("const sico =", "const _unused_lib_sico =", 1)


def strategy_source() -> str:
    """The strategy page, without the listener that needs a document."""
    src = module("strategy")
    return src[:src.index("document.addEventListener")]


def render_strategy(strat, deps, paper, state, tmp_path, name="a-real-one", symbol="") -> str:
    src = (STRAT_HARNESS
           .replace("__UTILSRC__", module("util"))
           .replace("__FMTSRC__", fmt_source())
           .replace("__TRADING__", trading_source())
           .replace("__LIBRARY__", strat_library_source())
           .replace("__DESK__", desk_source())
           .replace("__STRATEGY__", strategy_source())
           .replace("__PAGE__", json.dumps(state))
           .replace("__DESK_STATE__", json.dumps({"paper": paper, "deps": deps, "stages": []}))
           .replace("__STRAT_STATE__", json.dumps({"name": name, "symbol": symbol}))
           .replace("__STRAT_DATA__", json.dumps(strat)))
    f = tmp_path / "strat.js"
    f.write_text(src)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"the strategy page's render crashed:\n{r.stderr}"
    html = json.loads(r.stdout)["html"]
    assert not html.startswith("THREW:"), html
    return html


@pytest.fixture
def strat_info(seeded):
    """The real /api/strategy payload for the seeded strategy, built the way the endpoint
    builds it -- a strategy with two recorded runs and a paper deployment."""
    from dashboard import strategy_page
    return strategy_page.info("a-real-one")


def test_the_strategy_page_renders_with_a_backtest(payloads, strat_info, tmp_path):
    html = render_strategy(strat_info, payloads["deps"], payloads["paper"],
                           payloads["state"], tmp_path)
    assert "a-real-one" in html                              # the hero names it
    assert "Where it runs" in html
    assert 'href="#desk/2/paper/a-real-one/BTCUSDT"' in html  # the paper line opens the paper screen
    assert "Backtest" in html
    assert 'href="#desk/1/bt/a-real-one/2"' in html          # the latest recorded run, linked
    assert "passed" in html
    assert "How it trades" in html
    assert "Recent activity" in html
    assert "For agents" in html
    assert "No backtest saved" not in html                   # it has one


def test_the_strategy_page_renders_without_a_backtest(payloads, strategy_factory, tmp_path):
    """A strategy backtested in bulk outside the dashboard has no recorded run. The page says
    so plainly and never shows an error."""
    from dashboard import strategy_page
    strategy_factory(name="bulk-tested", lookback=50,
                     body="return {'action': 'hold'}", extra_front="tags: [breakout]\n")
    info = strategy_page.info("bulk-tested")
    html = render_strategy(info, [], [], payloads["state"], tmp_path)
    assert "Could not read it" not in html and "THREW" not in html
    assert "No backtest saved in the dashboard yet" in html
    assert "Ask Claude to backtest it" in html
    assert "Breakout" in html                                # the kind, from its tags


def test_the_strategy_page_shows_live_status_per_connection(strat_info, tmp_path):
    """Where it runs lists each exchange the strategy trades on, with its mode, account label
    and whether it is in a trade -- the same facts step 4 shows, read-only here. The live
    venues come from the endpoint's deployments; the live position from the page's state."""
    strat_info = {**strat_info, "deployments": [
        {"strategy": "a-real-one", "symbol": "BTCUSDT", "paper": {"since": 0},
         "live": [{"venue": "Eval 100", "approval": "auto"}], "trading_on": ["Eval 100"],
         "stage": "live"}]}
    paper = [{"strategy": "a-real-one", "symbol": "BTCUSDT", "days": 60, "trades": 41,
              "metrics": {"net_pnl": 640.0, "return_pct": 6.4}}]
    state = {"trading": {"connections": [
        {"name": "Eval 100", "kind": "fortell", "exchange": None, "testnet": False,
         "capital_usd": 100, "account_id": "9XYV", "baseline_equity": 100}],
        "positions": [{"connection": "Eval 100", "symbol": "BTCUSDT",
                       "strategy": "a-real-one", "side": "long"}]}}
    html = render_strategy(strat_info, [], paper, state, tmp_path)
    assert "Auto" in html and "Evaluation" in html
    assert "Eval $100 · #9XYV" in html
    assert "In a trade · long" in html
    assert "60 days · 41 trades" in html                     # the paper line, after costs


def test_a_highlighted_market_is_marked(strat_info, payloads, tmp_path):
    """#strategy/<name>/<symbol> highlights that one market in Where it runs, and nothing else."""
    html = render_strategy(strat_info, payloads["deps"], payloads["paper"],
                           payloads["state"], tmp_path, symbol="BTCUSDT")
    assert '<div class="wrunrow hl">' in html                 # the named market is marked
    assert html.count('class="wrunrow hl"') == 1              # only that one


def test_every_step_and_detail_title_links_to_the_strategy_page(payloads, details, tmp_path):
    """The whole point: a strategy's name opens its own page everywhere it appears."""
    out = render(**payloads, **details, tmp_path=tmp_path)
    assert 'class="rowopen stratlink" href="#strategy/a-real-one"' in out["backtest"]   # step 2
    assert 'href="#strategy/a-real-one/BTCUSDT"' in out["paper"]                         # step 3
    assert 'href="#strategy/a-real-one' in out["bt_detail"]                              # run page title
    assert 'href="#strategy/a-real-one/BTCUSDT"' in out["paper_detail"]                  # paper title


# ---- paper and the exchange, said apart when they disagree (issue #55) ----

def _paper_long_live_nothing(payloads, journal):
    """Paper took a long; on the Fortell evaluation (Auto) nothing is open."""
    d = payloads["deps"][0]
    d["live"] = [{"venue": "Eval 100", "approval": "auto"}]
    d["trading_on"] = ["Eval 100"]
    tr = payloads["state"]["trading"]
    tr["connections"] = [{"name": "Eval 100", "kind": "fortell", "exchange": None, "testnet": False,
                          "capital_usd": 100, "account_id": "9XYV", "baseline_equity": 100, "leverage": 1}]
    tr["positions"] = []
    tr["journal"] = journal
    payloads["state"]["active"] = [{
        "strategy": d["strategy"], "symbol": d["symbol"], "state": "In LONG", "price": 101.0,
        "open_trade": {"side": "long", "entry": 100.0, "entry_ts": int(time.time() - 3600) * 1000},
        "connections": [{"connection": "Eval 100", "mode": "auto"}]}]
    return d


def _today_at(h, m):
    t = time.localtime()
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1)))


def test_a_failed_live_entry_is_not_shown_as_in_a_long(payloads, tmp_path):
    """Issue #55 (5): the live entry failed (Fortell did not answer in time), the paper run took
    the trade, and the card still read "In LONG" as if Fortell held it."""
    d = _paper_long_live_nothing(payloads, [])
    payloads["state"]["trading"]["journal"] = [
        {"at": _today_at(14, 0), "event": "failed", "strategy": "another", "symbol": "ETHUSDT",
         "connection": "Eval 100", "error": "another market's failure says nothing about this one"},
        {"at": _today_at(13, 0), "event": "failed", "strategy": d["strategy"], "symbol": d["symbol"],
         "connection": "Eval 100", "error": "Fortell POST /perps/open failed: timed out"}]
    out = render(**payloads, tmp_path=tmp_path)
    said = "Paper: in a long · Fortell: nothing open (entry failed 13:00)"
    assert said in out["live"]                     # step 4, the exchange's own row
    assert said in out["paper"]                    # step 3, under the paper row
    assert "In a trade" not in out["live"]


def test_a_refused_or_skipped_entry_says_which(payloads, tmp_path):
    d = _paper_long_live_nothing(payloads, [])
    payloads["state"]["trading"]["journal"] = [
        {"at": _today_at(9, 5), "event": "rejected", "strategy": d["strategy"], "symbol": d["symbol"],
         "connection": "Eval 100", "reasons": ["over the daily loss limit"]}]
    assert "Fortell: nothing open (entry refused by your limits 09:05)" in render(**payloads, tmp_path=tmp_path)["live"]


def test_a_close_after_the_miss_is_what_the_row_reports(payloads, tmp_path):
    """The newest word wins: an exchange close after the failure explains the empty row."""
    d = _paper_long_live_nothing(payloads, [])
    payloads["state"]["trading"]["journal"] = [
        {"at": _today_at(20, 29), "event": "closed", "strategy": d["strategy"], "symbol": d["symbol"],
         "connection": "Eval 100", "reason": "stop-loss hit at the exchange"},
        {"at": _today_at(13, 0), "event": "failed", "strategy": d["strategy"], "symbol": d["symbol"],
         "connection": "Eval 100", "error": "timed out"}]
    assert "Fortell: nothing open (closed 20:29)" in render(**payloads, tmp_path=tmp_path)["live"]


def test_when_paper_and_the_exchange_agree_nothing_extra_is_said(payloads, tmp_path):
    d = _paper_long_live_nothing(payloads, [])
    payloads["state"]["trading"]["positions"] = [{"connection": "Eval 100", "symbol": d["symbol"],
                                                  "strategy": d["strategy"], "side": "long"}]
    out = render(**payloads, tmp_path=tmp_path)
    assert "In a trade · long" in out["live"]
    assert "Paper:" not in out["live"] and "Paper:" not in out["paper"]


def test_an_exchange_holding_what_paper_closed_says_both(payloads, tmp_path):
    d = _paper_long_live_nothing(payloads, [])
    payloads["state"]["active"][0]["open_trade"] = None
    payloads["state"]["trading"]["positions"] = [{"connection": "Eval 100", "symbol": d["symbol"],
                                                  "strategy": d["strategy"], "side": "long"}]
    out = render(**payloads, tmp_path=tmp_path)
    assert "In a trade · long · paper has nothing open" in out["live"]
    assert "Paper: nothing open · Fortell: in a long" in out["paper"]


def test_an_exchange_switched_off_is_not_compared_with_paper(payloads, tmp_path):
    _paper_long_live_nothing(payloads, [])
    payloads["deps"][0]["live"] = [{"venue": "Eval 100", "approval": "off"}]
    payloads["state"]["active"][0]["connections"] = [{"connection": "Eval 100", "mode": "off"}]
    out = render(**payloads, tmp_path=tmp_path)
    assert "Paper:" not in out["live"] and "Paper:" not in out["paper"]


def test_the_strategy_page_says_paper_and_live_apart(strat_info, tmp_path):
    strat_info = {**strat_info, "deployments": [
        {"strategy": "a-real-one", "symbol": "BTCUSDT", "paper": {"since": 0},
         "live": [{"venue": "Eval 100", "approval": "auto"}], "trading_on": ["Eval 100"], "stage": "live"}]}
    paper = [{"strategy": "a-real-one", "symbol": "BTCUSDT", "days": 60, "trades": 41,
              "metrics": {"net_pnl": 640.0, "return_pct": 6.4}}]
    state = {"active": [{"strategy": "a-real-one", "symbol": "BTCUSDT",
                         "open_trade": {"side": "long", "entry": 100.0, "entry_ts": 0}}],
             "trading": {"connections": [
                 {"name": "Eval 100", "kind": "fortell", "exchange": None, "testnet": False,
                  "capital_usd": 100, "account_id": "9XYV", "baseline_equity": 100}],
                 "positions": [],
                 "journal": [{"at": _today_at(13, 0), "event": "failed", "strategy": "a-real-one",
                              "symbol": "BTCUSDT", "connection": "Eval 100", "error": "timed out"}]}}
    html = render_strategy(strat_info, [], paper, state, tmp_path)
    assert "Paper: in a long · Fortell: nothing open (entry failed 13:00)" in html
