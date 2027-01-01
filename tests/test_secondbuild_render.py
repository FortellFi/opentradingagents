"""The "Second build" card and the shared record renderer, in node against the shape
/api/auto-ideas/second-build serves (second_build.py ``of``, ``running`` and ``shown``).

Every fixture here matches what the engine really sends: ``running()`` carries a ``step`` and NO
``state``; ``shown()`` keeps the count under ``used.answers`` (never a top-level ``answers``); ``of``
sends ``now`` and ``asked`` side by side. The faults these tests guard, each:

  * a running job (step, no state) is drawn as running, not as an empty verdict with a code button;
  * after "Ask" the server answers asked:true/now:null, and the card says so, keeps polling, and offers
    Stop;
  * Stop is enabled while the run goes on (busy is only for the click);
  * "Answered by" reads used.answers;
  * the guesses, what was left out and who answered are folded behind one "More";
  * the schedule starts one timer, not a new one on every paint;
  * a stale answer is read again on a later paint.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = re.sub(r"^import .*;$", "", (STATIC / f"{name}.js").read_text(), flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _record(state="mostly", **o):
    """One ended record, as second_build.shown serves it."""
    verdicts = {"same": "Both builds do the same", "mostly": "Mostly the same",
                "differ": "They differ: the words leave room, or the code does something else",
                "not_built": "Could not be built from the words", "too_few": "Too few entries to tell",
                "unfinished": "Not finished"}
    r = {"id": "sb-7", "state": state, "verdict": verdicts[state], "says": "Both builds entered together <ok>.",
         "note": "This does not say which of the two is wrong. It only informs. It changes no verdict.",
         "enough": state in ("same", "mostly", "differ"),
         "match_pct": 87, "chance_pct": 20, "decides": "entries",
         "differences": [{"kind": "later", "market": "BTCUSDT", "when": "2026-01-02",
                          "says": "The strategy bought, the second build did so one candle later."},
                         {"kind": "only_second", "market": "ETHUSDT", "when": "2026-01-03",
                          "says": "Only the second build bought, the strategy stayed out."}],
         "difference_count": 4,
         "guessed": ["the exact lookback", "which close counts as a break <x>"],
         "left_out": ["code", "how it did", "amounts of money", "names of accounts"],
         "model": "model-b", "used": {"tokens_in": 10, "tokens_out": 5, "seconds": 3, "answers": 2},
         "strategy": "sample-trend", "symbol": "BTCUSDT", "changed": False}
    if state in ("not_built", "unfinished"):
        for k in ("match_pct", "chance_pct", "decides", "differences", "difference_count"):
            r[k] = None
    r.update(o)
    return r


def _running(**o):
    """second_build.running(): a step and a says, and no state and no verdict at all."""
    r = {"id": "sb-9", "strategy": "sample-trend", "symbol": "BTCUSDT", "idea": None, "number": None,
         "step": "comparing", "started_at": 0, "questions": 1, "says": "Both builds run over the same candles."}
    r.update(o)
    return r


def _of(last=None, now=None, asked=False, **o):
    d = {"strategy": "sample-trend", "now": now, "asked": asked, "last": last,
         "records": [last] if last else [], "cost": "Uses your own AI plan: one question, or two with a repair.",
         "says": (now["says"] if now else last["says"] if last else "It has no second build yet.")}
    d.update(o)
    return d


HARNESS = """
const CALLS = {get: 0, post: 0, timer: 0};
const el = {innerHTML: ""};
const document = {querySelector: () => null, getElementById: () => null, createElement: () => ({appendChild: () => {}}),
  addEventListener: () => {}, body: {appendChild: () => {}}};
__UTIL__
const S = {view: "strategy"};
const paint = () => {};
const remoteCan = (need) => __CAN__;
let getJSON = async () => { CALLS.get++; return (globalThis.__RESP__ || {}); };
let post = async () => { CALLS.post++; return {}; };
const hereOnly = (html, to) => remoteCan("here") ? html : html.replace(/<button/g, "<button disabled") + to + ": use the computer that runs the dashboard.";
let setTimeout = (fn) => { CALLS.timer++; return CALLS.timer; };
let clearTimeout = () => {};
__SB__
__TAIL__
"""


def _run(tail, can="true"):
    js = (HARNESS.replace("__UTIL__", _module("util")).replace("__SB__", _module("secondbuild"))
          .replace("__CAN__", can).replace("__TAIL__", tail))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _rec(record, compact=False):
    return _run(f"process.stdout.write(sbRecord({json.dumps(record)}, {{compact: {str(compact).lower()}}}));")


def _card(of, can="true"):
    return _run("SB.strategy = 'sample-trend'; SB.at = Date.now(); "
                f"SB.data = {json.dumps(of)}; "
                "process.stdout.write(sbStrategyCard({name: 'sample-trend'}));", can=can)


# ------------------------------------------------------------------ the record

def test_record_shows_verdict_share_and_differences():
    h = _rec(_record("mostly"))
    assert "Mostly the same" in h
    assert "87% matched" in h and "about 20% by chance" in h and "by entries" in h
    assert "one candle later" in h and "and 2 more" in h
    assert "&lt;ok&gt;" in h and "<ok>" not in h                    # escaped


def test_guesses_left_out_and_who_are_folded_behind_more():
    # fault 14: they are not loose lines; they sit inside one <details> "More"
    h = _rec(_record("mostly"))
    assert "<details" in h and ">More<" in h
    body = h.split(">More<", 1)[1]
    assert "the exact lookback" in body                             # guessed, behind More
    assert "names of accounts" in body                             # left out, behind More
    assert "Answered by model-b, 2 questions" in body              # who, behind More
    assert "which close counts as a break &lt;x&gt;" in h          # guessed AI text escaped


def test_answered_reads_used_answers_not_a_top_level_field():
    # fault 6: the engine keeps the count under used.answers
    assert "Answered by model-b, 2 questions" in _rec(_record("mostly"))
    r = _record("mostly")
    r["used"] = {"answers": 1}
    assert "Answered by model-b, 1 question" in _rec(r)
    r2 = _record("mostly")
    del r2["used"]                                                  # no used block: no count, no crash
    assert "Answered by model-b." in _rec(r2) and "question" not in _rec(r2).split("Answered by")[1]


def test_lists_have_no_bullets():
    # fault 14: list-style is set to none in CSS; the markup carries the classes that CSS targets
    h = _rec(_record("mostly"))
    assert "sb-dlist" in h and "sb-glist" in h


def test_code_button_is_an_outline_button():
    # fault 14: the code button is a dbtn like the others, not an underlined link
    h = _rec(_record("mostly"))
    assert 'class="dbtn sb-codebtn" data-sb-code="sb-7"' in h and "Read the second code" in h


def test_too_few_shows_no_share_not_built_has_no_numbers():
    few = _rec(_record("too_few"))
    assert "Too few entries to tell" in few and "matched" not in few
    nb = _rec(_record("not_built"))
    assert "Could not be built from the words" in nb and "matched" not in nb and "THREW" not in nb


# ------------------------------------------------------------------ running / waiting

def test_running_job_with_a_step_and_no_state_is_drawn_as_running():
    # fault 2: running() sends a step and no state; it must read as running, not an empty verdict
    h = _rec(_running())
    assert "Both builds run over the same candles." in h and "ai-spin" in h
    assert "Read the second code" not in h                         # no code button for a job in flight
    assert "sb-word" not in h                                      # no empty verdict pill


def test_waiting_is_a_quiet_line():
    assert "Waiting for its second build" in _rec({"state": "waiting", "says": "Waiting for its second build."})


# ------------------------------------------------------------------ the strategy card

def test_card_shows_cost_before_yes_and_never_sends_yes_early():
    h = _card(_of(last=_record("mostly")))
    assert "Second build" in h and 'data-sb="ask"' in h
    assert "Mostly the same" in h
    assert 'data-sb="ask-yes"' not in h                            # the yes button is not there before the click
    confirm = _run("SB.strategy = 'sample-trend'; SB.at = Date.now(); SB.confirm = true; "
                   f"SB.data = {json.dumps(_of(last=_record('mostly')))}; "
                   "process.stdout.write(sbStrategyCard({name: 'sample-trend'}));")
    assert "Uses your own AI plan" in confirm and 'data-sb="ask-yes"' in confirm


def test_card_after_ask_shows_starts_in_a_moment_and_offers_stop():
    # fault 3: the server first answers asked:true with now:null
    h = _card(_of(last=None, now=None, asked=True))
    assert "It starts in a moment" in h
    assert 'data-sb="stop"' in h                                   # Stop is offered while asked for
    assert 'data-sb="ask"' not in h                               # not the Ask button again


def test_card_stop_is_enabled_while_the_run_goes_on():
    # fault 4: busy is for the click alone, so Stop is not disabled for the whole run
    h = _card(_of(now=_running()))
    assert 'data-sb="stop"' in h and "Both builds run over the same candles." in h
    stop = h.split('data-sb="stop"', 1)[1].split(">", 1)[0]
    assert "disabled" not in stop


def test_card_schedules_only_one_timer_across_repaints():
    # fault 1: a timer restarted on every paint never comes due
    out = _run("SB.strategy = 'sample-trend'; SB.at = Date.now(); "
               f"SB.data = {json.dumps(_of(now=_running()))}; "
               "sbStrategyCard({name: 'sample-trend'}); sbStrategyCard({name: 'sample-trend'}); "
               "sbStrategyCard({name: 'sample-trend'}); process.stdout.write(String(CALLS.timer));")
    assert out == "1"


def test_card_reads_again_when_the_answer_is_stale():
    # fault 8: on a later paint, an answer older than ten minutes is read again
    fresh = _run("SB.strategy = 'sample-trend'; SB.at = Date.now(); "
                 f"SB.data = {json.dumps(_of(last=_record('mostly')))}; "
                 "sbStrategyCard({name: 'sample-trend'}); process.stdout.write(String(CALLS.get));")
    assert fresh == "0"
    stale = _run("SB.strategy = 'sample-trend'; SB.at = Date.now() - 11*60*1000; "
                 f"SB.data = {json.dumps(_of(last=_record('mostly')))}; "
                 "sbStrategyCard({name: 'sample-trend'}); process.stdout.write(String(CALLS.get));")
    assert stale == "1"


def test_remote_link_cannot_start_a_second_build():
    h = _card(_of(last=_record("mostly")), can="false")
    assert '<button disabled type="button" class="dbtn" data-sb="ask">' in h and "To ask for one: use the computer that runs the dashboard." in h
    assert "87% matched" in h and '<button type="button" class="dbtn sb-codebtn"' in h        # reading it works there too


def test_empty_when_no_second_build_yet():
    h = _card(_of(last=None))
    assert "It has no second build yet" in h and 'data-sb="ask"' in h


def test_which_one_is_wrong_is_only_asked_when_they_differ():
    src = _module("secondbuild")
    note = src[src.index("function sbNote"):src.index("export function sbRecord") if "export function sbRecord" in src else src.index("function sbRecord")]
    out = subprocess.run(["node", "-e", note + "const n='which of the two is wrong';"
                          "console.log(['same','mostly','differ','not_built'].map(s=>sbNote({state:s,note:n})===n).join())"],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out == "false,true,true,false"


def test_escape_closes_only_the_code_and_gives_the_focus_back():
    """The code can be opened from an idea's window, which has an Escape of its own: that window stays."""
    js = f"""
const got = {{}}, host = {{innerHTML: "", id: "", querySelector: () => ({{focus: () => {{ got.inside = true; }}}})}};
const document = {{getElementById: () => host, addEventListener: (type, fn, first) => {{ if (type === "keydown") Object.assign(got, {{key: fn, first}}); }}}};
{_module("util")}
const S = {{view: "agents"}}, paint = () => {{}}, remoteCan = () => true, hereOnly = h => h;
const getJSON = async () => ({{code: "x = 1", verdict: "Mostly the same"}}), post = async () => ({{}});
{_module("secondbuild")}
await sbOpenCode("sb-7", {{isConnected: true, focus: () => {{ got.back = true; }}}});
const open = SBC.open && host.innerHTML.includes("x = 1");
let alone = false;
got.key({{key: "Escape", stopImmediatePropagation: () => {{ alone = true; }}}});
process.stdout.write(JSON.stringify([open, got.inside, got.first, alone, SBC.open, got.back]));
"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [True, True, True, True, False, True]
