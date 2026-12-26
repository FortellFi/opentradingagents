"""The kill switch is a hard-rule control, so the chrome must never hide it or lie about it.

Two regressions this guards:
  1. The "Stop all trading" button was display:none below 760px with no mobile replacement, while
     the theme toggle kept its slot. On a phone the kill switch must stay in the top bar; the theme
     toggle moves to the Profile page.
  2. While the kill switch is on, the status pill still read a plain green "Live". The pill must
     show the stopped state persistently instead.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"


def _mobile_block():
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))
    # the first phone media block, where the top bar is restyled (anchored on the status pill, .conn)
    m = re.search(r"@media \(max-width:760px\)\{.*?\.conn\{", css, re.S)
    assert m, "could not find the phone top-bar media block"
    return m.group(0)


def test_the_trading_control_is_not_hidden_on_phones():
    # the kill switch now lives inside the one trading control, which keeps its top-bar slot at phone
    # width (same button, same window)
    block = _mobile_block()
    assert ".topkill{display:none}" not in block, "the trading control must stay reachable at phone width"
    assert 'id="tradeCtl"' in (STATIC / "trading.js").read_text()
    # the theme toggle no longer lives in the top bar at all (it moved to the Profile page)
    assert 'id="themeBtn"' not in PAGE.read_text(), "the theme toggle moved off the top bar to Profile"


def test_the_theme_toggle_is_reachable_in_settings():
    # The theme toggle moved from the top bar to Your profile, and then (with Appearance) to the
    # Settings page. It must still be offered somewhere the user can reach.
    settings = (STATIC / "settings.js").read_text()
    assert "data-themetoggle" in settings, "the theme toggle must be offered on the Settings page"
    # and Your profile keeps a quiet link to where it moved
    prof = (STATIC / "profile.js").read_text()
    assert "#settings/appearance" in prof, "Your profile must link to Appearance in Settings"


def test_the_trading_control_shows_the_stopped_state():
    # the stopped state is a red stop icon on the trading control, named in words in the window
    css = PAGE.read_text()
    assert ".tradectl.stopped{color:var(--down)" in css
    tr = (STATIC / "trading.js").read_text()
    assert "All trading is stopped" in tr and "export const tradeStateWord" in tr
    # the brand line still names the stopped state (feed.js keeps the kill override for it)
    feed = (STATIC / "feed.js").read_text()
    assert "kill_switch" in feed and '"Trading stopped"' in feed
    assert re.search(r'if\s*\(\s*killed\s*\)\{\s*s\s*=\s*"stopped"', feed)


def test_stopping_all_trading_is_two_clicks_from_the_window():
    # open the window (one click), press Stop all trading (two): the button stops directly, no extra
    # dialog and no typing, so the emergency stop stays fast from any page
    tr = (STATIC / "trading.js").read_text()
    assert 'data-tr="win-stopall"' in tr
    assert re.search(r'if \(a === "win-stopall"\) return void setKill\(true\)', tr)
