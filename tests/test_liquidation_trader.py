"""The liquidation check in the trader: refused entries, "not checked" entries, approvals, a
retry after a missed fill, and the one alert after a fill. Fake adapter only, no network."""
import time

import pytest

from dashboard import adapters, risk, signals, state, trader
from dashboard.adapters import fake

RISK = {"risk_per_trade_pct": 1.0, "max_leverage": 1.0, "allow_short": True}
AUTO = {"connection": "test", "mode": "auto"}
ASK = {"connection": "test", "mode": "ask"}
PX = 60_000.0


def _trader(leverage=20, margin_mode="isolated"):
    fake.reset(balance=10_000, prices={"ZEPHUSDT": PX})
    t = trader.Trader(state.load_config())
    t.add_connection("test", {"kind": "fake", "testnet": True, "leverage": leverage, "margin_mode": margin_mode},
                     {"api_key": "k", "secret": "s"})
    return t


def _sig(stop_pct, side="long", target_pct=None):
    d = 1 if side == "long" else -1
    stop = PX * (1 - d * stop_pct / 100)
    target = PX * (1 + d * (target_pct or stop_pct * 2) / 100)
    return signals.make("sample-trend", "0.1.0", "ZEPHUSDT", 60_000, "4h", (int(time.time()) - 30) * 1000,
                        side, PX, stop, target, "test")


def _events(name):
    return [e for e in trader.journal(500) if e["event"] == name]


def test_long_at_high_leverage_with_a_wide_stop_is_refused_and_journalled():
    t = _trader(leverage=20)
    ev = t.handle_signal(_sig(6.0), AUTO, RISK)
    assert ev["event"] == "rejected" and t.positions() == {}
    [reason] = [r for r in ev["reasons"] if r.startswith("liquidation comes before the stop")]
    assert "Next step: lower the leverage to 13x or less" in reason
    assert _events("rejected") and not any(o[0] == "open" for o in fake.BOOK["orders"])


def test_short_at_high_leverage_with_a_wide_stop_is_refused():
    t = _trader(leverage=20)
    ev = t.handle_signal(_sig(6.0, side="short"), AUTO, RISK)
    assert ev["event"] == "rejected" and any("liquidation comes before the stop" in r for r in ev["reasons"])


def test_one_x_long_opens_and_is_known_ok():
    t = _trader(leverage=1)
    ev = t.handle_signal(_sig(6.0), AUTO, RISK)
    assert ev["event"] == "opened"
    assert ev["liquidation_check"]["state"] == "ok" and ev["liquidation_check"]["basis"] == "certain"


def test_not_checked_is_recorded_with_why_and_never_refused():
    t = _trader(leverage=20)
    ev = t.handle_signal(_sig(1.0), AUTO, RISK)          # stop 1% away, liquidation at most 5%
    assert ev["event"] == "opened"
    lc = t.positions()["test:ZEPHUSDT"]["liquidation_check"]
    assert lc["state"] == "unknown" and lc["show"] and lc["says"].startswith("Not checked")
    assert "maintenance margin" in lc["why"]


def test_cross_margin_is_not_checked_and_opens():
    t = _trader(leverage=10, margin_mode="cross")
    ev = t.handle_signal(_sig(6.0), AUTO, RISK)
    assert ev["event"] == "opened" and ev["liquidation_check"]["state"] == "unknown"
    assert "whole account" in ev["liquidation_check"]["says"]


def test_venue_figures_make_it_checked():
    t = _trader(leverage=20)
    fake.BOOK["liquidation_terms"] = {"ZEPHUSDT": {"maintenance_margin_rate": 0.005, "source": "demo-exchange"}}
    ev = t.handle_signal(_sig(1.0), AUTO, RISK)
    assert ev["event"] == "opened" and ev["liquidation_check"]["state"] == "ok"
    assert ev["liquidation_check"]["basis"] == "estimate"


def test_a_venue_that_raises_is_not_checked_never_fine():
    t = _trader(leverage=20)

    def boom(*a):
        raise adapters.AdapterError("demo-exchange: risk tiers unavailable")

    fake.BOOK["liquidation_terms"] = {"ZEPHUSDT": boom}
    ev = t.handle_signal(_sig(1.0), AUTO, RISK)
    assert ev["event"] == "opened"
    lc = ev["liquidation_check"]
    assert lc["state"] == "unknown" and "could not be read" in lc["says"] and "risk tiers unavailable" in lc["says"]


def test_market_max_leverage_caps_the_estimate():
    t = _trader(leverage=50)
    fake.BOOK["markets"] = {"ZEPHUSDT": {"kind": "perp", "max_leverage": 5}}
    ev = t.handle_signal(_sig(6.0), AUTO, RISK)          # at 5x the liquidation is about 20% away
    assert ev["event"] == "opened" and ev["liquidation_check"]["leverage"] == 5


def test_ask_mode_carries_the_check_on_the_request_and_the_quote():
    t = _trader(leverage=20)
    a = t.handle_signal(_sig(1.0), ASK, RISK)
    assert a["order"]["liquidation"]["state"] == "unknown"
    assert _events("approval_requested")[0]["order"]["liquidation"]["show"] is True
    q = t.approval_quote(a)
    assert q["liquidation"]["state"] == "unknown"


def test_approval_is_refused_when_the_price_moved_and_liquidation_now_comes_first():
    t = _trader(leverage=20)
    a = t.handle_signal(_sig(3.5), ASK, RISK)            # 3.5% + slippage and buffer: under 5%, asks
    assert a["status"] == "pending"
    fake.BOOK["prices"]["ZEPHUSDT"] = PX * 1.015         # price ran our way: stop now ~5.1% away
    assert t.approval_quote(a)["liquidation"]["state"] == "before"
    res = t.decide(a["id"], True)
    ev = _events("rejected")[0]
    assert any(r.startswith("liquidation comes before the stop") for r in ev["reasons"])
    assert t.positions() == {} and res["event"] == "rejected"


def test_retry_after_a_no_fill_is_checked_again_at_the_new_price(monkeypatch):
    t = _trader(leverage=20)
    ad = t.adapter("test")
    real_open, calls = ad.open, {"n": 0}

    def first_misses(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            fake.BOOK["prices"]["ZEPHUSDT"] = PX * 1.015  # the retry is sized here
            raise adapters.NoFillError("nothing filled within the allowed slippage")
        return real_open(*a, **k)

    monkeypatch.setattr(ad, "open", first_misses)
    ev = t.handle_signal(_sig(3.5), AUTO, RISK)
    assert calls["n"] == 1 and ev["event"] == "rejected"
    assert any(r.startswith("liquidation comes before the stop") for r in ev["reasons"])
    assert t.positions() == {}


def test_retry_after_a_no_fill_still_opens_when_the_new_price_is_fine(monkeypatch):
    t = _trader(leverage=20)
    ad = t.adapter("test")
    real_open, calls = ad.open, {"n": 0}

    def first_misses(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            fake.BOOK["prices"]["ZEPHUSDT"] = PX * 0.999
            raise adapters.NoFillError("nothing filled within the allowed slippage")
        return real_open(*a, **k)

    monkeypatch.setattr(ad, "open", first_misses)
    ev = t.handle_signal(_sig(1.0), AUTO, RISK)
    assert calls["n"] == 2 and ev["event"] == "opened"
    assert ev["liquidation_check"]["state"] == "unknown"


def test_bad_buffer_in_config_refuses_every_leveraged_entry():
    t = _trader(leverage=1)
    state.set_config_path("execution.liquidation_buffer_pct", -5)
    ev = t.handle_signal(_sig(6.0), AUTO, RISK)
    assert ev["event"] == "rejected"
    assert any("liquidation_buffer_pct" in r and "fix it before trading" in r for r in ev["reasons"])


def test_a_hand_made_order_without_the_check_adds_no_reason():
    assert risk._liquidation_checks({"symbol": "ZEPHUSDT"}) == []
    assert risk._liquidation_checks({"liquidation": "garbage"}) == []
    assert risk._liquidation_checks({"liquidation": {"refuse": True, "reason": "x"}}) == ["x"]


# ------------------------------------------------------------------ after the fill

def test_venue_liquidation_before_the_stop_alerts_once_and_closes_nothing():
    t = _trader(leverage=20)
    ev = t.handle_signal(_sig(1.0), AUTO, RISK)
    assert ev["event"] == "opened"
    pos = t.positions()["test:ZEPHUSDT"]
    fake.BOOK["positions"]["ZEPHUSDT"]["liquidation"] = pos["stop"] + 50   # the venue says: before
    t.reconcile()
    t._checked_at.clear()
    t.reconcile()
    alerts = _events("liquidation_before_stop")
    assert len(alerts) == 1
    assert "Nothing was closed" in alerts[0]["message"] and alerts[0]["liquidation"] == pos["stop"] + 50
    assert "test:ZEPHUSDT" in t.positions() and not any(o[0] == "close" for o in fake.BOOK["orders"])
    assert t.positions()["test:ZEPHUSDT"]["liq_compared"]["state"] == "before"


def test_no_venue_figure_compares_nothing_and_a_later_figure_still_counts():
    t = _trader(leverage=20)
    t.handle_signal(_sig(1.0), AUTO, RISK)
    t.reconcile()                                        # the fake gives no figure
    assert "liq_compared" not in t.positions()["test:ZEPHUSDT"]
    fake.BOOK["positions"]["ZEPHUSDT"]["liquidation"] = PX * 0.96
    t._checked_at.clear()
    t.reconcile()
    assert t.positions()["test:ZEPHUSDT"]["liq_compared"]["state"] == "ok"
    assert not _events("liquidation_before_stop")


@pytest.mark.parametrize("bad", [float("nan"), "n/a", -1.0, 0])
def test_a_bad_venue_figure_is_not_compared(bad):
    t = _trader(leverage=20)
    t.handle_signal(_sig(1.0), AUTO, RISK)
    fake.BOOK["positions"]["ZEPHUSDT"]["liquidation"] = bad
    t.reconcile()
    assert "liq_compared" not in t.positions()["test:ZEPHUSDT"] and not _events("liquidation_before_stop")


def test_the_buffer_setting_is_in_the_status_output():
    t = _trader()
    assert t.summary()["execution"]["liquidation_buffer_pct"] == 20.0
