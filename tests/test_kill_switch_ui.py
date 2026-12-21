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
    # the first phone media block, where the top bar is restyled (anchored on the kill button's
    # phone style, .topstop)
    m = re.search(r"@media \(max-width:760px\)\{.*?\.topstop\{.*?\}", css, re.S)
    assert m, "could not find the phone top-bar media block"
    return m.group(0)


def test_the_kill_switch_is_not_hidden_on_phones():
    block = _mobile_block()
    assert ".topkill{display:none}" not in block, "the kill switch must stay reachable at phone width"
    # the theme toggle no longer lives in the top bar at all (it moved to the Profile page), so there
    # is no #themeBtn to hide
    assert 'id="themeBtn"' not in PAGE.read_text(), "the theme toggle moved off the top bar to Profile"


def test_the_theme_toggle_moves_to_the_profile_page():
    prof = (STATIC / "profile.js").read_text()
    assert "data-themetoggle" in prof, "the theme toggle must be offered on the Profile page"


def test_the_status_pill_shows_the_stopped_state():
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))
    assert "data-s=stopped" in css, "a persistent stopped state for the status pill is missing"
    feed = (STATIC / "feed.js").read_text()
    assert "kill_switch" in feed and '"Trading stopped"' in feed
    assert re.search(r'if\s*\(\s*killed\s*\)\{\s*s\s*=\s*"stopped"', feed), \
        "the kill switch must override the pill to the stopped state"


def test_the_kill_confirm_dialog_is_kept():
    tr = (STATIC / "trading.js").read_text()
    assert 'data-tr="kill"' in tr and "export function confirmKill()" in tr
