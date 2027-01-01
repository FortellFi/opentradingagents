"""The first screens (static/onboard.js) driven in node as a person would: the real module with a small stand-in page. What is typed is
what is sent, a second press does nothing, and over the remote link nothing is offered that the link refuses."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's own code")

HARNESS = r"""
const handlers = {}, sent = [];
// the card keeps its fields as a browser does: drawing it again gives every field the value in the new markup
let fields = {}, card = "";
const field = (k, v) => ({dataset: {obin: k}, value: v});
const frCard = {set innerHTML(h){ card = h; fields = {}; for (const m of h.matchAll(/data-obin="(\w+)"[^>]*?value="([^"]*)"/g)) fields[m[1]] = field(m[1], m[2]); }, get innerHTML(){ return card; }, contains: () => true};
const root = {hidden: true};
const $ = s => s === "#frCard" ? frCard : s === "#firstrun" ? root : null;
const document = {addEventListener: (n, f) => (handlers[n] = handlers[n] || []).push(f), querySelector: () => null, activeElement: null,
  querySelectorAll: s => s.includes("data-obin") ? Object.values(fields) : [], body: {classList: {add(){}, remove(){}}}};
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const conns = () => [], positions = () => [], loadState = async () => {}, profLoad = async () => {}, setInterval = () => 1, clearInterval = () => {};
const hereOnly = html => S.remote ? "OFF" + html : html;
const VENUE_LOGOS = {phoenix: "phoenix.svg"};
const S = __S__, P = {data: null};
const getJSON = async p => p === "/api/exchanges" ? {costs_known: ["binance", "phoenix"], exchanges: [{id: "binance", name: "Binance"}, {id: "phoenix", name: "Phoenix"}, {id: "xx", name: "<b>X"}]}
  : {first_offer: __OFFER__, settings: {every_hours: 8}};
const post = async (p, b) => { sent.push([p, b]); if (__REFUSE__) throw new Error("Not now: no agent program."); return {}; };
const profAnswer = async (k, v) => { sent.push([k, v]); P.data = P.data || {}; };
__MODULE__
const nap = () => new Promise(r => setTimeout(r, 5));
const press = async (cls, data) => { const el = {dataset: data, disabled: false, closest: q => q.includes(cls) ? el : null};
  const all = handlers.click.map(f => f({target: el})); await nap(); await Promise.all(all); await nap(); };
const type = (k, v) => { fields[k].value = v; };
const choose = kind => press(".choice", {obkind: kind}), venue = id => press(".venue", {obvenue: id}), ob = act => press("[data-ob]", {ob: act});
openFirstRun(); await nap();
__THEN__
process.stdout.write(JSON.stringify({sent, card, open: !root.hidden}));
"""


def run(then, s="{}", offer='{"ready": true, "count": 5, "cost": "Uses your own AI plan. It starts on paper."}', refuse="false"):
    src = re.sub(r"^import .*;$", "", (STATIC / "onboard.js").read_text(), flags=re.M)
    src = re.sub(r"^export ", "", src, flags=re.M)
    js = (HARNESS.replace("__S__", s).replace("__OFFER__", offer).replace("__REFUSE__", refuse).replace("__THEN__", then).replace("__MODULE__", src))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_typed_amounts_are_what_is_saved():
    got = run('await choose("trade"); type("make", "$1,500"); type("stop", "99.5"); await ob("next");')
    assert got["sent"] == [["goal", {"kind": "trade", "text": ""}], ["max_total_loss_usd", 99.5], ["goal_make_usd", 1500]]
    assert "Step 2 of 3" in got["card"]


def test_your_own_idea_is_the_words_of_the_goal():
    got = run('await choose("test"); type("idea", "Buy strong trends"); await ob("next");')
    assert got["sent"] == [["goal", {"kind": "test", "text": "Buy strong trends"}]]


def test_a_word_for_an_amount_is_refused_and_stays_to_be_corrected():
    got = run('await choose("trade"); type("make", "lots"); await ob("next");')
    assert got["sent"] == [] and 'value="lots"' in got["card"] and "as a number" in got["card"] and "Step 1 of 3" in got["card"]


def test_nothing_starts_before_the_yes_and_the_yes_starts_it_once():
    way = 'await choose("learn"); await ob("next"); await venue("binance"); await ob("next");'
    got = run(way)
    assert "Find ideas for you?" in got["card"] and "one every 8 hours" in got["card"] and got["open"]
    assert [p for p, _ in got["sent"]] == ["goal", "venues"]
    got = run(way + ' await Promise.all([ob("start"), ob("start")]);')
    assert [b for p, b in got["sent"] if p == "/api/auto-ideas/first-run"] == [{"action": "start"}] and not got["open"]
    assert run(way + ' await ob("notnow");')["sent"][-2:] == [["/api/auto-ideas/first-run", {"action": "not_now"}], ["onboarding_seen", True]]


def test_a_refused_start_keeps_the_screen_open_with_the_reason():
    got = run('await ob("skip"); await ob("skip"); await ob("start");', refuse="true")
    assert got["open"] and "Not now: no agent program." in got["card"]


def test_not_ready_says_why_and_the_start_does_not_work():
    got = run('await ob("skip"); await ob("skip"); await nap();', offer='{"ready": false, "problem": "Sign in <first>.", "count": 5, "cost": "x"}')
    assert "Sign in &lt;first&gt;." in got["card"] and re.search(r'data-ob="start" disabled', got["card"])


def test_the_venues_are_the_ones_the_app_knows_and_unknown_costs_are_said():
    got = run('await ob("skip"); await venue("more"); await venue("phoenix");')
    assert 'src="/static/venues/phoenix.svg"' in got["card"] and "&lt;b&gt;X" in got["card"] and "<b>X" not in got["card"]
    assert "Its costs are used in your tests" in got["card"]
    assert "not known here yet" in run('await ob("skip"); await venue("okx");')["card"]


def test_over_the_link_it_is_two_screens_without_what_the_link_refuses():
    link = '{remote: {access: "full"}}'
    got = run('await choose("trade");', s=link)
    assert "Step 1 of 2" in got["card"] and 'data-obin="stop"' in got["card"] and 'data-obin="make"' not in got["card"]
    got = run('await choose("trade"); await ob("next"); await venue("later"); await ob("next");', s=link)
    assert not got["open"] and [p for p, _ in got["sent"]] == ["goal", "venues", "onboarding_seen"]
