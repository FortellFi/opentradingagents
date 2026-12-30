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
