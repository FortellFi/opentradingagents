"""The Settings page (#settings) gathers the controls that used to sit in a corner of Connections,
Your profile and the bell menu. These tests pin:
  - the page exists, is reachable from the sidebar and the phone More menu, and routes to sections;
  - every part that MOVED keeps a quiet link row at the place it came from;
  - the alert settings grew an in-page pop-up switch and a "Did you see it?" confirmation.
Run with the page's render harness where a node render adds value; otherwise source pins, which is
how the rest of the dashboard's structure is guarded.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"


def read(name: str) -> str:
    return (STATIC / name).read_text()


# ───────────────────────────────────────────────── the page shell and routing

def test_the_settings_page_is_in_the_shell_and_the_nav():
    html = PAGE.read_text()
    assert 'id="v-settings"' in html and 'id="settings"' in html, "the Settings view and section are missing"
    # a sidebar item and a phone More-menu item, both data-view=settings
    assert html.count('data-view="settings"') >= 2, "Settings must be in the sidebar and the More menu"
    # the in-page alert pop-up stack
    assert 'id="altoasts"' in html, "the in-page alert pop-up container is missing"


def test_the_router_knows_the_settings_sections():
    app = read("app.js")
    assert 'parts[0] === "settings"' in app, "the router does not handle #settings"
    assert "SET_SECTIONS" in app and "SET.section" in app, "the router does not open a section"
    assert 'S.view === "settings"' in app, "writeHash does not write #settings"


def test_render_shows_and_paints_the_settings_view():
    state = read("state.js")
    assert "paintSettings" in state, "render() never calls paintSettings"
    assert 'settings: "Settings"' in state, "the page title for Settings is missing"
    assert 'S.view !== "settings"' in state, "the Settings view is never shown or hidden"


def test_settings_module_has_its_sections():
    s = read("settings.js")
    for sec in ["alerts", "appearance", "safety", "about"]:
        assert f'"{sec}"' in s, f"the {sec} section is missing from settings.js"
    assert "export const SET" in s and "export const SET_SECTIONS" in s
    assert "export function paintSettings" in s


# ───────────────────────────────────────────────── the moved parts keep a link

def test_appearance_moved_to_settings_and_profile_links_to_it():
    s = read("settings.js")
    assert "data-themetoggle" in s and "data-motiontoggle" in s, "the Appearance switches must live in Settings"
    prof = read("profile.js")
    assert "data-themetoggle" not in prof and "data-motiontoggle" not in prof, \
        "the Appearance switches must not render on Your profile anymore"
    assert "#settings/appearance" in prof, "Your profile must keep a link to Appearance in Settings"


def test_the_bell_keeps_two_switches_and_links_to_all_settings():
    al = read("alerts.js")
    # the bell panel keeps the desktop and sound switches, and gains the link to the full page
    assert 'data-al="desktop"' in al and 'data-al="sound"' in al
    assert 'data-al="settings"' in al and "All alert settings" in al
    assert '"#settings/alerts"' in al, "the bell link must open the alerts section"


# ───────────────────────────────────────────────── the new alert behaviour

def test_in_page_popups_and_did_you_see_it_exist():
    al = read("alerts.js")
    # the in-page pop-up switch (on by default), the toast renderer, and its own container
    assert 'data-al="inpage"' in al and "AL.inpage" in al
    assert "function showToast" in al and 'getElementById("altoasts")' in al
    # the "Did you see it?" confirmation, remembered on this computer, with an amber unconfirmed state
    assert 'data-al="seen-yes"' in al and 'data-al="seen-no"' in al
    assert "CONFIRM_KEY" in al and "Not confirmed on this computer" in al
    # per-platform steps, chosen from the running system, with no server or shell notification
    assert "function platformSteps" in al and "System Settings" in al


def test_no_notification_goes_through_the_server_or_a_shell():
    al = read("alerts.js")
    # a notification is a browser Notification or an in-page toast only
    assert "new Notification" in al
    assert "/api/alert" not in al and "exec(" not in al and "child_process" not in al


# ───────────────────────────────────────────────── round 2: truthful text and the aligned table

def test_safety_names_and_reads_match_connections():
    s = read("settings.js")
    # the pause names and sources are Connections' own, not invented ones
    assert "After stops" in s and "After a loss" in s
    assert "pause_after_stops" in s and "pause_after_loss_candles" in s
    assert "Pause after a losing streak" not in s and "Pause around a daily loss" not in s
    # the daily loss limit, biggest position and the real per-account floor are shown
    assert "Daily loss limit" in s and "max_daily_loss_usd" in s
    assert "Biggest position" in s and "max_notional_usd" in s
    assert "floorFor" in s, "the floor that really applies per account must use floorFor"


def test_about_does_not_claim_the_agent_reads_the_keys():
    s = read("settings.js")
    # the old false line is gone; the true statement is present
    assert "only your agent on this machine can read them" not in s
    assert "your agent never sees them" in s
    # "nothing is sent anywhere" must not be overstated
    assert "Nothing here is sent anywhere" not in s


# ───────────────────────────────────────────────── the open profile question spacing

def test_open_profile_questions_get_spacing():
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))
    m = re.search(r"\.profq \.qh\{[^}]*\}", css)
    assert m and "margin-bottom" in m.group(0), "the open question heading must sit clear of the control"


# ───────────────────────────────────────────────── everything still parses

@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to parse the modules")
@pytest.mark.parametrize("mod", ["settings.js", "alerts.js", "profile.js", "app.js", "state.js"])
def test_the_changed_modules_parse(mod):
    r = subprocess.run(["node", "--check", str(STATIC / mod)], capture_output=True, text=True)
    assert r.returncode == 0, f"{mod} does not parse:\n{r.stderr}"
