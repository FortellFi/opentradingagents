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
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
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
    h = _render("aiCard()", _data(), full="false")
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
    h = _render("aiCard()", _data())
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
    _off(h, "close", "cancel")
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
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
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
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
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
    out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=60)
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


def test_what_it_costs_is_said_before_it_is_on():
    h = _window([{"ai": "turnon"}])
    assert "your own AI plan" in h and "up to 8 ideas a day" in h and ">Start</button>" in h


def test_the_page_says_that_most_fail_and_some_pass_by_luck():
    from dashboard import auto_ideas
    src = (STATIC / "autoideas.js").read_text()
    assert src.count("Most ideas fail. The more you try, the more can pass by") == 2
    assert "Most ideas fail. The more you try, the more can pass by luck." in auto_ideas.HOW["notes"]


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
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"idle": [True, 0], "choice": [True, 1, True], "other": True}
