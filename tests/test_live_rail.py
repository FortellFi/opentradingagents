"""The Now panel (the strip opened in full), the one status badge, and the goal in the sidebar.

The model is exercised in node (live_rail_render.mjs); here the page and its modules are checked
for the wiring the design depends on: the rail markup and its "Now" title, the single status badge
that also opens the panel, the body adjusting to its real width (so nothing is clipped when the
panel is open), the one-line marquee, and the goal pinned at the bottom of the sidebar.
"""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the rail model")
def test_rail_model_groups_the_live_data():
    r = subprocess.run(["node", str(ROOT / "tests" / "live_rail_render.mjs")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_page_carries_the_rail_titled_now():
    page = PAGE.read_text()
    for marker in ('id="liveRail"', 'id="liveBody"', 'id="liveBackdrop"', 'id="liveClose"'):
        assert marker in page, f"the page is missing {marker}"
    # the rail is a labelled region named "Now", hidden from assistive tech until opened
    assert 'class="liverail" id="liveRail" aria-label="Now" aria-hidden="true"' in page
    assert ">Now</div>" in page, "the panel head reads Now, not Live"


def test_one_badge_is_the_status_and_the_toggle():
    page = PAGE.read_text()
    # the status badge is the single control that opens the panel: no separate toggle button
    assert 'id="liveToggle"' not in page, "the separate Live toggle is gone; the badge is the toggle"
    assert 'class="conn" id="conn" type="button"' in page
    assert 'aria-controls="liveRail"' in page and 'aria-expanded="false"' in page
    # it still carries the amber count, the update time and a chevron
    assert 'id="liveToggleCount"' in page and 'id="upd"' in page and 'class="conn-cv"' in page
    # a bad connection/trading state wins over the amber count's colour
    assert ".conn[data-s=wait] .lr-tcount" in page and ".conn[data-s=stopped] .lr-tcount" in page
    # the badge states keep their colours
    for s in ("[data-s=live]", "[data-s=wait]", "[data-s=stopped]"):
        assert f".conn{s}" in page
    app = (STATIC / "app.js").read_text()
    assert '"#conn"' in app, "the badge is wired as the panel toggle"


def test_opening_the_panel_adjusts_the_body_and_hides_the_strip():
    page = PAGE.read_text()
    # a wide screen gets a third grid column (the body reflows narrower); it is not an overlay there
    assert "body[data-rail=open] .app{grid-template-columns:232px minmax(0,1fr) 332px}" in page
    # the strip and the panel never show the same thing at once
    assert "body[data-rail=open] .topstrip{display:none}" in page
    # below 1200 it is an overlay drawer with a backdrop
    assert ".lr-backdrop{" in page and "body[data-rail=open] .lr-backdrop{" in page
    assert ".liverail{transition:none}" in page and ".lr-new{animation:none}" in page


def test_pages_answer_to_their_real_width_so_nothing_is_clipped():
    page = PAGE.read_text()
    # .main is a container, so content responds to the width it really has (panel open or narrow window)
    assert "container-type:inline-size;container-name:main" in page
    # the wide Positions table drops to the card layout when the body is narrow, not just on a phone
    assert "@container main (max-width:1040px)" in page
    assert ".pos-mcards{display:block}" in page


def test_the_marquee_items_never_wrap():
    page = PAGE.read_text()
    # every item and its parts stay on one line, and the static fallback does not wrap items either
    assert "white-space:nowrap;font-variant-numeric:tabular-nums" in page
    assert ".ts-item>*{white-space:nowrap;flex:none}" in page
    assert ".ts-track.rm{animation:none;white-space:nowrap;flex-wrap:nowrap" in page


def test_the_panel_is_painted_each_tick_and_wired_to_persist():
    feed = (STATIC / "feed.js").read_text()
    assert "export function railModel()" in feed and "export function paintRail()" in feed
    assert "paintRail();" in feed, "paintRail is not called from the clock"
    # the four groups, most urgent first
    for title in ('"Needs you"', '"Open now"', '"Just happened"', '"Running"'):
        assert title in feed, f"the panel is missing the {title} group"
    # the cleaner structure: a one-line summary, a side chip and a distance bar on Open now, a
    # Today/Earlier timeline, and group collapse remembered per computer
    assert "lr-summary" in feed and "lr-chip" in feed and "lr-dist" in feed
    assert '"Today"' in feed and '"Earlier"' in feed
    assert "RAIL_GRP_KEY" in feed and "saveCollapsed" in feed
    app = (STATIC / "app.js").read_text()
    assert 'localStorage.setItem(RAIL_KEY' in app and 'localStorage.getItem(RAIL_KEY)' in app
    assert 'e.key === "Escape"' in app


def test_the_goal_is_pinned_at_the_bottom_of_the_sidebar():
    page = PAGE.read_text()
    # the goal block lives in the sidebar foot (below the account card when there is one); a slim
    # line on a phone; and the panel opens from it
    for marker in ('id="sideFoot"', 'id="goalSide"', 'id="goalBar"', 'id="goalPanel"'):
        assert marker in page, f"the page is missing {marker}"
    assert ".side-foot{margin-top:auto" in page
    # the top-bar pill and the sidebar-top chip from the prototype are gone
    assert 'id="goalPill"' not in page and 'id="goalChip"' not in page
    desk = (STATIC / "desk-v3.js").read_text()
    # the Overview carries no goal card at all (the user's choice): the goal is in the sidebar
    assert "function overviewGoalCard" not in desk and "overviewGoalCard()" not in desk
    goal = (STATIC / "goalopt.js").read_text()
    assert "function sideHTML" in goal and "function shortName" in goal and "function deriveName" in goal
    # the full goal is kept for the hover/panel; the short name never shows "..."
    assert "esc(shown(d))" in goal and "goal_name" in goal
