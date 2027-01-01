"""How much to make on each account, in the goal on Your profile (profile.js).

Runs the real functions from the source against the rows GET /api/profile serves as ``goal_targets``
(``goals.for_account``), so a renamed field breaks the test.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "dashboard" / "static" / "profile.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the render function")

ACCTS = [{"connection": "demo-exchange", "label": "demo-exchange", "make_usd": 500, "lose_usd": 100},
         {"connection": "acct2", "label": "Account 2", "make_usd": None, "lose_usd": 80}]


def _part(a, b):
    s = SRC.read_text()
    return s[s.index(a):s.index(b, s.index(a))].replace("export ", "")


def _run(data, then="process.stdout.write(goalTargetBlock());", acct=None, here="true", conns=0):
    js = f"""
const esc = s => String(s).replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
const P = {{data: {json.dumps(data)}, goalAcct: {json.dumps(acct)}, msg: ""}};
const conns = () => Array({conns});
const hereOnly = html => {here} ? html : "OFF" + html;
{_part("export function goalTargets", "export function goalControl")}
{_part("export async function saveTarget", "document.addEventListener")}
{then}
"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_each_account_shows_what_to_make_and_what_can_be_lost_from_its_limits():
    h = _run({"goal_targets": ACCTS})
    assert "Target per account" in h and 'data-goalacct="demo-exchange"' in h and 'data-goalacct="acct2"' in h
    assert "data-goalmake" in h and 'value="500"' in h
    assert "Most I can lose: <b>$100</b>, from your limits" in h      # read only: it is that account's limit
    assert "See your limits" in h and 'data-view="connections"' in h
    other = _run({"goal_targets": ACCTS}, acct="acct2")
    assert 'value=""' in other and "<b>$80</b>" in other


def test_without_an_account_and_a_goal_to_trade_there_is_nothing_to_show():
    assert _run({}).strip() == "" and _run({"goal_targets": [], "answers": {"goal": {"kind": "learn"}}}).strip() == ""


def test_before_there_is_an_account_the_amount_is_one_number_beside_the_goal():
    trade = {"goal": {"kind": "trade"}}
    h = _run({"answers": trade})
    assert "How much to make" in h and "data-goalamount" in h and 'value=""' in h and "first account you connect takes it over" in h
    assert 'value="500"' in _run({"answers": {**trade, "goal_make_usd": 500}})
    assert "OFF" in _run({"answers": trade}, here="false")
    # an account is there but its goal was not worked out yet: no second place to type it
    assert _run({"answers": {**trade, "goal_make_usd": 500}}, conns=1).strip() == ""


def test_over_the_link_the_amount_is_not_changed_here():
    assert "OFF" in _run({"goal_targets": ACCTS}, here="false")


SAVE = """
const sent = []; const paintProfile = () => {};
const post = async (path, body) => { sent.push([path, body]); if (body.make_usd === 13) throw new Error("no"); return {make_usd: body.make_usd}; };
await saveTarget("acct2", "250"); await saveTarget("demo-exchange", ""); await saveTarget("acct2", "abc"); const bad = P.msg;
await saveTarget("acct2", "13");
process.stdout.write(JSON.stringify({sent, bad, msg: P.msg, rows: goalTargets()}));
"""


def test_an_amount_is_saved_on_the_one_goal_route_and_empty_means_grow():
    got = json.loads(_run({"goal_targets": ACCTS}, SAVE))
    assert got["sent"] == [["/api/goal", {"connection": "acct2", "make_usd": 250}], ["/api/goal", {"connection": "demo-exchange", "make_usd": None}],
                           ["/api/goal", {"connection": "acct2", "make_usd": 13}]]
    assert got["bad"].startswith("Not saved") and got["msg"] == "Not saved: no"
    assert [r["make_usd"] for r in got["rows"]] == [None, 250]          # a refused one leaves what was there


def test_see_your_limits_lands_on_the_limits():
    static = SRC.parent
    assert 'data-view="connections" data-at="your-limits"' in _run({"goal_targets": ACCTS})
    assert '"your-limits")' in (static / "trading.js").read_text()                       # the card with that id
    assert "if (t.dataset.at) landOn(t.dataset.at);" in (static / "app.js").read_text()


LEAVE = """
const asked = []; let handler, clicks = 0;
const askConfirm = d => asked.push(d), P = {data: {answers: {goal: {text: "", kind: null}}}, goalText: null};
const a = {closest: () => a, click(){ clicks++; go(); }};
const document = {addEventListener: (ev, fn, first) => { if (first) handler = fn; }, querySelector: () => a};
%s
const go = () => { const e = {target: a, on: true, stopPropagation(){ this.on = false; }, preventDefault(){}}; handler(e); return e.on; };
const out = {clean: go()};
P.goalText = "Grow slowly"; out.typed = go(); out.asked = asked[0].title;
asked[0].onOk(); out.after = [clicks, asked.length];
P.data.answers.goal.kind = "learn"; out.kind = go();              // with a kind chosen the page saves by itself
process.stdout.write(JSON.stringify(out));
"""


def test_leaving_with_an_unsaved_goal_asks_first():
    js = LEAVE % _part("let goalLeave", 'document.addEventListener("click", e => {\n  const acc')
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"clean": True, "typed": False, "asked": "Leave without saving?", "after": [1, 1], "kind": True}


def test_a_goal_being_typed_stays_until_it_is_saved():
    then = """
const S = {}, OPEN = new Set(), document = {dispatchEvent(){}}, paintProfile = () => {}; globalThis.CustomEvent = class {};
let refuse = true; const post = async (u, b) => { if (refuse) throw new Error("no"); return {answers: b.answers}; };
%s
const box = () => goalControl({kinds: [], examples: []}, (P.data.answers || {}).goal).match(/<textarea[^>]*>([^<]*)</)[1], out = [];
P.data.answers = {goal: {text: "saved", kind: null}}; P.goalText = null; out.push(box());
P.goalText = "typed <b>"; out.push(box());
await profAnswer("goal", {kind: "learn", text: "typed <b>"}); out.push(P.goalText);      // refused: still there
refuse = false; await profAnswer("goal", {kind: "learn", text: "typed <b>"}); out.push(P.goalText);
process.stdout.write(JSON.stringify(out));
""" % (_part("export const GOAL_MAX", "\n") + _part("export function goalControl", "export function profControl") + _part("export async function profAnswer", "/* The test plan"))
    assert json.loads(_run({}, then)) == ["saved", "typed &lt;b&gt;", "typed <b>", None]
