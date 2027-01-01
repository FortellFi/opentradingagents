"""The remote-access banner and panel rendered in node against the two state shapes.

Follows the same pattern as test_desk_v3_render.py: the page's own module is inlined (imports and
``export`` stripped, the harness provides what they named) and its pure render functions are run
against the shapes ``/api/state`` serves, so a renamed backend field breaks a test, not only the
live page. The behaviour that needs a live DOM (clearing fields) is exercised with a tiny stub.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")


def _module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = r"""
// a document stub so the module's top-level token read and its event wiring do not throw; the
// real timer is shadowed so the 1 s countdown interval never keeps node alive
const document = {querySelector: () => null, getElementById: () => null, addEventListener: () => {}};
const setInterval = () => 0;
__UTIL__
let S = {data: null, remote: null};
const askConfirm = () => {};
__REMOTE__
__BODY__
"""


def run(body: str):
    js = HARNESS.replace("__UTIL__", _module("util")).replace("__REMOTE__", _module("remote")).replace("__BODY__", body)
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as f:
        f.write(js)
        path = f.name
    r = subprocess.run(["node", path], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


RISK = {"read": "see everything", "view": "see everything and stop", "full": "do everything",
        "keys": "keys pass through the tunnel company"}


def local(**over):
    d = {"on": True, "link": "https://example.invalid/abc", "tunnel_running": True,
         "access": "read", "allow_keys": False, "level": "read", "says": "Remote: read only",
         "new_sign_in_gets": "Remote: read only",
         "config": {"access": "read", "allow_keys": False},
         "approved": {"level": "read", "at": None}, "above_approved": False,
         "open_sessions": 0, "unlocked_sessions": 0,
         "passphrase": {"set": False, "set_at": None, "cleared_at": None, "can_set": True},
         "new_browsers_wait_seconds": 0, "risk": RISK}
    d.update(over)
    return d


def remote(**over):
    d = {"access": "view", "allow_keys": False, "level": "view", "says": "Remote: view and stop",
         "unlocked": False, "can_unlock": False,
         "ceiling": {"access": "view", "allow_keys": False, "level": "view", "says": "Remote: view and stop"},
         "passphrase": {"set": True, "set_at": "2026-12-24T10:00:00Z", "cleared_at": None, "can_set": True},
         "risk": RISK, "poll_seconds": 4}
    d.update(over)
    return d


def setM(kind: str, payload: dict) -> str:
    if kind == "local":
        return f"S = {{data: {{remote_link: {json.dumps(payload)}}}, remote: null}};"
    return f"S = {{data: {{}}, remote: {json.dumps(payload)}}};"


# ── banner ──────────────────────────────────────────────────────────

def test_banner_hidden_when_never_used():
    out = run(setM("local", local(on=False)) + "console.log(JSON.stringify({b: bannerHTML(model()), used: used(model())}));")
    assert out["b"] == ""
    assert out["used"] is False


def test_banner_on_content():
    out = run(setM("local", local(on=True, open_sessions=2, unlocked_sessions=1,
                                   level="view", says="Remote: view and stop"))
              + "console.log(JSON.stringify({b: bannerHTML(model())}));")
    b = out["b"]
    assert "Remote access is on" in b
    assert "view and stop" in b
    assert "2 browsers signed in" in b and "1 unlocked" in b
    assert 'data-remote="end"' in b and 'data-remote="manage"' in b


def test_banner_quiet_line_when_off_but_passphrase_set():
    out = run(setM("local", local(on=False, passphrase={"set": True, "set_at": "2026-12-24T10:00:00Z",
                                                         "cleared_at": None, "can_set": True}))
              + "console.log(JSON.stringify({b: bannerHTML(model())}));")
    b = out["b"]
    assert "Remote access" in b and "off" in b
    assert 'data-remote="manage"' in b
    assert 'data-remote="end"' not in b   # off: no end-sessions on the quiet line


def test_banner_hidden_on_remote_page():
    out = run(setM("remote", remote()) + "console.log(JSON.stringify({b: bannerHTML(model())}));")
    assert out["b"] == ""   # the banner (and the link) are the local page's only


# ── panel: unlock entry only when can_unlock ────────────────────────

def test_unlock_entry_only_when_can_unlock():
    on = run(setM("remote", remote(can_unlock=True,
                  ceiling={"access": "full", "allow_keys": False, "level": "full", "says": "Remote: full control"}))
             + "RP.open=true; RP.host='remote'; RP.target='full'; console.log(JSON.stringify({p: panelHTML(model())}));")
    off = run(setM("remote", remote(can_unlock=False))
              + "RP.open=true; RP.host='remote'; RP.target='view'; console.log(JSON.stringify({p: panelHTML(model())}));")
    assert "Unlock full control" in on["p"] and 'id="rp-unlock-pass"' in on["p"]
    assert "Unlock full control" not in off["p"]


# ── panel: controls follow the rights, in both directions ───────────

def test_controls_raise_when_target_above_ceiling():
    out = run(setM("local", local(level="read", says="Remote: read only",
                   passphrase={"set": True, "set_at": "x", "cleared_at": None, "can_set": True}))
              + "RP.open=true; RP.host='local'; RP.target='full'; console.log(JSON.stringify({p: panelHTML(model())}));")
    p = out["p"]
    assert 'id="rp-raise-pass"' in p and 'data-remote="raise"' in p
    assert 'data-confirm="1"' in p   # full needs one confirm step


def test_controls_lower_when_target_below_ceiling():
    out = run(setM("local", local(level="full", says="Remote: full control",
                   access="full", approved={"level": "full", "at": "x"}))
              + "RP.open=true; RP.host='local'; RP.target='view'; console.log(JSON.stringify({p: panelHTML(model())}));")
    p = out["p"]
    assert 'data-remote="lower"' in p and "Lower to" in p
    assert 'id="rp-raise-pass"' not in p   # lowering needs no passphrase


def test_controls_at_ceiling_offer_nothing():
    out = run(setM("local", local(level="view", says="Remote: view and stop"))
              + "RP.open=true; RP.host='local'; RP.target='view'; console.log(JSON.stringify({p: panelHTML(model())}));")
    assert "what the link allows now" in out["p"]


def test_raise_without_passphrase_asks_to_set_one_first():
    out = run(setM("local", local(level="read", passphrase={"set": False, "set_at": None,
                                                             "cleared_at": None, "can_set": True}))
              + "RP.open=true; RP.host='local'; RP.target='full'; console.log(JSON.stringify({p: panelHTML(model())}));")
    p = out["p"]
    assert "first set a passphrase" in p
    assert 'id="rp-new"' in p and 'id="rp-again"' in p   # the set form is right there


# ── panel: the first passphrase and clearing it, on this computer only ──

PANEL = "RP.open=true; RP.host='%s'; RP.target='%s'; console.log(JSON.stringify({p: panelHTML(model())}));"
UNSET = {"set": False, "set_at": None, "cleared_at": None}


def test_the_link_says_where_the_first_passphrase_is_set():
    p = run(setM("remote", remote(passphrase={**UNSET, "can_set": False})) + PANEL % ("remote", "full"))["p"]
    assert "Set the first one on the computer that runs the dashboard" in p
    assert "on the computer that runs the dashboard.</p>" in p.split('id="rp-act">')[1]   # under the levels too
    assert 'id="rp-new"' not in p and 'data-remote="setpass"' not in p
    assert "agent to" not in p and "etup code" not in p                 # no step here is the agent's


def test_the_first_passphrase_form_is_on_this_computers_page():
    p = run(setM("local", local(passphrase={**UNSET, "can_set": True})) + PANEL % ("local", "read"))["p"]
    assert 'id="rp-new"' in p and 'id="rp-again"' in p and 'data-remote="setpass"' in p
    assert "etup code" not in p and 'data-remote="clearpass"' not in p   # nothing to clear yet


def test_clear_is_on_this_computers_page_only():
    was = {"set": True, "set_at": "2026-12-24T10:00:00Z", "cleared_at": None, "can_set": True}
    for pf in (was, {**was, "unreadable": True}):
        here = run(setM("local", local(passphrase=pf)) + PANEL % ("local", "read"))["p"]
        link = run(setM("remote", remote(passphrase=pf)) + PANEL % ("remote", "view"))["p"]
        assert 'data-remote="clearpass"' in here and 'data-remote="clearpass"' not in link
        assert "on the computer that runs the dashboard" in link
        assert "--clear-passphrase" not in here + link


def test_change_form_needs_old_passphrase():
    out = run(setM("local", local(passphrase={"set": True, "set_at": "2026-12-24T10:00:00Z",
                                               "cleared_at": None, "can_set": True}))
              + "RP.open=true; RP.host='local'; RP.target='read'; RP.changePass=true; console.log(JSON.stringify({p: panelHTML(model())}));")
    p = out["p"]
    assert 'id="rp-old"' in p and 'id="rp-new"' in p and 'id="rp-again"' in p


def test_guard_note():
    on = run(setM("local", local(passphrase={"set": True, "set_at": "x", "cleared_at": None, "can_set": True}))
             + "RP.open=true; RP.host='local'; RP.target='read'; console.log(JSON.stringify({p: panelHTML(model())}));")
    assert "Never give this passphrase to your agent" in on["p"]
    assert "Clear it if you forgot it, or did not set it" in on["p"]


# ── sessions only local ─────────────────────────────────────────────

def test_sessions_section_local_only():
    loc = run(setM("local", local()) + "RP.open=true; RP.host='local'; RP.target='read'; console.log(JSON.stringify({p: panelHTML(model())}));")
    rem = run(setM("remote", remote()) + "RP.open=true; RP.host='remote'; RP.target='view'; console.log(JSON.stringify({p: panelHTML(model())}));")
    assert 'data-remote="end"' in loc["p"] and "Signed-in browsers" in loc["p"]
    assert 'data-remote="end"' not in rem["p"]


# ── the keep-the-form rule: a repaint must not rebuild the form ─────

def test_panel_stable_when_only_counts_change():
    """The signature the panel rebuilds from must not move when only the live counts do, so a
    repaint keeps the form, the typed text and the caret. Counts live outside panelHTML."""
    body = (setM("local", local(open_sessions=1, unlocked_sessions=0))
            + "RP.open=true; RP.host='local'; RP.target='read'; const a = panelHTML(model());"
            + "S.data.remote_link.open_sessions = 7; S.data.remote_link.unlocked_sessions = 3;"
            + "const b = panelHTML(model()); console.log(JSON.stringify({same: a === b}));")
    assert run(body)["same"] is True


def test_password_fields_carry_no_value_attribute():
    """A repaint cannot leak a typed passphrase because the markup never embeds a value."""
    out = run(setM("local", local(level="read", passphrase={"set": True, "set_at": "x",
                                                             "cleared_at": None, "can_set": True}))
              + "RP.open=true; RP.host='local'; RP.target='full'; RP.changePass=true; console.log(JSON.stringify({p: panelHTML(model())}));")
    for m in re.findall(r"<input[^>]*type=\"password\"[^>]*>", out["p"]):
        assert "value=" not in m


# ── messages: error text shown as given, and the 429 countdown ──────

def test_error_text_shown_as_given():
    out = run("RP.msg = 'The remote link is read only.'; RP.msgCls = 'bad'; console.log(JSON.stringify({m: msgHTML()}));")
    assert "The remote link is read only." in out["m"]
    assert '"bad"' in out["m"] or "bad" in out["m"]


def test_wait_countdown():
    out = run("RP.waitUntil = Date.now() + 4200; console.log(JSON.stringify({m: msgHTML()}));")
    assert "Try again in 5 seconds" in out["m"]


# ── escaping: every value from data is escaped ──────────────────────

def test_strings_from_data_are_escaped():
    evil = {"read": "<b>r</b>", "view": "v", "full": "f", "keys": "k"}
    out = run(setM("remote", remote(risk=evil, note="<script>alert(1)</script>",
                   ceiling={"access": "full", "allow_keys": False, "level": "full", "says": "Remote: full control"},
                   level="view", says="Remote: view and stop"))
              + "RP.open=true; RP.host='remote'; RP.target='read'; console.log(JSON.stringify({p: panelHTML(model())}));")
    p = out["p"]
    assert "<script>alert(1)</script>" not in p
    assert "&lt;script&gt;" in p
    assert "<b>r</b>" not in p and "&lt;b&gt;r&lt;/b&gt;" in p


# ── clearing fields after an answer (needs a tiny DOM) ──────────────

def test_clear_fields_zeroes_passwords():
    body = r"""
    const pw1 = {type: "password", value: "hunter2hunter2"};
    const pw2 = {type: "password", value: "hunter2hunter2"};
    const nope = {type: "text", value: "keep"};
    const host = {querySelectorAll: sel => (sel === "input[type=password]" ? [pw1, pw2] : [nope])};
    document.querySelector = () => host;
    clearFields();
    console.log(JSON.stringify({pw1: pw1.value, pw2: pw2.value, nope: nope.value}));
    """
    out = run(body)
    assert out["pw1"] == "" and out["pw2"] == ""
    assert out["nope"] == "keep"   # a non-secret field is left alone


# A page with a real enough event target: the listeners the module adds are kept and can be fired.
EVENTS = r"""
const on = {}; const posts = []; let asked = null;
const pw = {type: "password", value: "wrong-passphrase"};
const msg = {innerHTML: "", _h: ""};
const panel = {innerHTML: "", _h: "", contains: () => false,
  querySelectorAll: () => [pw], querySelector: s => (s === "#rp-msg" ? msg : null)};
"""


def events(body: str):
    """Run ``body`` with working listeners, a stubbed server and a stubbed confirm step."""
    js = HARNESS.replace("const document = {querySelector: () => null, getElementById: () => null, addEventListener: () => {}};",
                         EVENTS + """const document = {activeElement: null, getElementById: () => pw,
  querySelector: s => (s === "#rpanel" ? panel : null),
  addEventListener: (k, f) => { (on[k] = on[k] || []).push(f); }};
const fire = (k, e) => on[k].forEach(f => f(e));
const loadState = async () => {};
let answer = {ok: true, status: 200, json: async () => ({ended_sessions: 2})};
const fetch = async (path, o) => { posts.push([path, JSON.parse(o.body)]); return answer; };""")
    js = js.replace("const askConfirm = () => {};", "const askConfirm = d => { asked = d; };")
    js = js.replace("__UTIL__", _module("util")).replace("__REMOTE__", _module("remote"))
    js = js.replace("__BODY__", "(async () => {" + body + "})();")
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as f:
        f.write(js)
        path = f.name
    r = subprocess.run(["node", path], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


CLICK = """
const press = a => fire("click", {preventDefault(){}, target: {closest: () => ({dataset: {remote: a}})}});
const settle = () => new Promise(r => setTimeout(r, 20));
"""


def test_end_all_sessions_works_from_the_banner_with_the_panel_closed():
    out = events(CLICK + f"S.data = {{remote_link: {json.dumps(local())}}};" + """
    press("end");
    const before = posts.length;            // nothing is sent before the confirm step
    asked.onOk(); await settle();
    console.log(JSON.stringify({before, posts, msg: RP.msg, open: RP.open}));
    """)
    assert out["before"] == 0
    assert out["posts"] == [["/api/remote/end-sessions", {}]]
    assert out["open"] and "2 browsers were signed out" in out["msg"]


def test_clearing_the_passphrase_asks_first():
    out = events(CLICK + f"S.data = {{remote_link: {json.dumps(local())}}};" + """
    RP.open = true; press("clearpass");
    const before = posts.length;            // nothing is sent before the confirm step
    asked.onOk(); await settle();
    console.log(JSON.stringify({before, posts, msg: RP.msg, title: asked.title}));
    """)
    assert out["before"] == 0 and out["title"] == "Clear the passphrase?"
    assert out["posts"] == [["/api/remote/clear-passphrase", {}]]
    assert "read only" in out["msg"] and "2 browsers were signed out" in out["msg"]


def test_a_refused_passphrase_does_not_stay_in_the_field():
    out = events(CLICK + f"S.data = {{remote_link: {json.dumps(local())}}};" + """
    answer = {ok: false, status: 403, json: async () => ({error: "That passphrase is not right."})};
    RP.open = true; press("unlock"); await settle();
    console.log(JSON.stringify({posts, value: pw.value, msg: RP.msg}));
    """)
    assert out["posts"] == [["/api/remote/unlock", {"passphrase": "wrong-passphrase"}]]
    assert out["value"] == ""
    assert out["msg"] == "That passphrase is not right."


def test_enter_presses_the_button_of_its_own_field():
    out = events(f"S.data = {{remote_link: {json.dumps(local())}}};" + """
    let clicks = 0, stopped = 0; RP.open = true;
    const box = {querySelector: () => ({click(){ clicks++; }})};
    const input = {closest: s => (s === ".rp-act" ? box : null)};
    fire("keydown", {key: "Enter", preventDefault(){ stopped++; }, target: {closest: () => input}});
    fire("keydown", {key: "Enter", preventDefault(){ stopped++; }, target: {closest: () => null}});
    console.log(JSON.stringify({clicks, stopped}));
    """)
    assert out == {"clicks": 1, "stopped": 1}


# ── the rest of the page over the link: buttons follow the rights ────

def _page_bar(rights, stopped, kill=False):
    """The top bar, the Trading window and the strips from the real trading.js, with the real rights
    helpers of state.js. In #166 the stop/allow controls moved off the top bar (now one icon that
    opens the Trading window) into that window; the window and the stop banner carry the actions, so
    this renders all three and the test checks the rights on each."""
    import test_stop_feedback_render as page
    state_js = (STATIC / "state.js").read_text()
    a = state_js.index("export const remoteCan"); b = state_js.index("export const START_EQUITY")
    js = page.HARNESS[:page.HARNESS.index("(async () => {")]
    line = next(x for x in js.splitlines() if x.startswith("const remoteCan"))
    js = js.replace(line, state_js[a:b].replace("export ", ""))
    js = js.replace("__UTIL__", (STATIC / "util.js").read_text().replace("export ", ""))
    js = js.replace("__TRADING__", page._trading_module())
    js += f"""
const more = _el(); more.dataset = {{}}; more.lastChild = {{nodeValue: ""}};
document.querySelector("#moreSheet").querySelector = () => more;
S.remote = {json.dumps(rights)}; S.view = "overview";
seed({{kill_switch: {json.dumps(kill)}, stop_entries: {{on: {json.dumps(stopped)}, until: null}}}});
paintBar();
console.log(JSON.stringify({{top: document.querySelector("#topkill").innerHTML, bar: bar(), win: tradeWinHTML(), more: !more.hidden}}));"""
    r = subprocess.run(["node", "--input-type=module", "-"], input=js, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


READ = {"access": "read", "allow_keys": False, "can_unlock": False}
VIEW = {"access": "view", "allow_keys": False, "can_unlock": False}
LOCKED = {**VIEW, "can_unlock": True}
FULL = {"access": "full", "allow_keys": False, "can_unlock": False}


@pytest.mark.parametrize("rights, stop, allow", [(None, True, True), (READ, False, False), (VIEW, True, False),
                                                 (LOCKED, True, False), (FULL, True, True)])
def test_stop_and_allow_new_trades_follow_the_rights(rights, stop, allow):
    """The stop/allow actions follow the rights wherever they live now: the Trading window and the
    stop banner. The always-visible top bar only opens the window and never carries a stop or allow
    action itself, so no remote link can act straight from the bar."""
    off, on = _page_bar(rights, stopped=False), _page_bar(rights, stopped=True)
    # the one top-bar control only opens the Trading window; the direct stop/allow actions are never
    # on the always-visible bar, on this computer or over the link
    assert 'data-tr="tradewin-open"' in off["top"]
    for html in (off["top"], on["top"]):
        for leak in ('data-tr="kill"', 'data-tr="stopentries"', 'data-tr="allow-entries"'):
            assert leak not in html
    # not stopped: the window offers Stop new trades and Stop all trading only with view+ rights
    assert ('data-tr="win-stopnew"' in off["win"]) is stop
    assert ('data-tr="win-stopall"' in off["win"]) is stop
    # stopped: everybody sees the state; only full control may allow again, and the others read why not
    assert "New trades are stopped" in on["top"] and "New trades are stopped." in on["bar"]
    assert ('data-tr="win-allow"' in on["win"]) is allow            # in the window
    assert ('data-tr="allow-entries"' in on["bar"]) is allow        # on the stop banner
    assert on["more"] is True                                       # the More menu only opens the gated window
    if not allow:
        why = "enter your passphrase under Manage." if rights["can_unlock"] else "to full control"
        assert why in on["bar"]


def test_on_a_phone_the_remote_pill_never_pushes_a_stop_button_off_the_screen():
    """Title, pill, "Stopped", "Stop" and the bell do not fit one 390px row: the pill and the bell
    get a second one, so Stop all trading stays reachable (it was cut off at the right edge)."""
    css = (STATIC.parent / "dashboard.html").read_text()
    phone = css[css.index(".topbar:has(.rmt:not([hidden])){height:auto"):]
    assert "flex-wrap:wrap" in phone[:200]
    assert ".topbar .rmt{order:9;flex:1 1 calc(100% - 42px)}" in phone
