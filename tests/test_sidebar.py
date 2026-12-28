"""The left sidebar collapses to a narrow rail and opens again. The choice is remembered and applied
before the first paint (so a collapsed rail never flashes open), the page names become hover labels,
the nav counts become corner badges, and nothing in the sidebar is dropped. The nav items are read
from the DOM, not a hardcoded list, so a page added elsewhere is carried along.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"


def _css():
    return "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))


def test_the_choice_is_applied_before_the_first_paint():
    page = PAGE.read_text()
    head = page[:page.index("</head>")]
    # a plain (non-module) script in the head, so it runs before the body renders: no jump on load
    m = re.search(r"<script>(?:(?!</script>).)*ota\.side(?:(?!</script>).)*</script>", head, re.S)
    assert m, "the pre-paint sidebar script must be in the head"
    s = m.group(0)
    assert 'localStorage.getItem("ota.side")' in s
    assert '=== "collapsed"' in s and 'setAttribute("data-side", "collapsed")' in s
    # it must run before the app module (which only loads after the first paint)
    assert page.index(m.group(0)) < page.index('src="/static/app.js"')


def test_the_sidebar_has_an_open_close_control_in_the_brand():
    page = PAGE.read_text()
    brand = page[page.index('<div class="brand">'):page.index("</nav>")]
    assert 'id="sideToggle"' in brand and 'aria-expanded="true"' in brand
    assert 'aria-label="Collapse sidebar"' in brand           # a named control, not an icon alone


def test_the_module_persists_and_reads_the_items_from_the_dom():
    src = (STATIC / "sidebar.js").read_text()
    assert "export function wireSidebar" in src
    assert 'localStorage.setItem(KEY' in src and 'localStorage.getItem(KEY' not in src  # write here; read is pre-paint
    assert 'const KEY = "ota.side"' in src
    # nav items come from the DOM, never a fixed list, so a page added elsewhere is carried along
    assert 'querySelectorAll(".side .nav button")' in src
    # the choice is wired in at boot
    app = (STATIC / "app.js").read_text()
    assert 'import {wireSidebar}' in app and "wireSidebar();" in app


def test_collapsed_is_a_rail_that_keeps_everything():
    css = _css()
    assert "html[data-side=collapsed] .app{grid-template-columns:64px 1fr}" in css   # the narrow rail
    assert "html[data-side=collapsed] .side .brand-top{display:none}" in css          # the app name folds away
    assert "html[data-side=collapsed] .side .brand-ver{" in css                       # the version stays, under the logo
    # the page labels are hidden (icon-only) but still in the a11y tree (font-size:0, not display:none)
    assert re.search(r"html\[data-side=collapsed\] \.side \.nav button\{[^}]*font-size:0", css)
    assert "display:none" not in re.search(r"html\[data-side=collapsed\] \.side \.nav button\{[^}]*\}", css).group(0)
    # nav counts become small corner badges, not dropped
    assert re.search(r"html\[data-side=collapsed\] \.side \.nav \.count\{[^}]*position:absolute", css)
    # the goal ring stays as the foot icon; the account notice shrinks to its icon
    assert "html[data-side=collapsed] #goalSide .gs-tx{display:none}" in css
    assert "html[data-side=collapsed] #acSide" in css


def test_the_width_change_is_animated_but_not_under_reduced_motion():
    css = _css()
    assert re.search(r"\.app,\.side\{transition:grid-template-columns", css)
    assert "body[data-motion=off] .app,body[data-motion=off] .side{transition:none}" in css
    assert re.search(r"@media \(prefers-reduced-motion:reduce\)\{\.app,\.side\{transition:none", css)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_toggling_updates_the_state_the_label_and_the_store(tmp_path):
    """Behavioural: a click flips data-side, saves the choice, keeps the toggle's aria/label in step,
    and sets a hover title on every nav button when collapsed (read from the item's own text)."""
    src = re.sub(r"^import .*$", "", (STATIC / "sidebar.js").read_text(), flags=re.M)
    js = r"""
let store = {};
const localStorage = {getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }};
const rootEl = {a: {}, getAttribute(k){ return k in this.a ? this.a[k] : null; }, setAttribute(k, v){ this.a[k] = v; }};
function navBtn(view, name){ return {dataset: {view}, textContent: name, t: {}, title: "",
  setAttribute(){}, removeAttribute(k){ if (k === "title") this.title = ""; } }; }
const NAV = [navBtn("overview", "Overview"), navBtn("desk", "Desk"), navBtn("profile", "Your profile")];
const toggle = {a: {}, title: "", click: null,
  setAttribute(k, v){ this.a[k] = v; }, getAttribute(k){ return k in this.a ? this.a[k] : null; },
  addEventListener(ev, fn){ if (ev === "click") this.click = fn; }};
const document = {documentElement: rootEl,
  querySelector: s => (s === "#sideToggle" ? toggle : null),
  querySelectorAll: s => (s === ".side .nav button" ? NAV : []),
  addEventListener(){}};
const window = {dispatchEvent(){}}; const Event = function(){};
const $ = s => document.querySelector(s);
__SRC__
wireSidebar();
const out = {start: rootEl.getAttribute("data-side"), startLabel: toggle.getAttribute("aria-label")};
toggle.click();                                   // collapse
out.afterCollapse = rootEl.getAttribute("data-side");
out.stored = store["ota.side"];
out.expanded = toggle.getAttribute("aria-expanded");
out.label = toggle.getAttribute("aria-label");
out.navTitle = NAV[2].title;                      // "Your profile" as a hover label
toggle.click();                                   // open again
out.afterOpen = rootEl.getAttribute("data-side");
out.storedOpen = store["ota.side"];
console.log(JSON.stringify(out));
""".replace("__SRC__", src)
    f = tmp_path / "side.mjs"
    f.write_text(js)
    import json
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["start"] == "open" and o["startLabel"] == "Collapse sidebar"   # default open
    assert o["afterCollapse"] == "collapsed" and o["stored"] == "collapsed"
    assert o["expanded"] == "false" and o["label"] == "Expand sidebar"
    assert o["navTitle"] == "Your profile"                                  # the page name is the hover label
    assert o["afterOpen"] == "open" and o["storedOpen"] == "open"


def test_the_closed_sidebar_shows_the_account_card_as_one_icon():
    """Closed, the card's texts and buttons do not fit: one icon with the words in its label stands
    for it, and opens the same window. Nothing that needs the user disappears."""
    from pathlib import Path
    root = Path(__file__).parents[1] / "dashboard"
    css, js = (root / "dashboard.html").read_text(), (root / "static" / "accounts.js").read_text()
    assert "html[data-side=collapsed] #acSide .ac-note{display:none}" in css
    assert "html[data-side=collapsed] #acSide .ac-rail{display:flex}" in css
    assert ".ac-rail{display:none" in css                      # open: the full card only
    fn = js[js.index("function acRailHTML("):]
    fn = fn[:fn.index("\n}")]
    assert "aria-label" in fn and "data-acopen" in fn and "unreadable" in fn
    assert "acRailHTML(list) + done + acNoticeHTML(list, false)" in js
