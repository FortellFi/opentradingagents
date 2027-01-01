"""Auto ideas (the Describe-stage card) rendered in node. No browser, no network.

Runs the page's real render functions from static/autoideas.js against the body the
/api/auto-ideas contract serves, so a renamed field breaks the test, not just the page.
A guard test keeps every part of today's Describe in place, in the same order.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_bookcheck_render import _state   # state.js's own remoteCan and hereOnly

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render functions")


def _module(name):
    src = re.sub(r"^import .*;$", "", (STATIC / f"{name}.js").read_text(), flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


# a made-up idea, as the fake engine serves (ZEPH / ACME / sample-*), never a real name
def _idea(result="pass", **over):
    idea = {
        "id": "id-41", "number": 41, "name": "ZEPH breakout <x>", "asset": "crypto", "market": "ETHUSDT",
        "text": "buy strong breakouts, exit on a close back inside", "at": 1_700_000_000,
        "result": result, "reason": "It did not clear the worst-drop limit", "on_paper": result == "pass",
        "plan_locked": True, "model": "",
        "why": "momentum tends to hold in strong crypto trends",
        "confirm": {"source": "phoenix", "return_pct": 1.4, "trades": 3,
                    "says": "On the last 400 candles of phoenix: +1.4% in 3 trades. This does not decide."},
        "paper_note": "On a pass it started on paper by itself.",
        "code": {"says": "Written by Auto ideas. Nobody has read its code. It runs locked away from your files and keys.",
                 "read": False},
        "measures": [
            {"key": "return_pct", "label": "Return", "got": 34, "needed": "> 0", "ok": True},
            {"key": "max_drawdown_pct", "label": "Worst drop", "got": 11, "needed": "15% or less", "ok": True},
            {"key": "trades", "label": "Trades", "got": 120, "needed": "80 or more", "ok": True},
        ],
        "strategy_href": "#strategy/zeph",
    }
    idea.update(over)
    return idea


BAR = {"trades_min": 80, "sharpe_min": 1.0, "profit_factor_min": 1.2, "max_drawdown_pct": 15, "oos_min": 0}


def _data(**over):
    d = {
        "settings": {"on": True, "paused": False, "every_hours": 2, "markets": ["crypto"], "max_per_day": 8,
                     "model": "", "to_paper": True, "bar": BAR},
        "state": "waiting", "agent": {"name": "grokbot", "found": True}, "now": None,
        "next_at": 1_700_003_600, "next_asset": "crypto",
        "tally": {"tried": 42, "passed": 5, "listed": 40, "before": {"tried": 2, "passed": 0, "says": "earlier"}},
        "today": [{"id": "a", "result": "pass"}, {"id": "b", "result": "fail"}], "today_left": 6,
        "recent": [_idea()], "last": _idea(), "problem": None, "says": "On, next idea soon",
    }
    d.update(over)
    return d


def _render(call, data=None, full="true", mode='"card"', form="null", started="false"):
    data_js = "null" if data is None else json.dumps(data)
    js = f"""
const el = {{innerHTML: "", querySelector: () => null, focus: () => {{}}, dataset: {{}}}};
const document = {{querySelector: () => el, getElementById: () => el, createElement: () => el,
  addEventListener: () => {{}}, body: {{appendChild: () => {{}}}}, activeElement: null, hidden: false}};
{_module("util")}
const getJSON = async () => ({{}}), post = async () => ({{}}), render = () => {{}};
const loadState = async () => {{}}, stratLoad = async () => {{}};
const S = {{remote: {full} ? null : {{access: "full", allow_keys: true}}}};   // "false": the most a link can ever have
{_state("remoteCan", "hereOnly")}
const info = (t, l) => (t ? '<button class="itip" data-tip="' + t + '"></button>' : ""),
  now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
AI.data = {data_js}; AI.mode = {mode}; AI.form = {form}; AI.started = {started};
process.stdout.write({call});
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_off_shows_the_turn_on_and_how_it_works():
    h = _render("aiCard()", _data(state="off", now=None))
    assert 'data-ai="turnon"' in h and "Turn on" in h
    assert 'data-ai="how"' in h and "How it works" in h
    # no running or change controls when off
    assert 'data-ai="pause"' not in h


SAYS = "use the computer that runs the dashboard."


def _off(html, *still):
    """Every control that would change something is off, and the page says once where to change it."""
    live = [c for c in re.findall(r"<(?:button|input|select|textarea)\b[^>]*>", html) if " disabled" not in c
            and 'class="itip"' not in c and not any(f'data-ai="{x}"' in c for x in still)]
    assert not live, live
    assert html.count(SAYS) == 1


def test_off_over_the_link_shows_the_turn_on_but_not_as_working():
    h = _render("aiCard()", _data(state="off", now=None), full="false")
    assert 'data-ai="turnon"' in h
    _off(h, "how")
    assert SAYS not in _render("aiCard()", _data(state="off", now=None))


def test_over_the_link_the_card_can_be_read_and_nothing_started():
    """Pause, resume and "Run now" are "never" in remote.POST_RIGHTS, at every level; the settings can be read."""
    h = _render("aiCard()", _data(recent=[_idea(), _idea(id="id-40", number=40, name="an older idea")]), full="false")
    head = h[:h.index('class="ai-body"')]
    assert 'data-ai="pause"' in head and 'data-ai="run"' in head
    _off(head, "how", "settings")
    assert "Recent ideas" in h and 'data-ai="list"' in h       # looking still works
    assert SAYS not in _render("aiCard()", _data())


def test_running_shows_the_four_steps_and_the_idea_line():
    nw = {"id": "n", "number": 42, "step": "testing", "asset": "crypto", "name": "ACME trend",
          "market": "BTCUSDT", "text": "trade pullbacks in an uptrend", "started_at": 0, "eta_s": 180}
    h = _render("aiCard()", _data(now=nw))
    assert "ACME trend" in h and "BTCUSDT" in h
    assert h.count("ai-step ") == 4 and "ai-spin" in h            # four steps, the current one spins
    assert "How it works" in h                                    # also offered while running
    assert "trade pullbacks in an uptrend" in h


def test_the_between_view_shows_countdown_tally_today_and_recent():
    # the last idea already has its own box above, so the recent list starts at the one before
    h = _render("aiCard()", _data(recent=[_idea(), _idea(id="id-40", number=40, name="an older idea")]))
    assert 'id="ai-countdown"' in h and "data-ai-next=" in h
    assert "5 of 42" in h                                         # tally passed of tried
    assert "ai-sq pass" in h and "ai-sq fail" in h               # today squares
    assert "can pass by" in h and "luck." in h                   # the luck note
    # the last word and the info icon stay on one line (a nowrap wrapper)
    assert '<span class="ai-nowrap">luck.' in h
    # the luck line no longer carries a second inline info icon; the only info SVG in the between view
    # is the one on the "How it works" button (the hover uses the shared info() button)
    assert h.count("M12 11v5M12 8h.01") == 1
    assert 'data-ai="list"' in h and "See all 40" in h           # tally.listed, not tried
    assert "an older idea" in h                                   # the list starts at the one before the box


def test_the_recent_list_drops_the_idea_already_shown_in_the_box():
    # when the last idea (the box) is also the first recent row, the list does not repeat it
    h = _render("aiCard()", _data(recent=[_idea()], last=_idea()))
    assert "No earlier ideas yet" in h                            # only the duplicate was there, so nothing is left
    assert "ai-lrow" not in h                                     # no repeated row for the idea already in the box


def test_the_state_word_is_on_while_waiting_not_the_last_result():
    # while on and waiting, the header word is the state ("On"), never the last run's
    # "Passed"/"Did not pass". The last result shows in the strip below instead.
    h = _render("aiCard()", _data(state="waiting", last=_idea(result="fail")))
    assert 'ai-state up">On<' in h                               # the state word is On
    # the header itself (before the body) carries no result word
    head = h.split('data-ai="how"')[0]
    assert "Passed" not in head and "Did not pass" not in head


def test_a_pass_strip_shows_figures_and_the_name_is_escaped():
    h = _render("aiCard()", _data())
    assert "Passed" in h and "ZEPH breakout &lt;x&gt;" in h       # AI-written name is escaped
    assert "+34%" in h and "11%" in h and "120" in h              # return, worst drop, trades
    assert "On paper now" in h


def test_the_settings_form_has_two_columns_pass_bar_and_paper_switch():
    h = _render("aiSettingsModal()", _data(),
                mode='"settings"', started="true",
                form=json.dumps({"every_hours": 2, "markets": ["crypto"], "max_per_day": 8, "model": "", "to_paper": True,
                                 "bar": {}}))
    assert "How often" in h and "Daily limit" in h and "Markets" in h
    assert 'data-ai-set="every_hours"' in h and 'data-ai-val="2"' in h
    # the model is the shared picker (modelpick.js), filtered to the program, not a hardcoded
    # list or a fixed select. Its list loads when the picker opens, so no model name is baked in here.
    assert 'data-ai-modelfld' in h and 'data-mp-open="ai-model"' in h
    assert "Only the models Auto ideas' own program can run" in h
    assert "ai-model-list" not in h and "<select" not in h
    assert "claude-opus-5-6" not in h                             # nothing hardcoded
    # the pass bar shows the five numbers as editable fields, with BAR's values in them
    assert 'data-ai-bar="trades_min"' in h and 'value="80"' in h
    assert 'data-ai-bar="sharpe_min"' in h and 'data-ai-bar="oos_min"' in h
    assert 'data-ai="start"' in h and "Start" in h                # a fresh turn-on uses Start
    assert "data-ai-paper" in h                                   # the paper switch


def test_settings_open_in_a_window_with_a_footer_and_a_close():
    # the form is a window (d3-modalbox) with Save/Cancel/Turn off in a footer, plus a close X
    h = _render("aiSettingsModal()", _data(), started="false",
                form=json.dumps({"every_hours": 2, "markets": ["crypto"], "max_per_day": 8, "model": "",
                                 "to_paper": True, "bar": {}}))
    assert "d3-modalbox" in h and "ai-modalfoot" in h
    assert 'data-ai="save"' in h and 'data-ai="cancel"' in h and 'data-ai="turnoff"' in h
    assert 'data-ai="close"' in h


def test_closing_settings_with_unsaved_edits_asks_in_the_window():
    # the Discard/Keep editing confirm is shown inside the window, not a browser dialog
    h = _render("(AI.overlay = {kind: 'settings', confirmClose: true}, aiSettingsModal())", _data(), started="false",
                form=json.dumps({"every_hours": 4, "markets": ["crypto"], "max_per_day": 8, "model": "",
                                 "to_paper": True, "bar": {}}))
    assert "Discard changes?" in h
    assert 'data-ai="discard">Discard' in h and 'data-ai="keepedit">Keep editing' in h


def test_run_one_now_opens_a_confirmation_window():
    # a window says what will happen and how much of today's limit is used, then Run it / Cancel
    h = _render("aiRunModal()", _data())
    assert "Run one idea now" in h and "ai-runrows" in h
    # calm name/value rows, no bullets
    assert "Market" in h and "Takes" in h and "Today" in h
    assert "2 of 8 used" in h and "your own AI plan" in h
    assert 'data-ai="runok"' in h and "Run it" in h and "Cancel" in h
    # while one is running, no run is offered
    h2 = _render("aiRunModal()", _data(now={"number": 3, "step": "test"}))
    assert 'data-ai="runok"' not in h2 and "being tested right now" in h2
    # at the daily limit, no run is offered
    h3 = _render("aiRunModal()", _data(state="cap", today_left=0))
    assert 'data-ai="runok"' not in h3 and "limit is reached" in h3


def test_the_settings_form_is_read_only_on_a_view_link():
    h = _render("aiSettingsModal()", _data(),
                mode='"settings"',
                form=json.dumps({"every_hours": 2, "markets": ["crypto"], "max_per_day": 8, "model": "", "to_paper": True}),
                full="false")
    assert 'data-ai="start"' not in h and 'data-ai="save"' not in h and 'data-ai="turnoff"' not in h
    _off(h, "close", "cancel", "morefold")
    assert 'data-ai-paper checked' in h and 'data-ai-bar="trades_min"' in h      # what is set can be read


def test_how_it_works_modal_has_the_steps_and_notes_from_the_contract():
    how = {"steps": [{"title": "You turn it on", "says": "Pick how often."},
                     {"title": "Never live without you", "says": "It cannot trade."}],
           "notes": ["It uses your own AI plan.", "The more ideas you try, the more can pass by luck."]}
    h = _render(f"aiHowModal({json.dumps(how)})")
    assert "How Auto ideas works" in h
    assert "You turn it on" in h and "Never live without you" in h
    assert "by luck" in h
    assert 'role="dialog"' in h and 'aria-modal="true"' in h and 'data-ai="close"' in h


def test_the_tile_line_shows_only_while_a_run_is_on():
    nw = {"id": "n", "number": 42, "step": "idea", "asset": "crypto", "name": "", "market": "", "text": "", "eta_s": 0}
    assert "testing" in _render("aiTileLine()", _data(now=nw))
    assert _render("aiTileLine()", _data(state="off", now=None)).strip() == ""


def test_the_detail_window_lists_every_measure_with_met_or_no():
    h = _render("aiOverlayNode() && document.getElementById('ai-overlay-host').innerHTML || aiHowModal()",
                _data())
    # build the detail directly instead, so we assert its own markup
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)",
                _data())
    assert "Return" in h and "Worst drop" in h and "Trades" in h
    assert "Met" in h


def test_the_detail_window_shows_why_confirm_and_the_paper_note():
    # the idea window also carries why your agent tried it, what it confirmed, and the paper note
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)",
                _data())
    assert "momentum tends to hold in strong crypto trends" in h   # why
    assert "On the last 400 candles of phoenix: +1.4% in 3 trades" in h  # confirm
    assert "started on paper by itself" in h                       # paper note
    assert "runs locked away from your files and keys" in h        # the locked-code line


def test_the_list_window_counts_ideas_from_before_the_list_began():
    # one line from tally.before, shown in the list window
    h = _render("(AI.overlay = {kind: 'list'}, AI.list = {ideas: AI.data.recent, more: false, busy: false}, "
                "aiOverlayNode(), el.innerHTML)", _data())
    assert "2 earlier ideas were counted before this list began" in h


def test_the_auto_code_notice_shows_the_sentence_and_a_read_the_code_button():
    # the notice shows auto_code.says; when there are versions it also carries a "Read the code"
    # button that opens the code window. The page never posts "read" itself.
    unread = {"says": "Written by Auto ideas. Nobody has read its code. It runs locked away from your files and keys.",
              "read": False, "code": "ab12",
              "versions": [{"version": "v2", "where": ["paper"], "code": "ab12", "read": False, "runs": True}]}
    h = _render('aiCodeNotice("zeph", ' + json.dumps(unread) + ')', _data())
    assert "Nobody has read its code" in h
    assert 'data-ai="code"' in h and 'data-ai-strat="zeph"' in h and "Read the code" in h
    assert 'data-ai="read"' not in h and "I have read the code" not in h
    # with no versions (nothing in use), there is no button
    h2 = _render('aiCodeNotice("zeph", ' + json.dumps({"says": unread["says"], "read": False}) + ')', _data())
    assert "Read the code" not in h2


def test_the_code_window_shows_the_code_tabs_rules_and_the_read_button():
    o = {"kind": "code", "strat": "zeph", "ver": 0,
         "extra": {"desc": "Buy strength, step aside on a stall.", "why": "Momentum tends to hold."},
         "text": "def generate(candles):\n    return None\n", "cread": False, "cerr": None, "cmsg": None, "cbusy": False,
         "ac": {"versions": [{"version": "v2", "where": ["paper"], "code": "ab12", "read": False},
                             {"version": "v1", "where": ["BTCUSDT live"], "code": "cd34", "read": True}]}}
    h = _render("aiCodeModal(" + json.dumps(o) + ")", _data())
    assert "def generate(candles)" in h and "ai-codepre" in h        # the code, in a mono block
    assert "Buy strength, step aside on a stall." in h               # its rules in plain words
    assert "Why your agent tried it." in h
    assert 'data-ai="cver"' in h and "paper" in h and "BTCUSDT live" in h   # version tabs with where
    assert 'data-ai="codeok"' in h and "I have read this code" in h
    # over the link the code can be read, but only this computer can say it was
    h2 = _render("aiCodeModal(" + json.dumps(o) + ")", _data(), full="false")
    assert "def generate(candles)" in h2 and f"To say you have read it: {SAYS}" in h2
    _off(h2, "close", "cver")
    assert SAYS not in h
    # once the version is read, the button is a note, not a control
    o2 = dict(o); o2["cread"] = True
    h3 = _render("aiCodeModal(" + json.dumps(o2) + ")", _data())
    assert 'data-ai="codeok"' not in h3 and "You have read this version." in h3


def test_a_fail_card_leads_with_the_one_plain_reason():
    h = _render("aiCard()", _data(last=_idea(result="fail"), recent=[_idea(result="fail")]))
    assert "Did not pass" in h and "It did not clear the worst-drop limit" in h


# ── guards: Describe keeps every part ──
def test_describe_keeps_every_part_in_the_same_order():
    """Nothing that Describe had is taken away or moved: Auto ideas is one card between the intro and the
    two ways in."""
    src = (STATIC / "desk-v3.js").read_text()
    m = re.search(r"function describeStage\(\)\{.*?\n\}", src, re.S)
    assert m, "describeStage not found"
    body = m.group(0)
    order = ["describeGoalHead()", "ds-intro", "aiCard()", "describeWays()", "${extras}"]
    idx = [body.index(tok) for tok in order]
    assert idx == sorted(idx), f"Describe parts out of order: {order}"
    for part in ("From your goal to a first strategy", "This is where the path starts", "What happens next", "I have an idea",
                 "Let your agent find ideas for this goal", "Example prompts", "copy one and tweak it", "Ideas to start from",
                 "See the whole library"):
        assert part in src, part


def test_the_tile_line_is_hooked_only_on_the_describe_tile():
    src = (STATIC / "desk-v3.js").read_text()
    assert 't.k === "idea" ? aiTileLine() : ""' in src


def test_opening_a_window_creates_the_body_level_host_the_first_time():
    """Regression: the first open must build the #ai-overlay-host (it did not, so no window showed).
    A tiny DOM where getElementById returns null until the host is appended."""
    js = f"""
const store = {{}};
function node(){{ return {{innerHTML: "", _kids: [], style: {{}}, setAttribute(){{}}, focus(){{}},
  querySelector: () => null, appendChild(c){{ this._kids.push(c); if (c.id) store[c.id] = c; }} }}; }}
const document = {{ getElementById: id => store[id] || null, createElement: () => node(),
  body: node(), querySelector: () => null, addEventListener: () => {{}}, activeElement: null, hidden: false }};
{_module("util")}
const getJSON = async () => ({{}}), post = async () => ({{}}), render = () => {{}};
const loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = () => "", now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
AI.data = {json.dumps(_data())};
AI.overlay = {{kind: "how"}};
aiPaintOverlay();
const host = document.getElementById("ai-overlay-host");
process.stdout.write(host ? host.innerHTML : "NO_HOST");
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "How Auto ideas works" in r.stdout and r.stdout != "NO_HOST"


def test_live_listens_for_the_auto_ideas_event():
    src = (STATIC / "live.js").read_text()
    assert 'es.addEventListener("auto_ideas", J(aiOnEvent))' in src
    assert 'import {aiOnEvent} from "./autoideas.js"' in src


def test_the_read_button_confirms_only_the_code_that_is_on_screen():
    """Two versions, a slow answer for the first one, and the person switches in between: the late
    answer is dropped, and what is posted is the hash of the text shown."""
    js = f"""
const el = {{innerHTML: "", querySelector: () => null, focus: () => {{}}, dataset: {{}}}};
const document = {{querySelector: () => el, getElementById: () => el, createElement: () => el,
  addEventListener: () => {{}}, body: {{appendChild: () => {{}}}}, activeElement: null, hidden: false}};
{_module("util")}
const waiting = {{}}, posted = [];
const getJSON = url => new Promise(ok => {{ waiting[url.split("code=")[1]] = ok; }});
const post = async (u, b) => {{ posted.push(b.code); }}, render = () => {{}};
const loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = () => "", now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
const o = AI.overlay = {{kind: "code", strat: "sample-trend", ver: 0, extra: {{}},
  ac: {{versions: [{{version: "v1", code: "aaa", where: []}}, {{version: "v2", code: "bbb", where: []}}]}}}};
const out = {{}};
const first = aiFetchCode();
o.ver = 1; const second = aiFetchCode();
await aiReadThisCode(); out.before = [...posted];          // nothing on screen yet: nothing to confirm
waiting.bbb({{text: "two", read: false}}); await second;
waiting.aaa({{text: "one", read: true}}); await first;     // the late one
out.text = o.text; out.read = o.cread;
aiReadThisCode(); await Promise.resolve(); out.posted = posted;
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"before": [], "text": "two", "read": False, "posted": ["bbb"]}


def _window(clicks, post="async () => ({})"):
    """The settings window with a tiny page around it: the module's own click handlers run, and what is
    returned is the window as it is painted after them."""
    js = f"""
const handlers = [], host = {{id: "ai-overlay-host", innerHTML: "", querySelector: () => null, contains: () => false}};
const document = {{ getElementById: id => id === "ai-overlay-host" ? host : null, createElement: () => host, body: {{appendChild(){{}}}},
  querySelector: () => null, addEventListener: (ev, fn) => {{ if (ev === "click") handlers.push(fn); }}, activeElement: null, hidden: false }};
{_module("util")}
const getJSON = async () => ({{}}), post = {post}, render = () => {{}};
const loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = () => "", now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
AI.data = {json.dumps(_data())};
const click = async d => {{
  const attr = Object.keys(d).map(k => "[data-" + k.replace(/[A-Z]/g, c => "-" + c.toLowerCase()) + "]");
  const t = {{dataset: d, closest: q => q.includes("#ai-overlay-host") || attr.includes(q) ? t : null}};
  handlers.slice(-2).forEach(h => h({{target: t}}));
  await new Promise(r => setTimeout(r, 5));
}};
(async () => {{ for (const c of {json.dumps(clicks)}) await click(c); console.log(JSON.stringify(host.innerHTML)); }})();
"""
    out = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_choice_shows_in_the_open_window_at_once():
    """The window is painted outside the page's own repaint, so each choice has to paint it."""
    h = _window([{"ai": "settings"}, {"aiSet": "every_hours", "aiVal": "8"}, {"aiMkt": "stocks"}])
    assert re.search(r'ai-segb on" data-ai-set="every_hours" data-ai-val="8"', h) and "up to 3 ideas a day" in h
    assert re.search(r'ai-segb on" data-ai-mkt="stocks"', h)


def test_a_save_that_is_refused_says_why_in_the_window():
    h = _window([{"ai": "settings"}, {"ai": "save"}], post='async () => { throw new Error("trades_min 10 is looser than your own pass rule (80)"); }')
    assert "looser than your own pass rule" in h and ">Save</button>" in h and "Saving" not in h


def test_what_is_picked_is_sent_as_names_and_shown_in_words():
    """The server takes a list of ids. A picked block was once sent as an object, and every save was refused."""
    pick = [{"ai": "settings"}, {"aiWho": "mine"}, {"aiPickadd": "reasons", "aiId": "calm-pays", "aiNm": "Calm rises are held, wild ones are sold"},
            {"aiFam": "trend"}, {"aiMine": "hold", "aiVal": "days"}]
    h = _window(pick)
    assert "Calm rises are held, wild ones are sold" in h and "1 chosen" in h and 'data-ai-mineremove="reasons" data-ai-id="calm-pays"' in h
    sent = _window([*pick, {"ai": "save"}], post='async (path, body) => { throw new Error(JSON.stringify(body.mine)); }')
    mine = json.loads(re.search(r'role="status">(\{.*?\})</p>', sent).group(1).replace("&quot;", '"'))
    from dashboard import auto_ideas
    assert auto_ideas._clean_mine(mine) == {**auto_ideas.MINE, "families": ["trend"], "reasons": ["calm-pays"], "hold": "days"}
    assert "Calm pays" in _window([{"ai": "settings"}, {"aiWho": "mine"}, {"aiPickadd": "reasons", "aiId": "calm-pays", "aiNm": ""}])


def test_what_it_costs_is_said_before_it_is_on():
    h = _window([{"ai": "turnon"}])
    assert "your own AI plan" in h and "up to 8 ideas a day" in h and ">Start</button>" in h


def test_the_page_says_that_most_fail_and_some_pass_by_luck():
    from dashboard import auto_ideas
    src = (STATIC / "autoideas.js").read_text()
    assert src.count("Most ideas fail. The more you try, the more can pass by") == 2
    assert "Most ideas fail. The more you try, the more can pass by luck." in auto_ideas.HOW["notes"]


# ── goal, picking, one idea and what was learned: fixtures in the shapes the server serves ──
GOAL = {"connection": "demo-exchange", "account": "acct1", "label": "demo-exchange", "make_usd": 500,
        "lose_usd": 100, "made_usd": 0, "left_to_make": 500, "left_to_lose": 100, "risk_usd": 5, "max_open": 2,
        "says": "Make $500 before losing $100"}
ACCOUNTS = [{"connection": "demo-exchange", "label": "demo-exchange"}, {"connection": "acct2", "label": "Account 2"}]
COUNTS = {"tested": 48, "candidates": 3, "trial": 1, "proven": 1, "parked": 2}
PARTS = {"library": 1658, "strategies": 7, "screener": 40, "events": True, "tests": 212,
         "paper": 14, "live": 12, "whatif": 5, "lessons": 38}


def _form2(**over):
    f = {"every_hours": 2, "markets": ["crypto"], "max_per_day": 8, "model": "", "to_paper": True, "bar": {},
         "who": "agent", "account": None, "mix": "mix", "blocks_max": 2, "side": "both", "test_markets": 6,
         "mine": {"families": [], "reasons": [], "tools": [], "data": [], "markets": [], "hold": "hours", "text": ""},
         "learn_from": {"goal": True, "library": True, "strategies": True, "screener": True, "events": False,
                        "backtests": True, "paper": True, "live": True, "whatif": True, "lessons": True}}
    f.update(over)
    return f


def test_settings_shows_the_goal_line_from_the_account_and_a_change_button():
    h = _render("aiSettingsModal()", _data(goal=GOAL, accounts=ACCOUNTS),
                mode='"settings"', form=json.dumps(_form2()))
    assert "Goal from your settings" in h
    assert "Make <b>$500</b> before losing <b>$100</b>" in h
    assert 'data-ai="goal"' in h and "Change" in h
    assert "demo-exchange" in h and "Account 2" in h          # the account mini-seg
    # the loss is never typed in this window; it comes from the account limits (goal window shows it)
    assert 'data-ai-acct="acct2"' in h


def test_settings_offers_the_three_ways_to_pick():
    h = _render("aiSettingsModal()", _data(goal=GOAL), mode='"settings"', form=json.dumps(_form2()))
    assert "Who picks the idea?" in h
    assert 'data-ai-who="agent"' in h and "My agent chooses" in h and "Default" in h
    assert 'data-ai-who="random"' in h and "Surprise me" in h
    assert 'data-ai-who="mine"' in h and "I choose" in h
    # agent is the default selection
    assert 'ai2-who sel" data-ai-who="agent"' in h


def test_i_choose_opens_the_pickers_with_the_ten_families():
    h = _render("aiSettingsModal()", _data(goal=GOAL), mode='"settings"',
                form=json.dumps(_form2(who="mine", mine={"families": ["trend", "breakout"], "reasons": [],
                                       "tools": [], "data": [], "markets": ["crypto"], "hold": "hours", "text": ""})))
    assert "Kinds of idea" in h and "2 of 10 chosen" in h
    # the kinds are the real families in plain words, not the mockup's doubles
    for label in ["Trend", "Momentum", "Breakout", "Pullback", "Mean reversion", "Volume", "Volatility",
                  "Seasonal", "Funding and positioning", "Other"]:
        assert f">{label}</button>" in h
    assert 'data-ai-fam="trend"' in h and 'ai-segb on" data-ai-fam="trend"' in h
    # selected-first chips plus a search for the rest
    assert 'data-ai-pick="reason"' in h and "Search reasons" in h
    assert 'data-ai-pick="tool"' in h and 'data-ai-pick="data"' in h
    assert "Describe it in your own words" in h


def test_i_choose_is_hidden_until_the_person_chooses_it():
    h = _render("aiSettingsModal()", _data(goal=GOAL), mode='"settings"', form=json.dumps(_form2(who="agent")))
    assert "Kinds of idea" not in h and 'data-ai-pick="reason"' not in h


def test_more_control_has_the_six_settings_the_learn_table_and_the_pass_bar():
    h = _render("aiSettingsModal()", _data(goal=GOAL), mode='"settings"', form=json.dumps(_form2()))
    assert "More control" in h and 'data-ai="morefold"' in h
    assert 'data-ai-set="mix"' in h and 'data-ai-set="blocks_max"' in h
    assert 'data-ai-set="side"' in h and 'data-ai-set="test_markets"' in h
    assert "Markets to consider" in h and 'data-ai-mkt="crypto"' in h
    # one switch per learn-from source; goal is always on and locked
    assert "What each idea may learn from" in h
    assert 'data-ai-learn="lessons"' in h and 'data-ai-learn="whatif"' in h and 'data-ai-learn="events"' in h
    assert 'data-ai-learn="goal"' in h and "always on" in h and "ai2-tgl on lock" in h
    # events default off, lessons on
    assert 'ai2-tgl" data-ai-learn="events"' in h
    assert 'ai2-tgl on" data-ai-learn="lessons"' in h
    # the pass bar is still here, nothing from today vanished
    assert 'data-ai-bar="trades_min"' in h and 'data-ai-modelfld' in h


def test_choosing_i_choose_shows_the_pickers_at_once():
    h = _window([{"ai": "settings"}, {"aiWho": "mine"}])
    assert "Kinds of idea" in h and 'data-ai-who="mine"' in h


def test_how_it_works_has_the_teach_cards_and_the_lessons_loop():
    h = _render("aiHowModal(null)", _data(goal=GOAL, parts=PARTS))
    assert "What each part teaches your next idea" in h
    assert "Library and Data" in h and "1,658" in h
    assert "Open strategies" in h and "Backtests and sceptic check" in h and "212" in h
    assert ">Events<" in h and "event dates <b>known</b>" in h
    assert "What if" in h and "Live trades" in h
    # the loop into Lessons, with the count and a way through to What I have learned
    assert "Lessons" in h and "38 lessons" in h
    assert 'data-ai="learned"' in h and "What I have learned" in h
    # the steps are still on the left
    assert "The steps" in h and "You turn it on" in h


def test_library_card_counts_tools_ready_and_reasons_when_the_server_sends_them():
    # when the server sends parts.buildable, the card shows the tools ready and the reasons
    parts = {**PARTS, "buildable": {"tools": 743, "reasons": 26, "exits": 9, "states": 12, "data": 5}}
    h = _render("aiHowModal(null)", _data(goal=GOAL, parts=parts))
    assert "743</b> tools ready" in h and "26</b> reasons" in h


def test_how_it_works_stays_calm_when_the_counts_are_missing():
    # before anything was counted: the cards show, the count lines do not
    h = _render("aiHowModal(null)", _data())
    assert "Library and Data" in h and "What each part teaches" in h
    assert "tools on offer" not in h and "tests run" not in h


def _idea2(**over):
    idea = _idea()
    idea.update({
        "why_direction": "ZEPH tends to pin near a round price in the hours before each funding reset.",
        "markets_tested": 6, "state": "trial",
        "cards": [{"kind": "reason", "name": "Funding reset pressure", "why": "Holders closing before they pay funding."},
                  {"kind": "state", "name": "Calm range", "why": "Only taken when the range is tight."},
                  {"kind": "tool", "name": "ATR band", "why": "Marks the edge of the recent range."}],
        "checks": [{"text": "Moves differently from what runs: 22% alike.", "ok": True},
                   {"text": "Simple: 3 conditions, 4 numbers.", "ok": True}],
        "judged": {"info": ["Could be luck: 1 in 12.", "The 6 markets count as 2 truly separate ones."],
                   "measures": [
                       {"key": "avg_r", "label": "Made for each $1 risked, after costs", "got": 0.46,
                        "shown": "+$0.46", "needed": "above $0", "ok": True, "unit": "R"},
                       {"key": "trades", "label": "Separate trades", "got": 2, "shown": "2", "needed": "4 or more", "ok": False, "unit": ""},
                   ],
                   "goal": {"no_edge": 0.37, "now": 0.38, "with_idea": 0.44,
                            "says": "Chance of making $500 before losing $100, in time order."}},
        "sealed": "held", "sealed_r": 0.43,
        "trial": {"state": "trial", "trades": 6, "need": 30, "says": "On trial on paper"},
        "learned": "Cost fact. Range fades on crypto 4h usually fail on costs. This one is not the weak point.",
    })
    idea.update(over)
    return idea


def test_the_one_idea_window_shows_blocks_checks_odds_trial_and_memory():
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)",
                _data(goal=GOAL, last=_idea2()))
    assert "On trial" in h                                            # the state pill
    # "Why your agent tried it" is the agent's own sentence (idea.why), not the direction rationale
    assert "Why your agent tried it.</b> momentum tends to hold in strong crypto trends" in h
    # the direction rationale is folded under "How this kind was picked", always readable in full
    assert "How this kind was picked" in h and "ZEPH tends to pin" in h
    assert "Building blocks it used, and why" in h
    assert "Funding reset pressure" in h and "ATR band" in h and "Calm range" in h
    assert "Reason" in h and "Tool" in h and "State" in h             # the block tags
    assert "Checks before the test" in h and "22% alike" in h
    # the new measures come first, each "got" as money for each $1 risked
    assert "The test, with your costs" in h and "+$0.46" in h and "Met" in h
    # the sealed part is its own clear row
    assert "Newest six months, never seen before" in h and "+$0.43 for each $1 risked" in h
    # the older percent figures are kept, folded under "More numbers"
    assert "More numbers" in h and "Return" in h
    assert "Could be luck: 1 in 12." in h                             # judged.info notes
    assert "Does it bring the goal closer?" in h
    assert "37%" in h and "38%" in h and "44%" in h                   # the three odds
    assert "ai2-oddsc hi" in h                                        # the last one highlighted
    assert "On trial on paper" in h and "6 of 30 trades" in h         # the trial bar
    assert "What it added to memory" in h and "Range fades on crypto 4h usually fail on costs" in h


def test_the_unseen_months_are_shown_as_the_engine_stores_them():
    """The engine keeps its word in judged.sealed and the numbers in sealed; the row says so once, never "Not opened"."""
    row = {"key": "sealed", "label": "Newest six months, unseen until now", "got": 0.41, "shown": "+$0.41", "needed": "above $0", "ok": True, "unit": "R"}
    show = "(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)"
    for word, r, says in (("held", 0.41, "+$0.41 for each $1 risked"), ("failed", -0.08, "Did not hold up, -$0.08 for each $1 risked"),
                          ("too_few", 0.1, "Too few trades to tell")):
        i = _idea2(sealed={"avg_r": r, "state": "candidate"}, sealed_r=None)
        i["judged"] = {**i["judged"], "sealed": word, "measures": [*i["judged"]["measures"], row]}
        h = _render(show, _data(goal=GOAL, last=i))
        assert says in h.replace("\u2212", "-") and "Not opened" not in h and "unseen until now" not in h
    assert "Not opened" in _render(show, _data(goal=GOAL, last=_idea2(sealed=None, sealed_r=None)))


def test_the_one_idea_window_still_opens_for_an_older_idea_without_the_new_fields():
    # an idea with only the old measures (no judged) still opens: those figures are folded under "More numbers"
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)", _data())
    assert "More numbers" in h and "Return" in h and "Met" in h
    assert "Building blocks it used" not in h
    # with no goal amount, the section invites one instead of ever showing n/a
    assert "Does it bring the goal closer?" in h and "Set an amount to make" in h
    assert "n/a" not in h


LEARNED = {
    "lessons": [
        {"id": "l1", "text": "Range fades on crypto 4h do best when the range is calm.", "state": "holds",
         "proof": "31 trades on paper and live, $0.10 for each $1 risked.", "by": "app"},
        {"id": "l2", "text": "Breakouts on stocks 1d fail more the day before earnings.", "state": "hint",
         "proof": "8 trades so far. Not sure yet.", "by": "app"},
        {"id": "l3", "text": "Momentum on commodities may need a wider stop.", "state": "early",
         "proof": "3 trades. Too early to tell.", "by": "app"},
        {"id": "l4", "text": "Funding fades worked well once. They stopped once costs doubled.", "state": "over",
         "proof": "Was a hint. Newer trades disagree.", "by": "app"},
    ],
    "parked": [{"name": "squeeze-break on NODE", "change": "Needs 2 years of history. NODE has 11 months.",
                "whatif_href": "#whatif"}],
    "progress": [
        {"label": "Avoidable failures", "value": "6 in 30 now", "note": "14 in 30 last month."},
        {"label": "Paper against its own test", "value": None, "early": True, "note": "14 paper tracks."},
        {"label": "Chance of the goal, month by month", "value": "38% to 44%", "note": "Over the last 2 months."},
    ],
}


def test_what_i_have_learned_shows_lessons_parked_and_the_three_measures():
    h = _render("(AI.learned = " + json.dumps(LEARNED) + ", aiLearnedModal())", _data())
    assert "What I have learned" in h
    assert "Holds up" in h and "Hint" in h and "Too early" in h and "No longer true" in h
    assert "Range fades on crypto 4h do best when the range is calm." in h
    assert "31 trades on paper and live" in h
    # each lesson can be edited, muted or deleted
    assert 'data-ai="lesson"' in h and 'data-ai-lact="edit"' in h and 'data-ai-lact="mute"' in h and 'data-ai-lact="delete"' in h
    assert "Parked ideas" in h and "squeeze-break on NODE" in h and "See in What if" in h
    assert "Is it getting better?" in h
    assert "6 in 30 now" in h and "38% to 44%" in h and "Too early" in h


def test_what_i_have_learned_is_calm_before_the_route_exists():
    h = _render("(AI.learned = {busy: false, err: 'Not there yet. This runs on the server once it is built.'}, "
                "aiLearnedModal())", _data())
    assert "Not there yet" in h


def test_the_desk_card_says_when_nothing_fits_with_the_counts():
    nf = {"says": "Every idea that fits your goal, your size and demo-exchange has been tried or parked. "
                  "The cheapest change is to allow stocks, which adds 24 markets.", "parked": 2}
    h = _render("aiCard()", _data(goal=GOAL, counts=COUNTS, nothing_fits=nf))
    assert "Nothing fits this account now." in h
    assert "The cheapest change is to allow stocks" in h
    assert "Tested so far" in h and "48 ideas" in h
    assert "Kept" in h and "3 candidates, 1 proven on paper" in h
    assert "Waiting for a change" in h
    assert "2 are waiting in What I have learned" in h
    assert 'data-ai="learned"' in h


def test_a_dropped_idea_leads_with_its_one_main_cause():
    # the cause is a short label from the fixed set, then the full reason sentence;
    # the header reads the contract state word, and "On paper" never shows on a dropped idea
    idea = _idea2(state="dropped", result="fail", cause="duplicate",
                  reason="It makes the same bet as atr-breakout, 71% alike.")
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)",
                _data(last=idea))
    assert "Tested and dropped" in h                        # contract state word in the header pill
    assert "ai-dcause" in h                                 # the called-out cause block
    assert "Same as another." in h                          # the cause as a short label, never the raw code
    assert "duplicate" not in h                             # the raw code is never shown
    assert "It makes the same bet as atr-breakout, 71% alike." in h   # the full reason sentence
    assert 'ai-ipaper">On paper' not in h                   # not on a dropped idea


def test_the_settings_goal_line_without_an_amount_is_one_short_line():
    # no amount set -> one short line (the loss limit, in plain words) and "Set an amount";
    # the long sentence only in the hover, never spelled out on the line
    goal = {"connection": "demo-exchange", "label": "demo-exchange", "lose_usd": 1000,
            "says": "Grow the account as much as you can; it can lose $1,000 before it stops."}
    h = _render("(AI.overlay = {kind: 'settings'}, aiOverlayNode(), el.innerHTML)", _data(goal=goal))
    assert "No amount set. Goal: grow" in h and "$1,000" in h
    assert ">Set an amount<" in h
    assert "Grow the account as much as you can" in h             # the long sentence is only in the title hover
    assert "Grow the account as much as you can; it can lose $1,000 before it stops.</span>" not in h


def test_an_idea_that_made_nothing_is_not_told_to_set_an_amount_that_is_set():
    dropped = json.dumps(_idea(judged={"cause": "no_edge", "goal": None, "measures": [], "info": []}))
    h = _render(f"aiDetailModal({dropped})", _data(goal=GOAL))
    assert "It made nothing after costs" in h and "Set an amount to make" not in h
    assert "Set an amount to make" in _render(f"aiDetailModal({dropped})", _data())


def test_the_settings_goal_line_with_an_amount_reads_make_before_losing():
    # with an amount, the line reads the target and the room, and the button says "Change"
    goal = {"connection": "demo-exchange", "label": "demo-exchange", "make_usd": 500, "lose_usd": 100}
    h = _render("(AI.overlay = {kind: 'settings'}, aiOverlayNode(), el.innerHTML)", _data(goal=goal))
    assert "Make <b>$500</b> before losing <b>$100</b>" in h
    assert ">Change<" in h


def test_a_check_shows_its_label_and_says_together():
    idea = _idea2(checks=[{"key": "indep", "label": "Moves differently from what runs",
                           "ok": True, "says": "22% alike."}])
    h = _render("(AI.overlay = {kind: 'detail', idea: AI.data.last}, aiOverlayNode(), el.innerHTML)",
                _data(last=idea))
    assert "Moves differently from what runs: 22% alike." in h


def test_the_recent_list_shows_the_state_word_and_cause():
    # the list reads the contract state word and the cause as a short label
    idea = _idea2(id="id-99", number=99, state="dropped", result="fail", cause="duplicate")
    h = _render("aiCard()", _data(recent=[idea]))
    assert "Tested and dropped" in h and "Same as another" in h


def test_the_desk_box_of_a_dropped_idea_shows_the_label_then_the_reason():
    # the box on the Desk carries the cause label and then the full reason sentence
    idea = _idea(result="fail", id="id-81", state="dropped", cause="costs",
                 reason="Costs ate it: it makes nothing after fees.")
    h = _render("aiCard()", _data(last=idea, recent=[_idea(id="id-82")]))
    assert "Costs too high. Costs ate it: it makes nothing after fees." in h


def test_a_passed_idea_waiting_for_paper_shows_its_place_in_line():
    # engine: at most three trials at once, so a passed idea can wait; show its place, note in the hover
    note = "It passed and waits for its paper trial, number 2 in line. At most 3 ideas are on paper at once."
    waiting = _idea(result="pass", id="id-77", number=77, name="zeph-wait", waits=2, paper_note=note)
    h = _render("aiCard()", _data(recent=[waiting], last=_idea(id="id-78")))
    assert "Waiting for paper, number 2" in h
    assert note in h                                          # the note is in the row hover (title)


def test_nothing_fits_surfaces_the_cheapest_change():
    nf = {"says": "Every idea that fits your goal, your size and demo-exchange has been tried or parked.",
          "change": "Allow stocks, which adds 24 markets.", "parked": 2}
    h = _render("aiCard()", _data(goal=GOAL, counts=COUNTS, nothing_fits=nf))
    assert "The cheapest change" in h
    assert "Allow stocks, which adds 24 markets." in h


def test_a_parked_idea_uses_its_title_when_the_name_is_empty():
    learned = {"lessons": [], "parked": [{"title": "gap-fill on GLID", "name": "",
                                          "change": "Smallest order above your size.", "whatif_href": "#whatif"}],
               "progress": []}
    h = _render("(AI.learned = " + json.dumps(learned) + ", aiLearnedModal())", _data())
    assert "gap-fill on GLID" in h


# ── Second build: the setting, its cost sentence, and the snapshot ──
SECOND = {"on": True, "now": None, "asked": None, "waiting": 0, "hold": None,
          "uses": "Each idea that passes is asked for once more, from its words only: one question, "
                  "or two with a repair. About 1 idea in 20 passes."}


def test_second_build_toggle_default_on_with_the_cost_sentence():
    h = _render("aiSettingsModal()", _data(goal=GOAL, second_build=SECOND),
                mode='"settings"', form=json.dumps(_form2(second_build=True)))
    assert "Check a pass with a second build" in h
    assert re.search(r"data-ai-second[^>]*checked", h)             # on by default
    assert "asked for once more" in h                              # the cost text is appended while on


def test_second_build_cost_text_is_gone_when_the_switch_is_off():
    off = _render("aiSettingsModal()", _data(goal=GOAL, second_build=SECOND),
                  mode='"settings"', form=json.dumps(_form2(second_build=False)))
    assert "Check a pass with a second build" in off               # the switch is still there
    assert not re.search(r"data-ai-second[^>]*checked", off)
    assert "asked for once more" not in off                        # no cost text while off


def test_aiSnap_includes_second_build_so_a_lone_change_can_be_saved():
    out = _render("JSON.stringify(aiSnap({second_build:true}) === aiSnap({second_build:false}))")
    assert out.strip() == "false"


def test_the_what_is_going_on_area_shows_a_running_second_build():
    sb = {"on": True, "now": {"says": "Both builds run over the same candles.", "strategy": "sample-trend"},
          "asked": None, "waiting": 0, "hold": None, "uses": SECOND["uses"]}
    h = _render("aiCard()", _data(second_build=sb))
    assert "Second build: Both builds run over the same candles." in h


# ── the idea detail shows the second-build record ──
def _detail_with_real_modules(idea):
    js = f"""
const el = {{innerHTML: "", querySelector: () => null, focus: () => {{}}, dataset: {{}}}};
const document = {{querySelector: () => el, getElementById: () => el, createElement: () => el,
  addEventListener: () => {{}}, body: {{appendChild: () => {{}}}}, activeElement: null, hidden: false}};
{_module("util")}
const S = {{view: "agents"}}, paint = () => {{}}, render = () => {{}};
const getJSON = async () => ({{}}), post = async () => ({{}});
const loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = (t, l) => (t ? '<button class="itip" data-tip="' + t + '"></button>' : ""),
  now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("secondbuild")}
{_module("autoideas")}
AI.data = {{}};
process.stdout.write((AI.overlay = {{kind: "detail", idea: {json.dumps(idea)}}}, aiOverlayNode(), el.innerHTML));
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_idea_detail_shows_the_second_build_record():
    idea = _idea()
    idea["second_build"] = {"state": "mostly", "verdict": "Mostly the same", "says": "Mostly together.",
                            "enough": True, "match_pct": 80, "chance_pct": 20, "decides": "entries",
                            "id": "sb-1", "note": "A difference does not say which one is wrong.",
                            "differences": [], "guessed": [], "left_out": ["code"]}
    h = _detail_with_real_modules(idea)
    assert "Second build" in h and "Mostly the same" in h and "80% matched" in h
    assert 'data-sb-code="sb-1"' in h                               # the read-the-code button


def test_idea_detail_without_one_shows_none():
    h = _detail_with_real_modules(_idea())
    assert "Second build" not in h and "80% matched" not in h


def test_the_result_tag_and_second_build_tag_share_one_grid_cell():
    """The list row is a five-column grid. The second-build tag must sit in the same cell as
    the result tag (ai-ltags), not as a sixth child that breaks the row."""
    row = _idea(id="id-39", number=39, name="an older idea", result="pass",
                second_build={"state": "differ"})
    h = _render("aiCard()", _data(recent=[row], last=_idea()))
    assert 'class="ai-ltags">' in h                                  # the shared cell exists
    cell = h.split('class="ai-ltags">', 1)[1].split('<span class="ai-lreason"', 1)[0]
    assert "dtag" in cell and "ai-sbtag" in cell                     # both tags live in that one cell
    assert "2nd build: differ" in cell


def test_a_hand_asked_second_build_shows_even_when_the_setting_is_off():
    """`now` and `asked` are shown whether or not the setting is on; only the waiting and
    hold lines depend on the setting being on."""
    # setting off, but one is running now (asked by hand): it still shows
    on_now = _render("aiCard()", _data(state="waiting",
                     second_build={"on": False, "now": {"says": "Building a second copy of ZEPH."}}))
    assert "Building a second copy of ZEPH." in on_now
    # setting off and only "waiting" passes: the waiting line is not shown
    off_wait = _render("aiCard()", _data(state="waiting",
                       second_build={"on": False, "now": None, "asked": False, "waiting": 3}))
    assert "waiting for a second build" not in off_wait
    # setting on: the waiting line shows
    on_wait = _render("aiCard()", _data(state="waiting",
                      second_build={"on": True, "now": None, "asked": False, "waiting": 3}))
    assert "waiting for a second build" in on_wait


def test_the_second_build_toggle_repaints_only_the_window_not_the_page():
    """Flipping the in-window second-build switch repaints the window alone (aiPaintOverlay),
    never the whole page, so scroll and focus are kept."""
    src = (STATIC / "autoideas.js").read_text()
    assert 'const sb = ev.target.closest("[data-ai-second]");' in src
    m = re.search(r"if \(sb\)\{[^}]*\}", src)
    assert m and "aiPaintOverlay()" in m.group(0), "the data-ai-second handler must call aiPaintOverlay"
    assert "render()" not in m.group(0)                              # it does not repaint the whole page


# ------------------------------------------------------------------ the first run of five, and its later offer

def _first(state="running", ids=("a", "b"), now=None, **over):
    fr = {"state": state, "wanted": 5, "done": len(ids) - bool(now), "passed": 0, "failed": len(ids) - bool(now), "unfinished": 0, "ids": list(ids),
          "now": now, "left": 0, "started_at": 1_700_000_000, "ended_at": None, "says": "", "more": None}
    return {**fr, **over}


EXAMPLE = {"name": "example-ma-cross", "market": "BTCUSDT", "state": "paper"}
FIVE = [_idea("fail", id="a", name="sample-trend", state="dropped", cause="costs"), _idea("pass", id="b", name="atr-breakout", state="trial"),
        _idea("unfinished", id="c", name="gap-go", state="unfinished")]


def test_the_first_ideas_show_how_far_the_step_and_a_stop():
    now = {"id": "b", "number": 2, "step": "testing", "asset": "crypto", "name": "atr-breakout", "market": "ZEPHUSDT", "text": "buys the break"}
    h = _render("aiCard()", _data(now=now, first_run=_first(now="b"), recent=[FIVE[0]], last=FIVE[0], example=EXAMPLE))
    assert "First ideas <b>2 of 5</b>" in h and h.count('class="ai-step ') == 4 and 'data-ai="frstop"' in h
    assert "In progress" in h and "sample-trend" in h and "After these 5" in h
    assert "Example, not a find" in h and "example-ma-cross" in h
    off = _render("aiCard()", _data(now=now, first_run=_first(now="b"), recent=[FIVE[0]], last=FIVE[0]), full="false")
    assert "First ideas" in off and "frstop" not in off and "Example, not a find" not in off


def test_the_end_says_passed_dropped_and_no_result_apart():
    fr = _first("done", ("a", "b", "c"), done=3, wanted=3, passed=1, failed=1, unfinished=1, ended_at=10 ** 11, more={"count": 5, "over_limit": 0, "asks": None})
    h = _render("aiCard()", _data(first_run=fr, recent=FIVE, last=FIVE[0]))
    assert "1 passed to paper, 1 did not, 1 had no result." in h and 'data-ai="frmore"' in h and 'data-ai="frclose"' in h
    assert "No result" in h and 'class="fr-mk none"' in h
    assert "data-fr-asks" not in h
    over = {**fr, "more": {"count": 5, "over_limit": 2, "asks": "5 more go 2 over <b>"}}
    assert 'data-fr-asks="5 more go 2 over &lt;b&gt;"' in _render("aiCard()", _data(first_run=over, recent=FIVE, last=FIVE[0]))


def test_a_stopped_one_says_why_and_goes_on_with_what_is_left():
    fr = _first("stopped", ("a", "b"), left=3, ended_at=10 ** 11, says="Your agent program is signed out: sign in to it, then start again.")
    h = _render("aiCard()", _data(first_run=fr, recent=FIVE, last=FIVE[0]))
    assert "signed out: sign in to it" in h and "Go on with 3" in h and "0 passed, 2 did not." in h


def test_an_end_state_is_gone_a_day_later():
    h = _render("aiCard()", _data(first_run=_first("done", ended_at=1_000_000), recent=FIVE, last=FIVE[0]))
    assert "First ideas" not in h and 'id="ai-countdown"' in h


def test_a_scheduled_idea_after_the_end_is_not_shown_as_one_of_the_five():
    now = {"id": "z", "number": 9, "step": "idea", "asset": "crypto"}
    h = _render("aiCard()", _data(now=now, first_run=_first("done", ended_at=10 ** 11), recent=FIVE, last=FIVE[0]))
    assert h.count('class="ai-step ') == 4 and "In progress" not in h


def test_the_later_offer_takes_the_place_of_the_small_one_and_a_refusal_is_said_there():
    offer = {"show": True, "because": "venue", "ready": True, "problem": None, "cost": "Uses your own AI plan.", "count": 5}
    h = _render("aiCard()", _data(state="off", now=None, first_offer=offer))
    assert "Find ideas for you?" in h and "You picked a venue." in h and 'data-ai="frstart"' in h and 'data-ai="turnon"' not in h
    no = _render("aiCard()", _data(state="off", now=None, first_offer={**offer, "ready": False, "problem": "Sign in <first>."}))
    assert "Sign in &lt;first&gt;." in no and re.search(r'data-ai="frstart" disabled', no)
    said = _render('(AI.msg = {text: "Not now.", bad: true}, aiCard())', _data(state="off", now=None, first_offer=offer))
    assert 'role="alert">Not now.' in said
    _off(_render("aiCard()", _data(state="off", now=None, first_offer=offer), full="false"))
    assert 'data-ai="turnon"' in _render("aiCard()", _data(state="off", now=None, first_offer={**offer, "show": False}))


def test_an_open_window_stays_when_a_choice_or_a_live_event_repaints_it():
    """A new window element plays its opening fade again, so each click flashed. The open window now stays
    and only its inside changes; an event that changes nothing in it leaves it alone."""
    js = f"""
class Win {{ constructor(h){{ this.inside = h; this.dataset = {{}}; this.className = ""; this.puts = 0; }}
  get innerHTML(){{ return this.inside; }} get childNodes(){{ return [this.inside]; }}
  replaceChildren(...n){{ this.inside = n.join(""); this.puts++; }}
  getAttribute(){{ return ""; }} setAttribute(){{}} querySelectorAll(){{ return []; }} }}
const box = () => ({{win: null, set innerHTML(h){{ this.win = h ? new Win(h) : null; }}, contains: () => false,
  querySelector(q){{ return q === ".d3-modal" ? this.win : null; }} }});
const host = box(), document = {{getElementById: id => id === "ai-overlay-host" ? host : null, createElement: box,
  querySelector: () => null, addEventListener: () => {{}}, body: {{appendChild(){{}}}}, activeElement: null, hidden: false}};
{_module("util")}
const getJSON = async () => ({{}}), post = async () => ({{}}), render = () => {{}}, loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = () => "", now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
AI.data = {json.dumps(_data())}; AI.form = aiFormFrom(AI.data.settings); AI.orig = aiSnap(AI.form);
AI.overlay = {{kind: "settings"}}; aiPaintOverlay();
const first = host.win, before = first.inside, out = {{}};
aiOnEvent({{...AI.data}}); out.idle = [host.win === first, first.puts];
AI.form.every_hours = 8; aiPaintOverlay(); out.choice = [host.win === first, first.puts, first.inside !== before];
AI.overlay = {{kind: "how"}}; aiPaintOverlay(); out.other = host.win !== first;
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"idle": [True, 0], "choice": [True, 1, True], "other": True}


# ── the windows of Auto ideas: short steps, folds in place, links that leave ──
def test_a_step_of_how_it_works_opens_alone_and_the_page_copy_is_the_servers():
    from dashboard import auto_ideas
    h = _render("aiHowModal(null)", _data(goal=GOAL, parts=PARTS))
    served = [s["says"] for s in auto_ideas.HOW["steps"]]
    assert re.findall(r'class="ai-htext">([^<]*)<', h) == served          # the copy for an old server never drifts
    assert h.count('data-ai="hstep"') == 6 and h.count(">...</button>") == 6 and "Show all of step 2" in h
    one = _render("(AI.overlay = {kind: 'how', stepOpen: 1}, aiHowModal(null))", _data(goal=GOAL, parts=PARTS))
    assert re.findall(r'class="ai-hstep t-\w+( open)?"', one) == ["", " open", "", "", "", ""]
    assert 'aria-expanded="true" aria-label="Show less of step 2">Less<' in one and one.count(">...</button>") == 5
    # what is sent, and the sealed months, are still said in full
    assert "name and first line of your strategies. No keys, no balances, no trades." in served[1]
    assert "The newest six months stay sealed. Only an idea that passes opens them, once." in served[3]


def test_the_goal_box_has_a_line_without_an_amount():
    assert "no amount set" in _render("aiHowModal(null)", _data(parts=PARTS))
    assert "no amount set" not in _render("aiHowModal(null)", _data(goal=GOAL, parts=PARTS))


def test_one_account_is_the_same_pill_as_one_of_several():
    h = _render("aiSettingsModal()", _data(goal=GOAL, accounts=ACCOUNTS[:1]), mode='"settings"', form=json.dumps(_form2()))
    assert '<span class="ai2-miniseg"><span class="ai2-mini on" aria-disabled="true">demo-exchange</span></span>' in h


def test_more_control_folds_in_place_and_a_link_in_a_window_closes_it():
    """The module's own click handler runs on small stand-ins; the window's HTML must not be written again
    for the fold."""
    js = f"""
const handlers = [], host = {{writes: 0, set innerHTML(h){{ this.writes++; this.html = h; }}, querySelector: () => null, contains: () => false}};
const document = {{ getElementById: id => id === "ai-overlay-host" ? host : null, createElement: () => host, body: {{appendChild(){{}}}},
  querySelector: () => null, addEventListener: (ev, fn) => {{ if (ev === "click") handlers.push(fn); }}, activeElement: null, hidden: false }};
{_module("util")}
const getJSON = async () => ({{}}), post = async () => ({{}}), render = () => {{}}, loadState = async () => {{}}, stratLoad = async () => {{}};
const remoteCan = () => true, hereOnly = h => h, info = () => "", now = () => 1700000000000, ago = () => "2h ago";
{_module("agentmarks")}
{_module("modelpick")}
{_module("autoideas")}
AI.data = {json.dumps(_data())}; AI.overlay = {{kind: "settings"}}; AI.form = aiFormFrom(AI.data.settings);
const out = {{}}, wrap = {{on: null, classList: {{toggle: (c, v) => {{ wrap.on = [c, v]; }}}}}};
const fold = {{dataset: {{ai: "morefold"}}, attrs: {{}}, setAttribute(k, v){{ this.attrs[k] = v; }},
  closest: q => q === ".ai2-more" ? wrap : q === "[data-ai]" || q.startsWith(".ai-card") ? fold : null}};
const press = (t, more) => handlers.slice(-2)[0]({{target: t, ...more}});
press(fold); out.open = [wrap.on, fold.attrs["aria-expanded"], AI.overlay.moreOpen, host.writes];
press(fold); out.shut = [wrap.on, fold.attrs["aria-expanded"], AI.overlay.moreOpen, host.writes];
const link = {{closest: q => q === "a[href]" || q === "#ai-overlay-host" || q.startsWith(".ai-card") ? link : null}};
AI.overlay = {{kind: "detail", idea: AI.data.last}};
press(link, {{metaKey: true}}); out.newtab = !!AI.overlay;      // it opens elsewhere: this window stays
press(link); out.left = [AI.overlay, host.html];
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "--input-type=module"], input=js, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"open": [["open", True], "true", True, 0], "shut": [["open", False], "false", False, 0],
                                    "newtab": True, "left": [None, ""]}


def test_which_ideas_pay_off_is_beside_how_it_works_on_and_off():
    for d in (_data(), _data(state="off", now=None), None):
        h = _render("aiCard()", d) if d else _render("aiHeadPlain()")
        assert re.search(r'How it works</button><a class="ai-hiw" href="#ideaspay">.*?Which ideas pay off</a>', h, re.S)
    assert "text-decoration:none" in re.search(r"^\.ai-hiw\{[^}]*\}", (STATIC.parent / "dashboard.html").read_text(), re.M).group(0)
