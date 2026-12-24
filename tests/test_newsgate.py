"""The optional news check: a stop between backtest and paper, and between paper and live."""
import json
import re
import time

import pytest

from dashboard import cli, dashboard as dash, deployments, newsgate, paper, spec, state, trader

SRC = "https://example.com/notice | Exchange notice | 2026-12-20"


@pytest.fixture
def gated(built, tmp_path, monkeypatch):
    """The built strategy, with a news check added to its strategy.md."""
    def make(block="true"):
        f = built.path / "strategy.md"
        text = re.sub(r"^news_check:.*\n", "", f.read_text(), flags=re.M)
        f.write_text(text.replace("---\n", f"---\nnews_check: {block}\n", 1))
        return spec.get(built.name)
    return make


@pytest.fixture
def connected(strat_home):
    state.write_json(trader.CONNECTIONS, {"demo": {"kind": "fake", "exchange": "binanceusdm", "testnet": True}})
    return "demo"


def run(capsys, *argv):
    capsys.readouterr()
    code = 0
    try:
        cli.main(list(argv))
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else None


def passed(name, symbol="BTCUSDT", verdict="pass", **kw):
    return state.record_run(name, symbols=[symbol], verdict=verdict, costs={"fee_bps": 4, "slippage_bps": 2},
                            metrics={"return_pct": 5.0, "trades": 90}, **kw)


def concern(s, step="paper", decision=None, **kw):
    return newsgate.record(s.news_check, s.name, "BTCUSDT", step, "concern", decision, "Delisting on Friday.",
                           [newsgate.parse_source(SRC)], **kw)


def clear(s, step="paper"):
    return newsgate.record(s.news_check, s.name, "BTCUSDT", step, "clear", None, "", [newsgate.parse_source(SRC)])


def say(s, choice, step="paper"):
    """The user's answer to what the page shows now."""
    shown = newsgate.status(s.news_check, s.name, "BTCUSDT", step)["check"]
    return newsgate.answer(s.news_check, s.name, "BTCUSDT", step, choice, about=shown and shown["id"])


# ----------------------------------------------------------------- opt in

def test_a_strategy_without_it_is_never_held(built):
    assert spec.get(built.name).news_check == {}
    assert deployments.send_to_paper(built.name, "BTCUSDT")["mode"] == "paper"
    assert deployments.stages()[0]["news"] == [] and deployments.stages()[0]["news_check"] is None


def test_switching_it_on_and_off_in_the_strategy_file(gated):
    assert gated("true").news_check == {"before": ["paper", "live"], "decide": "agent", "max_age_hours": 24}
    assert gated("false").news_check == {}
    c = gated("{decide: user, before: live, max_age_hours: 6}").news_check
    assert c == {"before": ["live"], "decide": "user", "max_age_hours": 6}


@pytest.mark.parametrize("bad, word", [
    ({"decide": "robot"}, "decide"), ({"before": ["backtest"]}, "before"), ({"before": []}, "before"),
    ({"max_age_hours": 0}, "max_age_hours"), ({"max_age_hours": True}, "max_age_hours"),
    ({"feeds": 1}, "unknown"), ("yes please", "true, false")])
def test_a_wrong_block_is_named(bad, word):
    assert any(word in e for e in newsgate.validate(bad))


# ----------------------------------------------------------------- before paper

def test_paper_is_held_until_someone_looked(gated):
    s = gated()
    with pytest.raises(newsgate.Hold, match="news-check"):
        deployments.send_to_paper(s.name, "BTCUSDT")
    assert deployments.load() == []
    clear(s)
    assert deployments.send_to_paper(s.name, "BTCUSDT")["mode"] == "paper"


def test_a_check_is_for_one_market_only(gated):
    s = gated()
    clear(s)
    with pytest.raises(newsgate.Hold):
        deployments.send_to_paper(s.name, "ETHUSDT")


def test_the_agent_decides_a_concern_by_default(gated):
    s = gated()
    with pytest.raises(ValueError, match="--decision"):
        concern(s)
    concern(s, decision="reject")
    with pytest.raises(newsgate.Hold, match="Delisting on Friday"):
        deployments.send_to_paper(s.name, "BTCUSDT")
    concern(s, decision="go")               # it may look again and change its own mind
    assert deployments.send_to_paper(s.name, "BTCUSDT")


def test_waiting_ends_by_asking_for_a_new_look_not_by_opening(gated):
    s = gated()
    concern(s, decision="wait", recheck_hours=5)
    st = lambda after: newsgate.status(s.news_check, s.name, "BTCUSDT", "paper", now=time.time() + after)
    assert st(0)["state"] == "wait"
    assert (st(6 * 3600)["state"], st(6 * 3600)["ok"]) == ("needed", False)


def test_a_check_goes_stale(gated):
    s = gated("{max_age_hours: 12}")
    clear(s)
    st = lambda h: newsgate.status(s.news_check, s.name, "BTCUSDT", "paper", now=time.time() + h * 3600)
    assert st(11)["ok"] and not st(13)["ok"] and st(13)["state"] == "needed"


def test_a_strategy_already_on_paper_is_left_alone(built, gated):
    first = deployments.send_to_paper(built.name, "BTCUSDT")
    s = gated()
    assert deployments.send_to_paper(s.name, "BTCUSDT") == first


# ----------------------------------------------------------------- the user's say

def test_with_decide_user_a_concern_waits_for_them(gated):
    s = gated("{decide: user}")
    with pytest.raises(ValueError, match="user decides"):
        concern(s, decision="go")
    concern(s)
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    assert st["state"] == "waiting_user" and not st["ok"]
    with pytest.raises(ValueError, match="waiting for the user"):
        clear(s)                            # an agent cannot make its own warning go away
    say(s, "go", "paper")
    assert deployments.send_to_paper(s.name, "BTCUSDT")


def test_an_agent_cannot_undo_the_users_no(gated):
    s = gated()
    say(s, "reject", "paper")
    for again in (lambda: clear(s), lambda: concern(s, decision="go")):
        with pytest.raises(ValueError, match="the user said no"):
            again()
    say(s, "recheck", "paper")
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["state"] == "needed"
    clear(s)
    assert deployments.send_to_paper(s.name, "BTCUSDT")


def test_the_users_answer_keeps_the_headlines_it_was_about(gated):
    s = gated("{decide: user}")
    concern(s)
    a = say(s, "reject", "paper")
    assert a["found"] == "Delisting on Friday." and a["sources"][0]["title"] == "Exchange notice"


def test_there_is_no_command_to_answer_for_the_user():
    text = cli.build_parser().format_help()
    assert "news-check" in text and "news-answer" not in text
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["news-check", "x", "--symbol", "B", "--answer", "go"])


# ----------------------------------------------------------------- before live

def test_live_needs_its_own_check(gated, connected):
    s = gated()
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    with pytest.raises(newsgate.Hold, match="live"):
        deployments.go_live(s.name, "BTCUSDT", connected)
    clear(s, "live")
    assert deployments.go_live(s.name, "BTCUSDT", connected)["mode"] == "live"


def test_before_live_a_concern_is_always_the_users(gated, connected):
    s = gated("{decide: agent}")
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    with pytest.raises(ValueError, match="as always before live"):
        concern(s, "live", decision="go")
    concern(s, "live")
    with pytest.raises(newsgate.Hold):
        deployments.go_live(s.name, "BTCUSDT", connected)
    say(s, "go", "live")
    assert deployments.go_live(s.name, "BTCUSDT", connected)


def test_one_already_trading_is_not_asked_again_but_switching_back_on_is(gated, connected, monkeypatch):
    s = gated()
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    clear(s, "live")
    deployments.go_live(s.name, "BTCUSDT", connected)
    later = time.time() + 40 * 3600
    monkeypatch.setattr(newsgate.time, "time", lambda: later)
    assert deployments.go_live(s.name, "BTCUSDT", connected, approval="auto")["approval"] == "auto"
    deployments.stop_live(s.name, "BTCUSDT")
    with pytest.raises(newsgate.Hold, match="more than 24 hours old"):
        deployments.go_live(s.name, "BTCUSDT", connected)


def test_the_old_trade_command_is_held_too(gated, connected):
    s = gated()
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    with pytest.raises(newsgate.Hold):
        dash.set_trade_settings(s.name, "BTCUSDT", connected, "ask", "cli")


# ----------------------------------------------------------------- what is stored

@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "ftp://a.com/x", "https://", "notes.txt",
                                 "https://user:pw@example.com/", "https://a.com/x y", "https://a.com/\nx", "//a.com",
                                 "https://a.com/" + "x" * 600])
def test_only_plain_web_addresses_are_kept(url):
    with pytest.raises(ValueError):
        newsgate.source(url)


def test_headlines_are_stored_as_short_plain_text():
    s = newsgate.source("https://example.com/a", "Big\x1b[31m\nnews‮  now " + "x" * 400)
    assert "\n" not in s["title"] and "\x1b" not in s["title"] and "‮" not in s["title"]
    assert s["title"].startswith("Big [31m news now") and len(s["title"]) <= newsgate.MAX_TITLE
    assert newsgate.source("https://example.com/a")["title"] == "example.com"


def test_a_source_is_read_from_one_typed_line():
    p = newsgate.parse_source
    assert p(SRC) == {"url": "https://example.com/notice", "title": "Exchange notice", "published": "2026-12-20"}
    assert p("https://a.com | Up | down | sideways")["title"] == "Up | down | sideways"
    assert "published" not in p("https://a.com | Something")


def test_a_check_says_where_it_looked(gated):
    s = gated()
    with pytest.raises(ValueError, match="where you looked"):
        newsgate.record(s.news_check, s.name, "BTCUSDT", "paper", "clear")
    with pytest.raises(ValueError, match="reason"):
        newsgate.record(s.news_check, s.name, "BTCUSDT", "paper", "concern", "reject", "",
                        [newsgate.parse_source(SRC)])


def test_a_line_cut_short_is_skipped_and_the_next_answer_is_not_lost_with_it(gated, strat_home):
    s = gated()
    clear(s)
    with open(strat_home / newsgate.FILE, "a") as f:
        f.write('{"strategy": "' + s.name)
    say(s, "reject", "paper")
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["state"] == "rejected"


# ----------------------------------------------------------------- the command line

def test_the_brief_gives_the_agent_what_it_needs(gated, capsys):
    s = gated()
    passed(s.name, "ETHUSDT")
    passed(s.name)
    code, out = run(capsys, "news-check", s.name, "--symbol", "btcusdt")
    b = out["brief"]
    assert code == 0 and out["status"]["state"] == "needed" and b["asset"] == "BTCUSDT"
    assert b["backtest"]["run"] == 2 and b["backtest"]["same_market"] and b["backtest"]["return_pct"] == 5.0
    assert b["who_decides_a_concern"] == "agent" and "--decision" in b["record"]["something_found"]
    assert any("data" in h.lower() for h in b["how"])


def test_a_clear_check_starts_paper_when_this_market_passed(gated, capsys):
    s = gated()
    passed(s.name)
    code, out = run(capsys, "news-check", s.name, "--symbol", "BTCUSDT", "--result", "clear", "--source", SRC)
    assert code == 0 and out["promoted"]["mode"] == "paper"
    assert state.read_journal()[-2]["event"] == "news_check"


@pytest.mark.parametrize("symbol, verdict", [("BTCUSDT", "fail"), ("ETHUSDT", "pass")])
def test_it_does_not_start_paper_on_a_market_that_did_not_pass(gated, capsys, symbol, verdict):
    s = gated()
    passed(s.name, symbol, verdict)
    code, out = run(capsys, "news-check", s.name, "--symbol", "BTCUSDT", "--result", "clear", "--source", SRC)
    assert code == 0 and "promoted" not in out and "not started" in out["next"] and deployments.load() == []


def test_a_clear_check_never_goes_live_by_itself(gated, capsys, connected):
    s = gated()
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    code, out = run(capsys, "news-check", s.name, "--symbol", "BTCUSDT", "--result", "clear", "--source", SRC)
    assert code == 0 and out["recorded"]["step"] == "live" and "user's own decision" in out["next"]
    assert [d["mode"] for d in deployments.load()] == ["paper"]


def test_a_strategy_without_a_check_says_how_to_add_one(built, capsys):
    code, _ = run(capsys, "news-check", built.name, "--symbol", "BTCUSDT")
    assert "news_check: true" in str(code)


# ----------------------------------------------------------------- was it right?

def test_what_was_held_back_is_measured_from_the_day_it_was_first_held(gated, monkeypatch):
    s = gated()
    asked = []

    def track(strategy, symbol, cfg, since=None):
        asked.append(since)
        return {"days": 3.0, "trades": 4, "metrics": {"return_pct": -2.5, "max_drawdown_pct": 3.0}}
    monkeypatch.setattr(paper, "track", track)
    t0 = int(time.time()) - 9 * 86400
    monkeypatch.setattr(newsgate.time, "time", lambda: t0)
    concern(s, decision="wait")
    monkeypatch.setattr(newsgate.time, "time", lambda: t0 + 5 * 86400)
    concern(s, decision="reject")
    row, = newsgate.held_back(state.load_config())
    assert asked == [t0] and row["held_since"] == t0 and row["decision"] == "reject"
    assert "would have lost 2.5%" in row["says"]
    concern(s, decision="go")
    assert newsgate.held_back(state.load_config()) == []


def test_the_track_can_be_measured_without_a_paper_deployment(built, candles):
    since = candles[120]["ts"] // 1000
    t = paper.track(built.name, "BTCUSDT", state.load_config(), candles=candles, since=since)
    assert t["since"] == since and t["trades"] is not None
    with pytest.raises(ValueError, match="not running on paper"):
        paper.track(built.name, "BTCUSDT", state.load_config(), candles=candles)


# ----------------------------------------------------------------- what the page is told

def test_the_desk_is_told_the_next_step_of_each_market(gated, connected):
    s = gated()
    passed(s.name)
    row = lambda: next(r for r in deployments.stages() if r["strategy"] == s.name)["news"]
    assert [(r["symbol"], r["step"], r["state"]) for r in row()] == [("BTCUSDT", "paper", "needed")]
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    assert [(r["step"], r["state"]) for r in row()] == [("live", "needed")]
    clear(s, "live")
    deployments.go_live(s.name, "BTCUSDT", connected)
    assert row() == []


def test_a_market_that_did_not_pass_is_not_asked_about_the_news(gated):
    """A market whose newest backtest did not pass is not ready for paper, so the desk does not say
    it needs a news check. A market with a check already on file is still shown."""
    s = gated()
    passed(s.name, "BTCUSDT", verdict="fail")
    row = lambda: next(r for r in deployments.stages() if r["strategy"] == s.name)["news"]
    assert row() == []                                       # a failed backtest is not news-check noise
    concern(s, decision="reject")                            # but a recorded check is never dropped
    assert [(r["symbol"], r["step"], r["state"]) for r in row()] == [("BTCUSDT", "paper", "rejected")]


# ----------------------------------------------------------------- crossing and broken files

def test_a_yes_never_covers_news_the_user_did_not_see(gated):
    s = gated()
    old = concern(s, decision="wait")
    new = concern(s, decision="reject")
    assert old["id"] != new["id"]
    for about in (old["id"], None):
        with pytest.raises(newsgate.Hold, match="changed since"):
            newsgate.answer(s.news_check, s.name, "BTCUSDT", "paper", "go", about=about)
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["state"] == "rejected"
    newsgate.answer(s.news_check, s.name, "BTCUSDT", "paper", "go", about=new["id"])


def test_a_strategy_file_that_cannot_be_read_never_opens_the_live_step(gated, connected):
    s = gated()
    clear(s)
    deployments.send_to_paper(s.name, "BTCUSDT")
    concern(s, "live")
    (s.path / "strategy.md").write_text("no settings here")
    with pytest.raises(ValueError):
        deployments.go_live(s.name, "BTCUSDT", connected, approval="auto")
    assert [d["mode"] for d in deployments.load()] == ["paper"]


@pytest.mark.parametrize("headers, code", [({}, 403), ({"Sec-Fetch-Site": "same-origin"}, 200)])
def test_the_answer_is_taken_from_the_page_and_not_from_a_script(strategy_factory, headers, code):
    """Holding the page's token is not enough: a script that read it is not the user."""
    import json
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    from dashboard import dashboard as dash
    s = strategy_factory(name="asks-for-news")
    md = s.path / "strategy.md"
    md.write_text(md.read_text().replace("---\n", "---\nnews_check: true\n", 1))
    handler = type("H", (dash._Handler,), {"live": dash.Live(state.load_config()), "token": "tok", "port": 0})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    body = {"strategy": s.name, "symbol": "BTCUSDT", "step": "live", "answer": "go", "check": None}
    req = urllib.request.Request(f"http://127.0.0.1:{handler.port}/api/news-check/answer", json.dumps(body).encode(),
                                 method="POST", headers={"X-Opentradingagents-Token": "tok", **headers})
    try:
        with urllib.request.urlopen(req) as r:
            got = r.status
    except urllib.error.HTTPError as e:
        got = e.code
    finally:
        srv.shutdown()
    assert got == code
    assert len(newsgate.read(s.name)) == (1 if code == 200 else 0)
