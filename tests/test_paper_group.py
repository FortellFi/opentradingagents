"""The paper group: many solo paper accounts under one rule set, one strategy on one market each."""
import ast
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dashboard import paper_account as pa, paper_group as pg

H = 3_600_000
DAY = 86_400_000
T0 = 20_000 * DAY
REPO = Path(__file__).resolve().parents[1]
RULES = dict(name="t", start_balance=1000, profit_target_pct=20, max_loss={"pct": 10, "kind": "static"},
             daily_loss=None, leverage={"classes": {"crypto": 5, "equity": 2}}, fee_bps=4, slippage_bps=2,
             funding=False, unprefixed_class="crypto", price_source="testsrc")
SETTINGS = {"risk_pct": 0.5, "risk_of": "start", "max_positions": 1, "default_target_r": 3.0, "warmup_bars": 100}
SNAP = {"at": 1, "main": [["BTC", 900.0], ["ETH", 800.0], ["AAA", 50.0], ["BBB", 40.0], ["TEST", 10.0]],
        "xyz": [["xyz:GOLD", 70.0], ["xyz:SP500", 60.0], ["xyz:AAPL", 30.0], ["xyz:ANT", 99.0]]}


def wave(n, t0=T0, tf=H, base=100.0, k=7.0):
    out = []
    for i in range(n):
        o = base + 5 * math.sin(i / k)
        c = base + 5 * math.sin((i + 1) / k)
        out.append({"ts": t0 + i * tf, "open": o, "high": max(o, c) + 0.3, "low": min(o, c) - 0.3, "close": c,
                    "volume": 1.0})
    return out


FLIP = ("c = candles[-1]['close']; p = candles[-2]['close']\n"
        "    if position == 'flat' and c > p: return {'action': 'long', 'stop': c * 0.98}\n"
        "    if position == 'flat' and c < p: return {'action': 'short', 'stop': c * 1.02}\n"
        "    if position == 'long' and c < p: return {'action': 'flat'}\n"
        "    if position == 'short' and c > p: return {'action': 'flat'}\n"
        "    return {'action': 'hold'}")


@pytest.fixture
def make(strategy_factory):
    """A strategy folder with its own markets line, built from a signal body."""
    def mk(name, markets=("AAAUSDT",), body=FLIP, tf="1h", tags=("trend",), lookback=50):
        s = strategy_factory(name=name, body=body, lookback=lookback)
        md = Path(s.path) / "strategy.md"
        text = md.read_text().replace("markets: [TESTUSDT]", f"markets: [{', '.join(markets)}]")
        text = text.replace("timeframe: 1h", f"timeframe: {tf}").replace("params: {}", f"params: {{}}\ntags: [{', '.join(tags)}]")
        md.write_text(text)
        return Path(s.path)
    return mk


class Feed:
    """Fake public prices: each series is a list of bars; ``now`` decides which have closed."""

    def __init__(self, bars):
        self.bars, self.calls = bars, []

    def __call__(self, source, key, tf, since):
        self.calls.append((key, tf, since))
        if key not in self.bars:
            raise ValueError(f"no candles for {key}")
        rows = self.bars[key]
        return [dict(c) for c in rows if since is None or c["ts"] >= since]


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(pa, "REQUEST_GAP_S", 0)
    monkeypatch.setattr(pa, "FUNDING_GAP_S", 0)


def plan_of(folder, feed, now, k=1, must=(), runs=()):
    def hist(sym, tf):
        return len(pg.series("testsrc", sym, tf, now, fetch=feed)[0])
    return pg.make_plan("g", [folder], pa.validate_rules(RULES), SETTINGS, SNAP, list(runs), k, must, 0, hist)


def pins(s):
    return pg.versions.save(s)


# ----------------------------------------------------------------- selection

def test_selection_is_a_fixed_rule_and_repeatable(make, tmp_path):
    make("a-trend", markets=("AAAUSDT", "BBBUSDT"))
    make("b-stock", markets=("AAPL",), tags=("momentum",))
    make("c-fast", tf="15m")
    make("d-nowhere", markets=("ZZZUSDT",))
    folder = tmp_path / "strategies"
    runs = [{"strategy": "a-trend", "symbols": ["BBBUSDT"], "metrics": {"sharpe": 1.4, "trades": 40},
             "costs": {"fee_bps": 5}, "started_at": 5, "verdict": "fail", "from_ts": 0, "to_ts": 10 * 7 * DAY},
            {"strategy": "a-trend", "symbols": ["AAAUSDT"], "metrics": {"sharpe": 2.0, "trades": 12},
             "costs": {"fee_bps": 5}, "started_at": 6, "verdict": "pass"}]
    feed = Feed({k: wave(400) for k in ("AAA", "BBB", "xyz:AAPL", "BTC")})
    now = T0 + 400 * H
    one = plan_of(folder, feed, now, runs=runs)
    two = plan_of(folder, feed, now, runs=runs)
    assert one["pairs"] == two["pairs"] and one["selection"]["digest"] == two["selection"]["digest"]
    by = {p["strategy"]: p for p in one["pairs"]}
    assert by["a-trend"]["symbol"] == "BBB"          # best Sharpe with enough trades, not the 12-trade run
    assert by["a-trend"]["backtest_bar"] == "passed"  # its latest costed run
    assert by["b-stock"]["symbol"] == "xyz:AAPL" and by["b-stock"]["asset_class"] == "equity"
    why = {x["strategy"]: x["why"] for x in one["selection"]["left_out"]}
    assert why["c-fast"].startswith("timeframe 15m") and why["d-nowhere"].startswith("no listed market")
    # more markets per strategy: listed first, then the same asset class by volume, never another class
    three = plan_of(folder, feed, now, k=3, runs=runs)
    a = sorted((p for p in three["pairs"] if p["strategy"] == "a-trend"), key=lambda p: p["market_rank"])
    assert [p["symbol"] for p in a] == ["BBB", "AAA", "BTC"]
    assert [p["market_origin"] for p in a] == ["listed", "listed", "added"]
    stock = [p["symbol"] for p in three["pairs"] if p["strategy"] == "b-stock"]
    assert stock == ["xyz:AAPL"]                     # no other stock has history here; never crypto, never ANT


def test_selection_skips_a_market_without_enough_history(make, tmp_path):
    make("a-long", markets=("AAAUSDT", "BBBUSDT"), lookback=200)
    feed = Feed({"AAA": wave(120), "BBB": wave(400)})
    plan = plan_of(tmp_path / "strategies", feed, T0 + 400 * H)
    assert [p["symbol"] for p in plan["pairs"]] == ["BBB"]
    assert plan["selection"]["history"]["AAA|1h"] == 120


def test_must_include_pairs_are_always_in(make, tmp_path):
    make("a-trend", markets=("AAAUSDT",))
    feed = Feed({"AAA": wave(400), "ETH": wave(400)})
    plan = plan_of(tmp_path / "strategies", feed, T0 + 400 * H, must=[("a-trend", "ETH")])
    assert sorted(p["symbol"] for p in plan["pairs"]) == ["AAA", "ETH"]


def test_market_names_map_only_within_their_class():
    uni = pg._universe(SNAP)
    assert pg.hl_market("BTCUSDT", uni) == ("BTC", None)
    assert pg.hl_market("SPY", uni) == ("xyz:SP500", "SPY traded as xyz:SP500")
    assert pg.hl_market("GOLD", uni) == ("xyz:GOLD", None)
    assert pg.hl_market("ZZZUSDT", uni) is None
    assert pg.market_class("xyz:ANT") == "private" and pg.market_class("xyz:AAPL") == "equity"


# ----------------------------------------------------------------- shared prices, one bad strategy

def started(make, tmp_path, feed, now, extra=()):
    make("a-one", markets=("AAAUSDT",))
    make("b-two", markets=("AAAUSDT",), body=FLIP.replace("0.98", "0.97"))
    for e in extra:
        e()
    plan = plan_of(tmp_path / "strategies", feed, now)
    return pg.start(plan, now_ms=now, start_ts=T0 + 200 * H, past=True, pin=pins)


def test_each_market_is_fetched_once_and_then_only_what_is_new(make, tmp_path):
    bars = wave(400)
    feed = Feed({"AAA": bars})
    now = T0 + 300 * H
    feed.bars["AAA"] = bars[:300]
    g = started(make, tmp_path, feed, now)
    assert len(g["pairs"]) == 2
    feed.calls.clear()
    out = pg.refresh(g["id"], now_ms=now + 1, fetch=feed)
    assert feed.calls == [] and out["summary"]["refresh"]["requests"] == 0   # nothing has closed since
    assert out["summary"]["refresh"]["simulated_pairs"] == 2
    feed.bars["AAA"] = bars[:305]
    out = pg.refresh(g["id"], now_ms=T0 + 305 * H, fetch=feed)
    assert feed.calls == [("AAA", "1h", T0 + 299 * H)]                  # one request, from the last bar held
    assert out["summary"]["refresh"]["simulated_pairs"] == 2
    feed.calls.clear()
    out = pg.refresh(g["id"], now_ms=T0 + 305 * H + 60_000, fetch=feed)
    assert feed.calls == [] and out["summary"]["refresh"]["simulated_pairs"] == 0   # kept as they were


def test_one_bad_strategy_never_breaks_the_group(make, tmp_path):
    feed = Feed({"AAA": wave(300), "BBB": wave(300)})
    now = T0 + 300 * H

    def bad():
        make("c-boom", markets=("BBBUSDT",), body="raise RuntimeError('boom')")
    g = started(make, tmp_path, feed, now, extra=[bad])
    del feed.bars["BBB"]
    pa._cache_dir().joinpath("testsrc-BBB-1h.csv").unlink()      # and now its market has no data either
    out = pg.refresh(g["id"], now_ms=now, fetch=feed)
    rows = {r["strategy"]: r for r in out["strategies"]}
    assert rows["c-boom"]["status"] == "error" and rows["c-boom"]["label"] is None
    assert "no candles" in rows["c-boom"]["errors"][0]
    assert rows["a-one"]["status"] in ("running", "passed", "failed") and rows["a-one"]["trades"] > 0
    feed.bars["BBB"] = wave(300)
    out = pg.refresh(g["id"], now_ms=now, fetch=feed)
    rows = {r["strategy"]: r for r in out["strategies"]}
    assert rows["c-boom"]["status"] == "error" and "boom" in rows["c-boom"]["errors"][0]
    assert rows["b-two"]["trades"] > 0


def test_refresh_is_deterministic_and_survives_a_restart(make, tmp_path):
    feed = Feed({"AAA": wave(400)})
    now = T0 + 400 * H
    g = started(make, tmp_path, feed, now)

    def strip(o):
        o = json.loads(json.dumps(o))
        o["summary"].pop("refresh")
        return o
    one = strip(pg.refresh(g["id"], now_ms=now, fetch=feed, force=True))
    two = strip(pg.refresh(g["id"], now_ms=now, fetch=feed, force=True))
    assert one == two and one["summary"]["trades"] > 10
    # a new process with no decisions kept and no status plays the same
    for p in (pg._dir() / "memo").glob("*.json"):
        p.unlink()
    (pg._dir() / f"{g['id']}.status.json").unlink()
    (pg._dir() / f"{g['id']}.state.json").unlink()
    three = strip(pg.refresh(g["id"], now_ms=now, fetch=feed))
    assert three == one
    # the kept decisions are the same decisions
    memo = pg.decode_memo(json.loads(next((pg._dir() / "memo").glob("testsrc-a-one-*.json")).read_text()))
    assert memo and pg.decode_memo(pg.encode_memo(memo, H)) == memo


def test_pairs_play_their_pinned_version(make, tmp_path):
    feed = Feed({"AAA": wave(400)})
    now = T0 + 400 * H
    g = started(make, tmp_path, feed, now)
    one = pg.refresh(g["id"], now_ms=now, fetch=feed, force=True)
    sig = tmp_path / "strategies" / "a-one" / "signal.py"
    sig.write_text("def generate(candles, params, position):\n    return {'action': 'hold'}\n")
    two = pg.refresh(g["id"], now_ms=now, fetch=feed, force=True)
    assert one["pairs"] == two["pairs"]
    # a plan whose files changed before the start leaves that pair out, and says why
    plan = plan_of(tmp_path / "strategies", feed, now)
    sig.write_text("def generate(candles, params, position):\n    return {'action': 'flat'}\n")
    g2 = pg.start(plan, now_ms=now, name="g2", pin=pins)
    assert [p["strategy"] for p in g2["pairs"]] == ["b-two"]
    assert "changed since the plan" in g2["left_at_start"][0]["why"]


def test_a_second_refresh_waits_its_turn(make, tmp_path):
    feed = Feed({"AAA": wave(300)})
    g = started(make, tmp_path, feed, T0 + 300 * H)
    with pg._Lock(g["id"]):
        with pytest.raises(pg.Busy):
            pg.refresh(g["id"], now_ms=T0 + 300 * H, fetch=feed)


def test_a_forward_group_starts_at_the_next_utc_day():
    assert pg.next_day_start(T0 + 5 * H) == T0 + DAY


# ----------------------------------------------------------------- the promotion rule and luck

def test_the_promotion_rule_is_fixed_at_the_start(make, tmp_path, monkeypatch):
    feed = Feed({"AAA": wave(400)})
    now = T0 + 400 * H
    g = started(make, tmp_path, feed, now)
    saved = json.loads((pg._dir() / f"{g['id']}.json").read_text())["promotion"]
    monkeypatch.setitem(pg.PROMOTION, "min_effective_trades", 1)       # the code changes later
    out = pg.refresh(g["id"], now_ms=now, fetch=feed)
    assert out["summary"]["promotion"] == saved and out["summary"]["promotion_intact"]
    assert all(r["label"] == "too early" for r in out["strategies"])   # 30 trade days still needed
    path = pg._dir() / f"{g['id']}.json"
    doc = json.loads(path.read_text())
    doc["promotion"]["min_effective_trades"] = 1                         # someone edits the group file
    path.write_text(json.dumps(doc))
    out = pg.refresh(g["id"], now_ms=now, fetch=feed, force=True)
    assert not out["summary"]["promotion_intact"] and all(r["label"] is None for r in out["strategies"])
    plan = plan_of(tmp_path / "strategies", feed, now)
    plan["promotion"]["deflated_sharpe_min"] = 0.5
    with pytest.raises(ValueError, match="digest"):
        pg.start(plan, now_ms=now, name="g3", pin=pins)


def test_a_family_must_hold_up_and_a_family_of_one_is_not_marked_down():
    promo = {**pg.PROMOTION, "min_effective_trades": 5, "deflated_sharpe_min": 0.0,
             "trials": {"strategies_tried": 10}}
    trades, rows, meta = {}, {}, {}
    plan = [("solo", "solo", 0.4), ("v1", "fam", 0.5), ("v2", "fam", -0.2), ("v3", "fam", -0.1)]
    for name, fam, r in plan:
        trades[name] = [{"r": r + (0.3 if d % 2 else -0.3), "exit_ts": T0 + d * DAY} for d in range(10)]
        rows[name] = [{"id": f"{name}:AAA", "strategy": name, "symbol": "AAA", "status": "running", "reason": None,
                       "trades": 10, "mean_r": r, "return_pct": 1.0, "worst_drop_pct": 1.0, "fees_usd": 1.0,
                       "open": None}]
        meta[name] = {"family": fam, "variation": fam != name, "timeframe": "1h",
                      "asset_class": "crypto", "kind": "trend", "backtest_bar": "no saved run"}
    srows, frows = pg._judge(rows, trades, meta, promo)
    by = {r["strategy"]: r for r in srows}
    assert by["solo"]["label"] == "worth a closer look"
    assert by["v1"]["label"] == "no" and "family does not hold up" in by["v1"]["label_why"]
    fam = {f["family"]: f for f in frows}
    assert fam["fam"]["positive"] == 1 and fam["fam"]["median_mean_r"] == pytest.approx(-0.1)
    assert fam["fam"]["effective_trades"] == 10        # siblings closing on the same days count once
    assert fam["solo"]["label"] == "holds up"


def test_no_edge_pass_chance_is_exact_and_luck_adds_up():
    r = pa.validate_rules({**RULES, "profit_target_pct": 8, "max_loss": {"pct": 5}})
    risk = 4.0                                              # 20 R to the target, 12.5 R to the floor
    assert pg.no_edge_pass(6, r, risk) == 0.0               # six 3 R wins make only 18 R
    assert pg.no_edge_pass(7, r, risk) == pytest.approx(0.25 ** 7, abs=1e-9)
    many = pg.no_edge_pass(400, r, risk)
    assert 0.3 < many < 0.45                                 # a fair walk reaches +20 before -12 about 12.5/32.5
    rows = [{"id": f"s{i}:AAA", "status": "running", "trades": 7} for i in range(4)] + \
           [{"id": "x:AAA", "status": "passed", "trades": 0}]
    pairs = [{"id": f"s{i}:AAA", "family": "f"} for i in range(4)] + [{"id": "x:AAA", "family": "x"}]
    lk = pg.luck(rows, pairs, r, {"risk_pct": 0.4, "default_target_r": 3.0}, 1200, {})
    assert lk["expected"] == pytest.approx(round(4 * 0.25 ** 7, 2)) and lk["actual"] == 1
    assert "by luck alone" in lk["says"] and "1200 strategies tried" in lk["says"]


# ----------------------------------------------------------------- the page reads files only

def test_the_page_lists_filters_and_details_from_files(make, tmp_path, api):
    feed = Feed({"AAA": wave(400)})
    now = T0 + 400 * H
    g = started(make, tmp_path, feed, now)
    pg.refresh(g["id"], now_ms=now, fetch=feed)
    code, body = api("/api/paper-account")
    assert code == 200 and body["accounts"] == []
    assert body["groups"][0]["id"] == g["id"] and "promotion" not in body["groups"][0]
    code, body = api(f"/api/paper-account?group={g['id']}&per_page=1&sort=trades")
    assert body["total"] == 2 and len(body["rows"]) == 1 and body["pages"] == 2 and body["facets"]["timeframe"] == ["1h"]
    code, body = api(f"/api/paper-account?group={g['id']}&q=b-tw")
    assert [r["strategy"] for r in body["rows"]] == ["b-two"]
    code, body = api(f"/api/paper-account?group={g['id']}&view=families")
    assert body["total"] == 2
    code, body = api(f"/api/paper-account?group={g['id']}&view=family&family=a-one")
    assert body["members"]["rows"][0]["strategy"] == "a-one"
    code, body = api(f"/api/paper-account?group={g['id']}&view=strategy&strategy=a-one")
    p = body["pairs"][0]
    assert p["curve"] and p["trade_list"] and p["progress"]["target_equity"] == 1200.0 and body["idea"]


# ----------------------------------------------------------------- paper only

BANNED = {"trader", "adapters", "live_accounts", "deployments", "switchoff", "practice", "secrets"}


def test_the_group_has_no_path_to_an_adapter_or_an_order():
    code = (REPO / "dashboard" / "paper_group.py").read_text()
    names = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.ImportFrom):
            names |= {a.name for a in node.names} | {(node.module or "").split(".")[-1]}
        elif isinstance(node, ast.Import):
            names |= {a.name.split(".")[-1] for a in node.names}
    assert not names & BANNED, names & BANNED
    assert not re.search(r"\b(place|create|send)_order\b|\.order\(|go_live|send_to_paper", code)


def test_a_refresh_never_loads_the_trader(make, tmp_path):
    feed_rows = wave(300)
    make("a-one", markets=("AAAUSDT",))
    plan = pg.make_plan("g", [tmp_path / "strategies"], pa.validate_rules(RULES), SETTINGS, SNAP, [], 1, (), 0,
                        lambda s, tf: 300)
    from dashboard import data
    data.write_csv(pa._cache_dir() / "testsrc-AAA-1h.csv", feed_rows)
    g = pg.start(plan, now_ms=T0 + 300 * H, start_ts=T0 + 200 * H, past=True)
    prog = ("import sys\nfrom dashboard import paper_group as pg\n"
            f"out = pg.refresh({g['id']!r}, now_ms={T0 + 300 * H}, fetch_prices=False)\n"
            "assert out['summary']['pairs'] == 1\npg.page({'group': %r})\n"
            "print(sorted(m for m in sys.modules if m.split('.')[-1] in %r and m.startswith('dashboard')))\n"
            % (g["id"], BANNED))
    out = subprocess.run([sys.executable, "-c", prog], cwd=str(REPO), capture_output=True, text=True,
                         env={**os.environ}, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_kept_decisions_are_shared_safely_by_groups_with_other_starts(make, tmp_path):
    make("a-one", markets=("AAAUSDT",), lookback=80)
    feed = Feed({"AAA": wave(400)})
    now = T0 + 400 * H
    plan = plan_of(tmp_path / "strategies", feed, now)
    late = pg.start(plan, now_ms=now, name="late", start_ts=T0 + 300 * H, past=True)
    early = pg.start(plan, now_ms=now, name="early", start_ts=T0 + 120 * H, past=True)
    pg.refresh(late["id"], now_ms=now, fetch=feed)
    shared = pg.refresh(early["id"], now_ms=now, fetch=feed)["pairs"]
    for p in (pg._dir() / "memo").glob("*.json"):
        p.unlink()
    alone = pg.refresh(early["id"], now_ms=now, fetch=feed, force=True)["pairs"]
    assert shared == alone and alone[0]["trades"] > 5


def test_the_cli_plans_starts_and_reads_a_group(make, tmp_path, capsys):
    from dashboard import cli, data
    make("a-one", markets=("AAAUSDT",))
    data.write_csv(pa._cache_dir() / "testsrc-AAA-1h.csv", wave(300, t0=(pg._now() // H - 300) * H))
    rules = tmp_path / "r.yaml"
    rules.write_text(json.dumps(RULES))
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps(SNAP))
    out = tmp_path / "g.plan.json"
    cli.main(["paper-group", "plan", "--name", "c1", "--sources", str(tmp_path / "strategies"), "--rules", str(rules),
              "--snapshot", str(snap), "--offline", "--pace-days", "5", "--out", str(out)])
    said = json.loads(capsys.readouterr().out)
    assert said["pairs"] == 1 and said["timing"]["strategies"] == 1 and "Nothing is started" in said["says"]
    cli.main(["paper-group", "start", "--plan", str(out), "--past-days", "3"])
    assert json.loads(capsys.readouterr().out)["group"] == "c1"
    cli.main(["paper-group", "refresh", "c1", "--offline", "--no-nice"])
    assert json.loads(capsys.readouterr().out)["refresh"]["simulated_pairs"] == 1
    cli.main(["paper-group", "status", "c1"])
    body = json.loads(capsys.readouterr().out)
    assert body["total"] == 1 and body["rows"][0]["strategy"] == "a-one"


def test_a_manifest_says_which_idea_a_strategy_is_a_variation_of(make, tmp_path):
    from dashboard import fingerprint, spec
    folder = tmp_path / "strategies"
    for name in ("a-one", "core-x", "core-x-v1", "core-x-v2"):
        make(name, markets=("AAAUSDT",), tags=())
    fp = fingerprint.of(spec.load_strategy(folder / "core-x-v1"))
    (folder / "manifest.json").write_text(json.dumps({"strategies": [
        {"name": "core-x", "style": "reversion", "asset_class": "crypto"},
        {"name": "core-x-v1", "family": "core-x", "fingerprint": fp},
        {"name": "core-x-v2", "family": "core-x", "fingerprint": "0000000000000000"}]}))
    plan = plan_of(folder, Feed({"AAA": wave(300)}), T0 + 300 * H)
    by = {p["strategy"]: p for p in plan["pairs"]}
    assert by["core-x"]["family"] == by["core-x-v1"]["family"] == "core-x" and by["a-one"]["family"] == "a-one"
    assert by["core-x-v1"]["variation"] and not by["core-x"]["variation"] and by["core-x"]["kind"] == "reversion"
    why = {x["strategy"]: x["why"] for x in plan["selection"]["left_out"]}
    assert "fingerprint in the manifest" in why["core-x-v2"]
    assert plan["promotion"]["trials"]["strategies_tried"] == 4


def test_the_page_can_tell_a_slow_group_from_a_stopped_refresh():
    """A group on 4h candles is refreshed every four hours, and that is not late."""
    g = {"start_ts": T0, "pairs": [{"timeframe": "4h"}, {"timeframe": "1d"}]}
    late = pg.AFTER_CLOSE_S * 1000 + pg.LATE_MS
    assert pg.due_by(g, T0 + H) == T0 + 4 * H + late
    assert pg.due_by(g, T0 - 9 * H) == T0 + late                 # nothing to do before the start
    assert pg.due_by({**g, "stopped_at": T0}, T0 + H) is None


def test_two_price_sources_never_share_kept_decisions():
    p = {"strategy": "s", "fingerprint": "f", "symbol": "AAA", "timeframe": "1h"}
    assert pg._memo_path(p, "hyperliquid") != pg._memo_path(p, "testsrc")


def test_funding_that_could_not_be_read_is_asked_for_again(make, tmp_path):
    make("a-one", markets=("AAAUSDT",))
    feed, now = Feed({"AAA": wave(400)}), T0 + 400 * H
    plan = plan_of(tmp_path / "strategies", feed, now)
    plan["rules"] = {**plan["rules"], "funding": True}
    g = pg.start(plan, now_ms=now, start_ts=T0 + 200 * H, past=True, pin=pins)
    asked = []

    def down(sym, a, b, timeout):
        asked.append(sym)
        raise ValueError("no answer")

    def up(sym, a, b, timeout):
        asked.append(sym)
        return [(t, 1.0) for t in range(a - a % H + H, b + 1, H)]
    out = pg.refresh(g["id"], now_ms=now, fetch=feed, funding_fetch=down)
    assert out["summary"]["refresh"]["no_funding"] == ["AAA"] and out["pairs"][0]["funding_usd"] == 0
    out = pg.refresh(g["id"], now_ms=now + 60_000, fetch=feed, funding_fetch=up)
    assert len(asked) > 1 and out["summary"]["refresh"]["no_funding"] == [] and out["pairs"][0]["funding_usd"] != 0


@pytest.mark.parametrize("argv, says", [
    (["status", "nope"], "no paper group 'nope'"), (["status"], "say which group"), (["start"], "give the plan"),
    (["plan", "--name", "x"], "give a rule set"), (["plan", "--rules", "example-evaluation"], "give the group a name"),
])
def test_the_cli_says_what_to_do_next(argv, says, capsys):
    from dashboard import cli
    with pytest.raises(SystemExit):
        cli.main(["paper-group", *argv])
    assert says in json.loads(capsys.readouterr().out)["error"]
