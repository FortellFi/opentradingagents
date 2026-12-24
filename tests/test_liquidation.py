"""The liquidation check, pure functions (dashboard/liquidation.py). No venue, no files."""
import math

import pytest

from dashboard import liquidation as L


# ------------------------------------------------------------------ the isolated formula

def test_isolated_long_and_short_with_no_maintenance_margin():
    assert L.isolated_price(100, "long", 20) == pytest.approx(95.0)    # loses its 5% margin
    assert L.isolated_price(100, "short", 20) == pytest.approx(105.0)
    assert L.isolated_price(100, "long", 1) == 0.0                     # 1x long: only at 0
    assert L.isolated_price(100, "short", 1) == pytest.approx(200.0)


def test_maintenance_margin_moves_the_liquidation_closer():
    far, near = L.isolated_price(100, "long", 20, 0.0), L.isolated_price(100, "long", 20, 0.005)
    assert near > far and near == pytest.approx(100 * 0.95 / 0.995)
    far, near = L.isolated_price(100, "short", 20, 0.0), L.isolated_price(100, "short", 20, 0.005)
    assert near < far and near == pytest.approx(100 * 1.05 / 1.005)


@pytest.mark.parametrize("args", [(float("nan"), "long", 20), (100, "long", float("nan")), (100, "up", 20),
                                  (100, "long", 20, 1.0), (100, "long", 20, -0.1), (0, "long", 20),
                                  (100, "long", True)])
def test_isolated_price_refuses_unusable_inputs(args):
    assert L.isolated_price(*args) is None


def test_max_leverage_solves_the_formula():
    # stop 6% away, 20% buffer: the liquidation must be 7.2% away, so L <= 1 / 0.072
    assert L.max_leverage(0.06, "long", 20) == pytest.approx(1 / 0.072)
    top = L.max_leverage(0.06, "long", 20, 0.005)
    assert L.isolated_price(100, "long", top, 0.005) == pytest.approx(100 * (1 - 0.072))
    top = L.max_leverage(0.06, "short", 20, 0.005)
    assert L.isolated_price(100, "short", top, 0.005) == pytest.approx(100 * (1 + 0.072))


# ------------------------------------------------------------------ the entry check

def test_long_high_leverage_before_the_stop_is_refused_with_the_exact_text():
    r = L.check(100, 94, "long", 20, "isolated")
    assert r["state"] == "before" and r["refuse"] and r["checked"] and r["show"]
    assert r["basis"] == "farthest" and r["max_leverage"] == 13.0
    assert r["reason"] == ("liquidation comes before the stop: liquidation about 95 (5% away), stop 94 "
                           "(6% away), 20x isolated. Next step: lower the leverage to 13x or less (less "
                           "still if the venue holds back a maintenance margin), or use a closer stop")
    assert "\u2014" not in r["reason"] + r["says"]


def test_short_high_leverage_before_the_stop_is_refused():
    r = L.check(100, 106, "short", 20, "isolated")
    assert r["state"] == "before" and r["refuse"] and r["liquidation"] == pytest.approx(105)
    assert "lower the leverage to 13x or less" in r["reason"]


def test_near_the_stop_inside_the_buffer_is_refused_with_the_exact_text():
    # 5% to liquidation, stop 4.5% away: past the stop, but only 11% of the stop distance past it
    r = L.check(100, 95.5, "long", 20, "isolated")
    assert r["state"] == "near" and r["refuse"]
    assert r["reason"] == ("liquidation is too close to the stop: liquidation about 95 (5% away), stop 95.5 "
                           "(4.5% away), 20x isolated, only 11.11% of the stop distance past it, inside the "
                           "20% buffer. Next step: lower the leverage to 18x or less (less still if the "
                           "venue holds back a maintenance margin), or use a closer stop")


def test_exactly_on_the_buffer_passes_and_just_inside_is_refused():
    m = 0.005
    liq = L.isolated_price(100, "long", 20, m)
    stop_dist = (100 - liq) / 1.2            # the liquidation sits exactly 20% past the stop
    on = L.check(100, 100 - stop_dist, "long", 20, "isolated", venue={"maintenance_margin_rate": m})
    assert on["state"] == "ok" and not on["refuse"] and on["checked"]
    inside = L.check(100, 100 - stop_dist * 1.001, "long", 20, "isolated", venue={"maintenance_margin_rate": m})
    assert inside["state"] == "near" and inside["refuse"]


def test_exactly_at_the_stop_counts_as_before():
    r = L.check(100, 95, "long", 20, "isolated")
    assert r["state"] == "before"


def test_known_maintenance_margin_far_from_the_stop_is_ok():
    r = L.check(100, 99, "long", 20, "isolated", venue={"maintenance_margin_rate": 0.005})
    assert r["state"] == "ok" and r["checked"] and not r["refuse"] and not r["show"]
    assert r["basis"] == "estimate" and r["says"].startswith("Liquidation is past the stop")


def test_one_x_long_is_ok_without_any_venue_data():
    r = L.check(100, 50, "long", 1, "isolated")
    assert r["state"] == "ok" and r["basis"] == "certain" and r["liquidation"] == 0.0 and not r["show"]


def test_one_x_short_with_no_maintenance_margin_is_not_checked_and_not_shown():
    r = L.check(100, 105, "short", 1, "isolated")
    assert r["state"] == "unknown" and not r["refuse"] and not r["checked"] and not r["show"]


def test_unknown_maintenance_margin_past_the_stop_is_not_checked_never_ok():
    r = L.check(100, 98, "long", 20, "isolated")
    assert r["state"] == "unknown" and not r["refuse"] and not r["checked"] and r["show"]
    assert r["says"].startswith("Not checked: the venue does not give its maintenance margin")
    assert "not called safe" in r["says"] and r["liquidation"] == pytest.approx(95)


def test_cross_margin_is_unknown_unless_the_venue_gives_a_figure():
    r = L.check(100, 95, "long", 10, "cross")
    assert r["state"] == "unknown" and not r["refuse"] and r["show"] and "whole account" in r["says"]
    r = L.check(100, 95, "long", 10, "cross", venue={"liquidation": 96.0, "source": "demo-exchange"})
    assert r["state"] == "before" and r["basis"] == "venue" and r["refuse"]
    assert "use a closer stop or a lower leverage" in r["reason"]   # no formula for cross: no max leverage
    r = L.check(100, 95, "long", 10, "cross", venue={"liquidation": 80.0})
    assert r["state"] == "ok" and r["checked"]


def test_a_failed_venue_read_is_never_fine():
    r = L.check(100, 98, "long", 20, "isolated", venue_error="timeout")
    assert r["state"] == "unknown" and not r["checked"] and "could not be read (timeout)" in r["says"]
    r = L.check(100, 95, "long", 10, "cross", venue_error="timeout")
    assert r["state"] == "unknown" and "could not be read (timeout)" in r["says"]
    # but a refusal that holds whatever the venue says still refuses
    r = L.check(100, 94, "long", 20, "isolated", venue_error="timeout")
    assert r["state"] == "before" and r["refuse"]


@pytest.mark.parametrize("kw", [dict(entry=float("nan")), dict(stop=float("nan")), dict(leverage=float("nan")),
                                dict(entry=None), dict(stop=None), dict(leverage=None), dict(entry="abc"),
                                dict(side="sideways"), dict(margin_mode="portfolio"), dict(stop=101),
                                dict(leverage=float("inf"))])
def test_nan_and_missing_data_read_as_not_checked(kw):
    args = dict(entry=100, stop=98, side="long", leverage=20, margin_mode="isolated")
    args.update(kw)
    r = L.check(**args)
    assert r["state"] == "unknown" and not r["refuse"] and not r["checked"] and r["says"].startswith("Not checked")


@pytest.mark.parametrize("venue", [{"maintenance_margin_rate": float("nan")}, {"maintenance_margin_rate": 2},
                                   {"liquidation": float("nan")}, {"liquidation": -5}, {"liquidation": None},
                                   "garbage", {"maintenance_margin_rate": True}])
def test_bad_venue_figures_are_ignored_never_trusted(venue):
    r = L.check(100, 98, "long", 20, "isolated", venue=venue)
    assert r["state"] == "unknown" and r["basis"] == "farthest"


@pytest.mark.parametrize("buf", [float("nan"), -1, None, "20"])
def test_a_bad_buffer_refuses_so_the_check_never_silently_passes(buf):
    r = L.check(100, 99, "long", 1, "isolated", buffer_pct=buf)
    assert r["state"] == "error" and r["refuse"] and "fix it before trading" in r["reason"]


def test_slippage_checks_the_worst_fill():
    # a long that fills 0.5% higher has its stop farther away: 5.5% instead of 5%... -> before
    clean = L.check(100, 94.4, "long", 16, "isolated", buffer_pct=0)
    worse = L.check(100, 94.4, "long", 16, "isolated", buffer_pct=0, slippage_pct=2.0)
    assert clean["entry"] == 100 and worse["entry"] == pytest.approx(102)
    assert clean["state"] == "unknown" and worse["state"] == "before"


def test_no_leverage_market_is_none():
    r = L.check(100, 95, "long", 3, "isolated", margined=False)
    assert r["state"] == "none" and not r["refuse"] and not r["show"]


def test_short_whose_stop_no_leverage_can_hold_says_move_the_stop():
    r = L.check(100, 190, "short", 1, "isolated")
    assert r["state"] == "near" and "no leverage of 1x or more" in r["reason"]


# ------------------------------------------------------------------ after the fill

def test_compare_live_states():
    assert L.compare_live(100, 94, "long", 95)["state"] == "before"
    assert L.compare_live(100, 106, "short", 105)["state"] == "before"
    assert L.compare_live(100, 95.5, "long", 95)["state"] == "near"
    assert L.compare_live(100, 99, "long", 95)["state"] == "ok"
    assert L.compare_live(100, 101, "long", 95)["state"] == "ok"   # stop moved past the entry
    for bad in (None, float("nan"), 0, -1, "x"):
        assert L.compare_live(100, 94, "long", bad) is None
    said = L.compare_live(100, 94, "long", 95)["says"]
    assert "Nothing was closed" in said and math.isfinite(L.compare_live(100, 94, "long", "95")["liquidation"])


# ------------------------------------------------------------------ the CLI

def _cli(capsys, *argv):
    import json
    from dashboard import cli
    cli.main(list(argv))
    return json.loads(capsys.readouterr().out)


def test_cli_refusal_has_a_plain_says(capsys):
    r = _cli(capsys, "liquidation", "--side", "long", "--entry", "100", "--stop", "94", "--leverage", "20",
             "--slippage", "0")
    assert r["state"] == "before" and r["refuse"] and r["max_leverage"] == 13
    assert r["says"] == ("Refused: the exchange would liquidate this long before its stop is reached. Liquidation "
                         "about 95 (5% away), stop 94 (6% away), 20x isolated. Next step: lower the leverage to "
                         "13x or less (less still if the venue holds back a maintenance margin), or use a closer stop.")
    assert r["inputs_from"] == {"buffer_pct": "config.yaml execution.liquidation_buffer_pct"}


def test_cli_known_mmr_and_cross(capsys):
    r = _cli(capsys, "liquidation", "--side", "short", "--entry", "100", "--stop", "101", "--leverage", "20",
             "--mmr", "0.005")
    assert r["state"] == "ok" and r["checked"] and r["slippage_pct"] == 0.2
    r = _cli(capsys, "liquidation", "--side", "long", "--entry", "100", "--stop", "99", "--leverage", "5",
             "--margin-mode", "cross")
    assert r["state"] == "unknown" and r["says"].startswith("Not checked")


def test_cli_reads_the_connections_saved_leverage_without_a_venue_call(capsys):
    from dashboard import state, trader
    from dashboard.adapters import fake
    fake.reset(prices={"ZEPHUSDT": 100.0})
    trader.Trader(state.load_config()).add_connection(
        "demo-exchange", {"kind": "fake", "testnet": True, "leverage": 25, "margin_mode": "isolated"}, {"api_key": "k"})
    fake.BOOK.clear()                                   # any venue read would now fail loudly
    r = _cli(capsys, "liquidation", "--side", "long", "--entry", "100", "--stop", "95.5", "--connection", "demo-exchange")
    assert r["leverage"] == 25 and r["inputs_from"]["leverage"] == "connection demo-exchange"
    assert r["state"] == "before"


def test_cli_needs_a_leverage(capsys):
    from dashboard import cli
    with pytest.raises(SystemExit):
        cli.main(["liquidation", "--side", "long", "--entry", "100", "--stop", "97"])
    assert "--leverage" in capsys.readouterr().out
