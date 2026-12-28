"""The chance to pass an account's rules, or to be in profit (dashboard/odds.py). Offline, with a
fixed seed; made-up names and results only."""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from dashboard import cli, deployments, floor_odds, odds, state

ROOT = Path(__file__).resolve().parents[1]
DAY_MS = 86_400_000


def plain(rs):
    return [(float(r), None) for r in rs]


def ask(dated, source="paper", risk=1.0, **kw):
    kw.setdefault("paths", 2000)
    return odds.report(dated, source, risk_sizes=[risk], **kw)


def row(rep):
    assert rep["ok"], rep["says"]
    return rep["rows"][0]["yours"]


def ruin(up, down, days=None):
    """Exact chances for a fair +1/-1 walk to reach +up before -down, by adding up every state."""
    at, won, lost = {0: 1.0}, 0.0, 0.0
    for _ in range(days or 5000):
        nxt = {}
        for x, p in at.items():
            for y in (x + 1, x - 1):
                if y >= up:
                    won += p / 2
                elif y <= -down:
                    lost += p / 2
                else:
                    nxt[y] = nxt.get(y, 0.0) + p / 2
        at = nxt
    return won, lost


# ------------------------------------------------------------------ cases with a known answer

def test_a_sure_win_and_a_sure_loss():
    # the sums only: a report refuses a pool like this (test_one_sided_histories_say_nothing)
    rules = {"target": 5, "max_loss": 5, "daily_loss": None, "daily_stop": None, "days": None, "min_days": 0}
    ten_days, ten_trades = [[[0]] * 10] * 50, [[0] * 10] * 50
    assert odds._pass_shares(ten_days, [1.0], 1.0, rules)["pass"] == 1.0
    assert odds._pass_shares(ten_days, [-1.0], 1.0, rules)["total_loss"] == 1.0
    assert odds._profit_shares(ten_trades, [1.0], 1.0, 5) == {"profit": 1.0, "touch_loss": 0.0}
    assert odds._profit_shares(ten_trades, [-1.0], 1.0, 5) == {"profit": 0.0, "touch_loss": 1.0}


@pytest.mark.parametrize("up,down", [(3, 3), (8, 5), (2, 6)])
def test_a_fair_coin_passes_as_often_as_the_exact_answer(up, down):
    coin = [(r, d) for d, r in enumerate([1.0, -1.0] * 10)]        # one trade a day
    won, lost = ruin(up, down, 90)
    got = row(ask(coin, target=up, max_loss=down, paths=8000))
    assert got["pass"] == pytest.approx(won, abs=0.02) and got["total_loss"] == pytest.approx(lost, abs=0.02)
    assert won + lost == pytest.approx(1, abs=0.15) and won == pytest.approx(down / (up + down), abs=0.09)


def test_with_no_edge_a_coin_stays_a_coin_and_an_edge_shows_as_a_gap():
    coin = ask(plain([1, -1] * 20), target=4, max_loss=4)["rows"][0]
    assert coin["yours"] == coin["no_edge"]
    good = ask(plain([2, -1] * 20), target=6, max_loss=6)["rows"][0]
    assert good["yours"]["pass"] > good["no_edge"]["pass"] + 0.2
    assert sum(odds.no_edge([2.0, -1.0, 3.5])) == pytest.approx(0)


# ------------------------------------------------------------------ days, limits and deadlines

def test_a_daily_limit_of_the_rules_only_bites_when_losses_share_a_day():
    together = [x for d in range(0, 14, 2) for x in [(-1.0, d)] * 3 + [(1.0, d + 1)] * 3]
    apart = [(-1.0, d) for d in range(21)] + [(1.0, d) for d in range(21, 42)]
    rules = dict(target=50, max_loss=50, daily_loss=2.5, days=10)
    assert row(ask(together, **rules))["daily_loss"] > 0.9
    assert row(ask(apart, **rules))["daily_loss"] == 0.0


def test_your_own_daily_limit_stops_the_day_and_does_not_end_the_account():
    hist = [x for d in range(0, 10, 2) for x in [(-1.0, d)] * 4 + [(1.0, d + 1)]]
    free = row(ask(hist, target=99, max_loss=8, days=2))
    held = row(ask(hist, target=99, max_loss=8, daily_stop=2, days=2))
    assert free["total_loss"] > 0.15 and free["daily_loss"] == 0
    assert held == {"pass": 0.0, "total_loss": 0.0, "daily_loss": 0.0, "deadline": 1.0, "undecided": 0.0}


def test_a_deadline_fails_and_no_deadline_is_undecided():
    slow = [(1.0, d * 5) for d in range(24)] + [(-1.0, 2)]        # a win every fifth day, one loss
    assert row(ask(slow, target=5, max_loss=5, days=3))["deadline"] == 1.0
    rep = ask(slow, target=500, max_loss=5)
    assert rep["days_ahead"] == odds.DAYS_AHEAD and row(rep)["undecided"] == 1.0


def test_min_days_holds_a_pass_back():
    day = [(5.0, 0)] * 24 + [(-1.0, 0)]
    assert row(ask(day, target=3, max_loss=9, days=2, min_days=1))["pass"] == 1.0
    assert row(ask(day, target=3, max_loss=9, days=2, min_days=3))["pass"] == 0.0


def test_days_without_a_trade_count():
    assert odds.day_blocks([(1.0, 4), (-1.0, 6), (2.0, 6)]) == [[0], [], [1, 2]]
    five_in_ten_days = [(1.0, 0), (1.0, 0), (1.0, 0), (-1.0, 9), (1.0, 9)]
    hist = [(r, d + 10 * k) for k in range(5) for r, d in five_in_ten_days]
    assert ask(hist, target=2, max_loss=2)["trades_per_day"] == 0.5


def test_several_strategies_use_only_the_days_they_share():
    old = [(1.0, d) for d in range(0, 100)]
    new = [(-1.0, d) for d in range(80, 120)]
    got = odds.shared_days([old, new])
    assert {d for _, d in got} == set(range(80, 100)) and len(got) == 40
    assert len(odds.shared_days([old, [(1.0, 500)]])) == 101      # nothing shared: all of it
    assert len(odds.shared_days([old, plain([1])])) == 101


def test_a_history_without_dates_says_what_it_assumed():
    rep = ask(plain([1, -1] * 10), target=3, max_loss=3)
    assert rep["drawn"] == "trades" and "no dates" in rep["says"]


# ------------------------------------------------------------------ honesty

def test_a_short_history_has_a_wide_range_and_a_long_one_a_narrow_one():
    short = ask(plain([2, -1, -1, 2, -1, 2] * 4), target=5, max_loss=5)["range"]
    long = ask(plain([2, -1, -1, 2, -1, 2] * 60), target=5, max_loss=5)["range"]
    assert short["high"] - short["low"] > 2 * (long["high"] - long["low"])


def test_it_says_when_the_history_could_be_luck():
    weak = ask(plain([1, -1, 1, -1, 1] * 5), target=5, max_loss=5)
    strong = ask(plain([2, -1, 2] * 80), target=5, max_loss=5)
    assert weak["could_be_luck"] and "could still be luck" in weak["says"]
    assert not strong["could_be_luck"] and "luck" not in strong["says"]


def test_the_same_question_gets_the_same_answer():
    a, b = (ask(plain([1, -1, 2, -1, .5] * 5), target=4, max_loss=4, days=9) for _ in range(2))
    assert a == b


def test_a_backtest_says_that_it_flatters_and_no_size_is_called_best():
    rep = odds.report(plain([2, -1] * 10), "backtest", max_risk=2.0, target=8, max_loss=5, days=20, paths=300)
    assert "backtests flatter" in rep["says"] and "your decision" in rep["says"]
    assert not re.search(r"\b(best|recommend|should)\b", rep["says"])
    assert [r["risk_per_trade_usd"] for r in rep["rows"]] == [2.0, 1.5, 1.0]


@pytest.mark.parametrize("dated,kw,short", [
    ([1, -1, 1], dict(target=5, max_loss=5), "not enough trades"),
    ([1, -1] * 10, dict(target=5), "no loss limit"),
    ([1, -1] * 10, dict(target=5, max_loss=0), "loss limit reached"),
    ([1, -1] * 10, dict(target=-1, max_loss=5), "target reached"),
    ([1, -1] * 10, dict(target=5, max_loss=5, days=0), "deadline passed")])
def test_it_refuses_in_plain_words(dated, kw, short):
    rep = ask(plain(dated), **kw)
    assert rep["ok"] is False and rep["short"] == short and rep["says"].endswith(".")


def test_five_winners_print_no_chance_to_pass():
    """Five wins drawn again and again are only ever wins: "100% to pass" would say nothing."""
    for n in (5, odds.MIN_TRADES - 1):
        rep = ask(plain([1] * n), target=5, max_loss=5)
        assert rep["ok"] is False and rep["short"] == "not enough trades" and "rows" not in rep
        assert "%" not in rep["says"] and f"{n}, and it needs at least 20" in rep["says"]
    assert ask(plain([1, -1] * 10), target=5, max_loss=5)["ok"]                # 20 is enough


@pytest.mark.parametrize("r,short", [(1.0, "no losing trade yet"), (-1.0, "no winning trade yet")])
def test_one_sided_histories_say_nothing(r, short):
    """However many there are, a history with only one kind of result can only repeat it."""
    for kw in (dict(target=5, max_loss=5), dict(max_loss=5)):
        rep = ask(plain([r] * 60), **kw)
        assert rep["ok"] is False and rep["short"] == short and "rows" not in rep and "%" not in rep["says"]


def test_a_mixed_history_never_reads_as_certain():
    # 39 wins of 2 to one loss of 1: no path of the 2000 misses the target, which is still not 100%.
    good = ask(plain([2] * 39 + [-1]), target=5, max_loss=30)
    assert row(good)["pass"] == 1.0 and good["says"].startswith("Over 99% chance to pass")
    bad = ask(plain([-2] * 39 + [1]), target=30, max_loss=5)
    assert row(bad)["pass"] == 0.0 and bad["says"].startswith("Under 1% chance to pass")
    for says in (good["says"], bad["says"], ask(plain([-2] * 39 + [1]), max_loss=5)["says"]):
        assert not re.search(r"(?<!\d)(100|0)%", says), says


def test_a_short_live_history_gives_way_to_a_longer_one(monkeypatch):
    """Seven live trades are enough for the floor odds and too few here, so this reads on to the
    backtest instead of refusing. With nothing longer, it says seven, not none."""
    from dashboard import trader
    monkeypatch.setattr(deployments, "summary", lambda: [{"strategy": "sample-trend", "symbol": "ZEPH", "paper": None}])
    monkeypatch.setattr(trader, "journal", lambda n: [])
    monkeypatch.setattr(floor_odds, "live_r_dated", lambda rows, names: [(1.0, 1), (-1.0, 2)] * 3 + [(1.0, 3)])
    runs = [{"n": 1, "trades": [{"r": (-1.0) ** i, "symbol": "ZEPH", "exit_ts": (20_000 + i) * DAY_MS} for i in range(30)]}]
    monkeypatch.setattr(state, "read_runs", lambda name: runs)
    assert floor_odds.collect_r_multiples(CFG, None)["source"] == "live"             # as before
    got = odds.collect(CFG, None)
    assert got["source"] == "backtest" and len(got["groups"][0]) == 30
    runs[0]["trades"] = runs[0]["trades"][:3]
    rep = odds.reports(CFG, FLOORS, odds.collect(CFG, None), {}, paths=200)["connections"]["demo-exchange"]
    assert rep["ok"] is False and "yet: 7, and it needs at least 20" in rep["says"]


def test_it_needs_a_risk_per_trade():
    assert odds.report(plain([1, -1] * 10), "paper", target=5, max_loss=5)["short"] == "no risk per trade"


def test_the_page_version_is_quick():
    busy = [((1.5 if i % 5 < 2 else -1.0), i // 10) for i in range(600)]    # ten trades a day
    t = time.time()
    odds.report(busy, "backtest", max_risk=0.01, target=99, max_loss=99, paths=odds.PAGE_PATHS)
    assert time.time() - t < 15                                             # nothing ends early


# ------------------------------------------------------------------ from the account

FLOORS = {"demo-exchange": {"account_loss": 1.0, "max_total_loss_usd": 6.0, "venue_loss_room": 4.0}}
CFG = {"limits": {"max_risk_per_trade_usd": 1.0, "max_daily_loss_usd": 3.0}}


def accounts(**summary):
    return {"demo-exchange": {"summary": summary}}


def pool(rs=(2, -1, -1, 2, 1, -1) * 4):
    return {"source": "live", "groups": [[(float(r), d) for d, r in enumerate(rs)]]}


def test_the_rules_come_from_the_account_and_typed_ones_win():
    acc = accounts(to_target_usd=8.0, days_left=12.4)
    rep = odds.reports(CFG, FLOORS, pool(), acc, paths=200)["connections"]["demo-exchange"]
    assert rep["question"] == "pass" and rep["rules"] == {
        "target": 8.0, "max_loss": 4.0, "daily_loss": None, "daily_stop": 3.0, "days": 12.4, "min_days": 0}
    rep = odds.reports(CFG, FLOORS, pool(), acc, typed={"target": 2.0, "days": 5.0}, paths=200)
    assert rep["connections"]["demo-exchange"]["rules"]["target"] == 2.0


def test_an_account_without_a_target_gets_the_profit_question():
    rep = odds.reports(CFG, FLOORS, pool(), {}, paths=200)["connections"]["demo-exchange"]
    assert rep["question"] == "profit" and rep["rows"][0]["yours"]["touch_loss"] is not None


def test_a_target_from_the_start_is_turned_into_what_is_left():
    rep = odds.reports(CFG, FLOORS, pool(), accounts(profit_target_usd=8.0, equity_usd=103.0, capital_usd=100.0), paths=200)
    assert rep["connections"]["demo-exchange"]["rules"]["target"] == 5.0


def test_a_pooled_backtest_counts_only_the_markets_it_runs_on(monkeypatch):
    trades = [{"r": 1.0, "symbol": s, "exit_reason": "target", "exit_ts": (20_000 + d) * DAY_MS}
              for d in range(6) for s in ("ZEPH", "AAA", "BBB")]
    monkeypatch.setattr(deployments, "summary", lambda: [{"strategy": "sample-trend", "symbol": "ZEPH", "paper": None}])
    monkeypatch.setattr(state, "read_runs", lambda name: [{"n": 1, "trades": trades}])
    got = floor_odds.collect_r_multiples(CFG, None)
    assert got["n"] == 18 and got["source"] == "backtest"            # the floor odds are as before
    assert [len(g) for g in got["groups"]] == [6] and got["groups"][0][0] == (1.0, 20_000)


def test_live_and_paper_results_keep_the_day_they_closed():
    rows = [{"at": 5 * 86_400, "event": "opened", "connection": "c", "strategy": "s", "symbol": "ZEPH", "side": "long",
             "entry": 100.0, "stop": 90.0, "qty": 1.0},
            {"at": 6 * 86_400 + 5, "event": "closed", "connection": "c", "strategy": "s", "symbol": "ZEPH", "side": "long",
             "entry": 100.0, "qty": 1.0, "pnl": 20.0}]
    assert floor_odds.live_r_dated(rows) == [(2.0, 6)] and floor_odds.live_r_multiples(rows) == [2.0]
    assert floor_odds.trade_r_dated([{"r": 1, "exit_ts": 7 * DAY_MS * 1000}])[0][0] == 1.0
    assert floor_odds.trade_r_dated([{"r": 1, "exit_ts": 20_000 * DAY_MS}, {"r": 2, "exit_reason": "end"}]) == [(1.0, 20_000)]


# ------------------------------------------------------------------ the command

@pytest.fixture
def saved(strategy_factory, monkeypatch):
    strategy_factory(name="sample-trend")
    state.record_run("sample-trend", trades=[
        {"r": r, "exit_reason": "target", "exit_ts": (20_000 + i) * DAY_MS} for i, r in enumerate([2, -1, -1, 2, 1, -1] * 4)])


def test_the_command_works_without_a_connection_and_writes_nothing(saved, capsys):
    before = {p: p.read_bytes() for p in state.home().rglob("*") if p.is_file()}
    cli.main(["odds", "--strategy", "sample-trend", "--target", "8", "--max-loss", "5", "--days", "30",
              "--risk-usd", "1", "0.5", "--paths", "300"])
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and out["question"] == "pass" and len(out["rows"]) == 2 and out["trades_used"] == 24
    assert before == {p: p.read_bytes() for p in state.home().rglob("*") if p.is_file()}


def test_the_command_names_the_next_step(saved, strategy_factory, capsys):
    strategy_factory(name="sample-new")
    for args, words in ((["--strategy", "sample-new"], "backtest sample-new"), ([], "--strategy")):
        with pytest.raises(SystemExit) as e:
            cli.main(["odds", *args])
        assert words in str(e.value)
    cli.main(["odds", "--strategy", "sample-trend", "--target", "8", "--risk-usd", "1"])
    assert "--max-loss" in json.loads(capsys.readouterr().out)["says"]
    with pytest.raises(SystemExit):
        cli.main(["odds", "--strategy", "sample-trend", "--target", "-8"])


def test_a_named_connection_is_the_only_one_reported(monkeypatch, capsys):
    from dashboard import live_accounts, trader
    two = {"demo-exchange": FLOORS["demo-exchange"], "demo-other": FLOORS["demo-exchange"]}
    read = []
    monkeypatch.setattr(trader.Trader, "connections", lambda self: two)
    monkeypatch.setattr(trader.Trader, "floors", lambda self: two)
    monkeypatch.setattr(live_accounts.LiveAccountReader, "refresh_due", lambda self, names=None: read.append(names))
    monkeypatch.setattr(floor_odds, "collect_r_multiples", lambda *a, **kw: pool())
    cli.main(["odds", "demo-other", "--risk-usd", "1", "--paths", "200"])
    assert list(json.loads(capsys.readouterr().out)["connections"]) == ["demo-other"] and read == [["demo-other"]]
    with pytest.raises(SystemExit, match="demo-exchange, demo-other"):
        cli.main(["odds", "typo"])


# ------------------------------------------------------------------ the page

def render(rep):
    src = (ROOT / "dashboard/static/trading.js").read_text()
    fn = src[src.index("export function rulesOddsHTML"):]
    fn = fn[:fn.index("\n}\n") + 2].replace("export ", "")
    js = ("const isNum=v=>typeof v==='number'&&isFinite(v),esc=s=>String(s).replace(/</g,'&lt;'),"
          f"fmtUsd=v=>'$'+v.toFixed(2),rulesOdds=()=>({json.dumps(rep)});{fn};console.log(rulesOddsHTML('x'))")
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_card_shows_both_numbers_and_a_short_hover():
    acc = accounts(to_target_usd=8.0, days_left=12)
    html = render(odds.reports(CFG, FLOORS, pool(), acc, paths=300)["connections"]["demo-exchange"])
    tip = re.search(r'data-tip="([^"]*)"', html, re.S).group(1).split("\n")
    assert re.search(r">Pass: ~\d+%, no edge ~\d+%<", html)
    assert len(tip) <= 7 and all(len(x) <= 60 for x in tip) and "undefined" not in html and "NaN" not in html
    html = render(odds.reports(CFG, FLOORS, pool(), {}, paths=300)["connections"]["demo-exchange"])
    assert "Profit in 50: ~" in html and "Touches -$4.00" in html and "undefined" not in html
    sure = render(ask(plain([2] * 39 + [-1]), target=5, max_loss=30))
    assert ">Pass: over 99%, no edge " in sure and not re.search(r"(?<!\d)(100|0)%", sure)
    assert "Chances: not enough trades" in render(ask(plain([1]), target=1, max_loss=1))
    assert render(None) == ""
