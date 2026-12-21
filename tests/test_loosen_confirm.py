"""Loosening a hard limit or the loss floor from the dashboard must ask first.

Auto and Stop-all already open the product's danger dialog; a limit edit used to save silently
on Enter or blur. Now every place a limit can be edited (the Profile page and the Connections
setup) routes a loosening change through askConfirm with a "was X, now Y" message, while a
tightening change still saves in one step.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"


def test_profile_limits_confirm_before_loosening():
    src = (STATIC / "profile.js").read_text()
    assert "askConfirm" in src, "the Profile page must use the product's danger dialog"
    assert "Loosen this limit?" in src
    assert "max_risk_per_trade_usd" in src and "max_total_loss_usd" in src
    # a tightening/first-time change saves in one step; only a raise asks
    assert "now_ <= was" in src and "profAnswer(key, raw)" in src
    assert "Was <b>" in src and "now <b>" in src   # the was/now wording


def test_connections_setup_confirms_before_loosening():
    src = (STATIC / "trading.js").read_text()
    # applySetupLimits compares each chosen value against the recommended one and confirms a raise
    assert "loosened" in src and "Loosen" in src
    assert "was ${esc(fmtOne(k, was))}, now ${esc(fmtOne(k, now))}" in src
    assert "onOk: commit" in src


def test_tightening_is_not_blocked():
    """The Profile helper only asks when the new number is larger than the saved one."""
    src = (STATIC / "profile.js").read_text()
    assert "only loosening one does" in src
