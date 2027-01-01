"""Costs follow the venue a strategy would trade on, never the source of its prices."""
import json
import sys

import pytest

from conftest import make_candles
from dashboard import cli, costs, dashboard, data, deployments, paper, state, trader

FORTELL = {"fee_bps": 3.5, "slippage_bps": 2.0}
TYPICAL = data.DEFAULT_COSTS


def connect(**conns):
    state.write_json(trader.CONNECTIONS, conns)


def charged(c):
    return {k: c[k] for k in ("fee_bps", "slippage_bps")}


def cfg(**execution):
    c = state.load_config()
    c["execution"].update(execution)
    return c


# ------------------------------------------------------------------ the order of the rule

def test_no_venue_is_a_typical_cost_and_says_so():
    c = costs.charge(cfg())
    assert charged(c) == TYPICAL and c["assumed"] is True and c["venue"] is None
    assert c["says"] == ("Assumed 10 bps fee and 5 bps slippage per side, because no venue is picked. "
                         "Pick the venue you will trade on, with --venue or execution.venue in your "
                         "config, to use its costs.")


def test_the_only_connected_venue_decides():
    connect(mine={"kind": "fortell", "exchange": None})
    c = costs.charge(cfg())
    assert charged(c) == FORTELL and c["assumed"] is False
    assert c["says"] == "Costs per side: 3.5 bps fee and 2 bps slippage (fortell, your connected venue)."


def test_two_accounts_at_one_venue_are_one_venue():
    connect(a={"kind": "fortell"}, b={"kind": "fortell"})
    assert charged(costs.charge(cfg())) == FORTELL


def test_several_venues_are_never_guessed_between():
    connect(a={"kind": "fortell"}, b={"kind": "ccxt", "exchange": "binanceusdm"})
    c = costs.charge(cfg())
    assert c["assumed"] is True and c["venue"] is None
    assert "several venues are connected (binance, fortell)" in c["says"]


def test_the_venue_in_the_config_beats_the_connected_one():
    connect(a={"kind": "fortell"}, b={"kind": "ccxt", "exchange": "binanceusdm"})
    assert charged(costs.charge(cfg(venue="fortell"))) == FORTELL
    assert charged(costs.charge(cfg(venue="a"))) == FORTELL      # a connection's own name works too


def test_the_venue_picked_during_setup_counts_until_one_is_connected():
    state.write_json("profile.json", {"venues": ["fortell"]})
    assert charged(costs.charge(cfg())) == FORTELL
    connect(b={"kind": "ccxt", "exchange": "hyperliquid"})
    assert costs.charge(cfg())["venue"] == "hyperliquid"
    connect()
    for unsure in (["fortell", "binance"], ["later"], []):
        state.write_json("profile.json", {"venues": unsure})
        assert costs.charge(cfg())["assumed"] is True


def test_the_venue_a_strategy_trades_on_beats_every_default(built):
    connect(a={"kind": "fortell"}, b={"kind": "ccxt", "exchange": "binanceusdm"})
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", "a", approval="ask")
    c = costs.charge(cfg(venue="binance"), built.name, "BTCUSDT")
    assert charged(c) == FORTELL and "the venue it trades on" in c["says"]
    assert charged(costs.charge(cfg(venue="binance"), built.name, "ETHUSDT")) == FORTELL
    assert costs.charge(cfg(venue="binance"), "another-one", "BTCUSDT")["venue"] == "binance"


def test_trading_on_two_venues_charges_the_dearer_one(built):
    connect(a={"kind": "fortell"}, b={"kind": "ccxt", "exchange": "binanceusdm"})
    deployments.send_to_paper(built.name, "BTCUSDT")
    for name in ("a", "b"):
        deployments.go_live(built.name, "BTCUSDT", name, approval="ask")
    assert costs.charge(cfg(), built.name, "BTCUSDT")["venue"] == "binance"


def test_an_asked_venue_beats_the_one_it_trades_on(built):
    connect(a={"kind": "fortell"})
    deployments.send_to_paper(built.name, "BTCUSDT")
    deployments.go_live(built.name, "BTCUSDT", "a", approval="ask")
    assert costs.charge(cfg(), built.name, "BTCUSDT", venue="hyperliquid")["fee_bps"] == 4.5
    assert costs.charge(cfg(), venue="a")["venue"] == "fortell"


def test_typed_costs_win_and_each_number_stands_alone():
    connect(mine={"kind": "fortell"})
    c = costs.charge(cfg(fee_bps=8.0))
    assert charged(c) == {"fee_bps": 8.0, "slippage_bps": 2.0} and c["assumed"] is False
    assert c["says"] == ("Costs per side: 8 bps fee (execution.fee_bps in your config) and 2 bps "
                         "slippage (fortell, your connected venue).")
    c = costs.charge(cfg(fee_bps=8.0), fee_bps=1.0, slippage_bps=0.5)
    assert charged(c) == {"fee_bps": 1.0, "slippage_bps": 0.5}


def test_a_typed_zero_is_free_and_says_so_but_a_zero_in_the_config_is_not():
    c = costs.charge(cfg(), fee_bps=0.0, slippage_bps=0.0)
    assert charged(c) == {"fee_bps": 0.0, "slippage_bps": 0.0} and c["assumed"] is False
    assert c["says"].endswith("This run charged no fee and no slippage, so real trading will do worse.")
    assert charged(costs.charge(cfg(fee_bps=0.0, slippage_bps=None))) == TYPICAL


def test_a_venue_without_a_known_cost_is_named_in_the_warning():
    connect(x={"kind": "ccxt", "exchange": "bybit"})
    c = costs.charge(cfg())
    assert c["venue"] == "bybit" and c["assumed"] is True and charged(c) == TYPICAL
    assert "no usual cost is known for bybit" in c["says"] and "--fee-bps" in c["says"]


@pytest.mark.parametrize("name", ["fortel", "yahoo"])
def test_an_asked_venue_nobody_knows_is_refused(name):
    with pytest.raises(ValueError, match="Known venues: binance, fortell"):
        costs.charge(cfg(), venue=name)


@pytest.mark.parametrize("conn,venue", [
    ({"kind": "fortell", "exchange": None}, "fortell"),
    ({"kind": "ccxt", "exchange": "binanceusdm"}, "binance"),
    ({"kind": "jupiter_perps", "exchange": "jupiter_perps"}, "jupiter-perps"),
    ({"kind": "ccxt", "exchange": "hyperliquid", "dex": "xyz"}, "tradexyz"),
    ({"kind": "local", "adapter": "my_broker"}, "my-broker"),
])
def test_the_venue_behind_a_connection(conn, venue):
    assert costs.venue_of(conn) == venue


# ------------------------------------------------------------------ everyone asks the same rule

FLIP = "return {'action': 'long', 'stop': candles[-1]['close'] * 0.97} if position == 'flat' else {'action': 'flat'}"


@pytest.fixture
def csv_prices(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("ts,open,high,low,close,volume\n" + "\n".join(
        ",".join(str(c[k]) for k in ("ts", "open", "high", "low", "close", "volume"))
        for c in make_candles(300)))
    return f"csv:{p}"


def run(capsys, monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["opentradingagents", *argv])
    cli.main()
    return json.loads(capsys.readouterr().out)


def test_a_backtest_the_card_and_paper_agree(strategy_factory, csv_prices, capsys, monkeypatch):
    s = strategy_factory(body=FLIP)
    connect(mine={"kind": "fortell"})
    # the card and paper charge fee and slippage only (funding.py: a running record is never
    # re-costed), so the backtest they are held to is the one without funding
    res = run(capsys, monkeypatch, "backtest", s.name, "--data", csv_prices, "--funding-bps", "0")
    assert charged(res["costs"]) == FORTELL and res["costs"]["venue"] == "fortell"
    assert res["costs"]["says"] in res["says"] and not res.get("warnings")
    assert state.read_runs(s.name)[-1]["costs"]["from"] == res["costs"]["from"]     # kept with the run

    item, _ = dashboard.evaluate(s, "TESTUSDT", make_candles(300), state.load_config(), log=False)
    assert charged(item["costs"]) == FORTELL
    assert item["metrics"]["return_pct"] == res["all"]["return_pct"]

    deployments.send_to_paper(s.name, "TESTUSDT")
    t = paper.track(s.name, "TESTUSDT", state.load_config(), candles=make_candles(300))
    assert charged(t) == FORTELL and t["costs"]["venue"] == "fortell"


def test_a_backtest_warns_when_it_had_to_assume(strategy_factory, csv_prices, capsys, monkeypatch):
    s = strategy_factory(body=FLIP)
    res = run(capsys, monkeypatch, "backtest", s.name, "--data", csv_prices, "--no-record")
    assert charged(res["costs"]) == TYPICAL
    assert any(w.startswith("Assumed 10 bps fee") for w in res["warnings"])
    # funding held equal (none) so the three differ only in fee and slippage: the venue's own
    # funding is tested in test_settled_funding.py
    cheap = run(capsys, monkeypatch, "backtest", s.name, "--data", csv_prices, "--no-record", "--venue", "fortell",
                "--funding-bps", "0")
    free = run(capsys, monkeypatch, "backtest", s.name, "--data", csv_prices, "--no-record",
               "--fee-bps", "0", "--slippage-bps", "0", "--funding-bps", "0")
    assert res["all"]["return_pct"] < cheap["all"]["return_pct"] < free["all"]["return_pct"]
    assert not cheap.get("warnings") and not free.get("warnings")


def test_the_price_source_never_decides(strategy_factory):
    """The same strategy, its prices pinned to a cheap venue, is still charged where it trades."""
    s = strategy_factory(body=FLIP, extra_front="data: hyperliquid\n")
    connect(mine={"kind": "ccxt", "exchange": "binanceusdm"})
    item, _ = dashboard.evaluate(s, "TESTUSDT", make_candles(300), state.load_config(), log=False,
                                 source="hyperliquid")
    assert item["costs"]["venue"] == "binance" and item["costs"]["fee_bps"] == 10.0
