"""The venue menu lists one row per VENUE, not per connection, run in node against the real
desk-v3.js and accounts.js (the same stubbed harness test_desk_v3_render uses, truncated before its
own run block and given ours). It covers:

  - one venue with two connections: a single "Fortell" row with a quiet "2 accounts" and the
    Connected tag, keyed by the venue; choosing it scopes to BOTH connections;
  - two venues, one of each: one row per venue, no account count;
  - a saved old choice (a bare connection name) still leads to that connection's venue row;
  - the Account menu lists the venue's accounts, told apart by their connection; picking one narrows
    the scope (and the What-if connection) to that one connection, and the menu is never emptied.

Nothing here reaches a network or places an order.
"""
import json
import shutil
import subprocess

import pytest

from test_desk_v3_render import HARNESS, accounts_source, news_source, open_stop_source
from test_desk_render import fmt_source, module

pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")

RUN = r"""
const out = {};
S.view = "overview";
const FT = (name, extra) => Object.assign({name, kind: "fortell", testnet: true, capital_usd: 100, baseline_equity: 100}, extra || {});
const CC = (name) => ({name, kind: "ccxt", exchange: "binanceusdm", testnet: false, capital_usd: 500, baseline_equity: 500});
const AC2 = {accounts: [
  {key: "a1", connection: "ft-a", label: "Account 1", current: true, start_equity: 100, last_equity: 100},
  {key: "a2", connection: "ft-b", label: "Account 1", current: true, start_equity: 100, last_equity: 250}],
  connections: {"ft-a": {current: "a1"}, "ft-b": {current: "a2"}}};
const setC = (cs, ac) => { S.data = {trading: {connections: cs, accounts: ac || {accounts: [], connections: {}},
  positions: [], journal: [], limits: {}}}; };
const venueScopes = () => gvScopes().filter(s => s.kind === "venue").map(s => ({key: s.key, count: s.count}));

// 1) one venue, two connections
setC([FT("ft-a"), FT("ft-b")], AC2);
DV.gv = "venue:fortell"; AC.scope = "current";
out.scopes1 = venueScopes();
out.bar1 = gvBar();
out.names1 = gvScopeNames();
out.has1 = [gvHas("ft-a"), gvHas("ft-b")];
out.connnames1 = gvScopeConnNames();
out.items1 = acMenuItems(venueScopeNames()).map(i => ({key: i.key, label: i.label, sub: i.sub || null}));
AC.scope = "a1";
out.names1a = gvScopeNames();
out.conn1a = gvScopeConnNames();
AC.scope = "current";

// 2) two venues, one connection each
setC([FT("ft-a"), CC("cc-a")]);
DV.gv = "all";
out.scopes2 = venueScopes();
out.bar2 = gvBar();

// 3) one of each: a venue with two connections and a venue with one
setC([FT("ft-a"), FT("ft-b"), CC("cc-a")]);
out.scopes3 = venueScopes();

// 4) a saved old choice is a bare connection name
setC([FT("ft-a"), FT("ft-b")], AC2);
DV.gv = "ft-a";
out.beforeNorm = gvScopeNames();   // already resolves to the connection's whole venue
gvNorm();
out.afterNorm = DV.gv;             // migrated to the venue row

// 5) the Account menu lists the VENUE's accounts (venueScopeNames), so picking one never empties it
const AC3 = {accounts: [
  {key: "a1", connection: "ft-a", label: "Account 1", current: true, start_equity: 100, last_equity: 100},
  {key: "a2", connection: "ft-b", label: "Account 1", current: true, start_equity: 100, last_equity: 250},
  {key: "a0", connection: "ft-a", label: "Old one", current: false, state: "ended", ended_at: 1700000000000,
   start_equity: 100, last_equity: 90}],
  connections: {"ft-a": {current: "a1"}, "ft-b": {current: "a2"}}};
setC([FT("ft-a"), FT("ft-b")], AC3);
DV.gv = "venue:fortell"; AC.lookback = null; AC.scope = "current";
out.menuCurrent = acctBar(venueScopeNames());
AC.scope = "a1";
out.menuPickA = acctBar(venueScopeNames());
AC.scope = "a2";
out.menuPickB = acctBar(venueScopeNames());
DV.gv = "all"; AC.scope = "current";
out.menuAll = acctBar(venueScopeNames());
DV.gv = "venue:fortell"; AC.lookback = "a0"; AC.scope = "a0";
out.menuLookback = acctBar(venueScopeNames());
AC.lookback = null; AC.scope = "current";

console.log(JSON.stringify(out));
"""


def _run() -> dict:
    src = (HARNESS
           .replace("__NEWS__", news_source()).replace("__OPENSTOP__", open_stop_source())
           .replace("__ACCOUNTS__", accounts_source())
           .replace("__VERSION__", module("version"))
           .replace("__DESKV3__", module("desk-v3"))
           .replace("__PAGE__", json.dumps({"trading": {}}))
           .replace("__D__", json.dumps({"paper": []}))
           .replace("__UTILSRC__", module("util"))
           .replace("__FMTSRC__", fmt_source()))
    src = src[:src.index("const out = {};")] + RUN   # our run block instead of the desk one
    p = subprocess.run(["node", "--input-type=module", "-"], input=src,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, f"node failed:\n{p.stderr}\n{p.stdout}"
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_one_venue_two_connections_is_a_single_row_with_a_count():
    o = _run()
    assert o["scopes1"] == [{"key": "venue:fortell", "count": 2}]   # one row, not two
    bar = o["bar1"]
    assert bar.count('data-gv="venue:fortell"') == 1                # listed once
    assert "2 accounts" in bar                                      # the quiet count
    assert "gv-connected" in bar                                    # still the Connected tag


def test_choosing_the_venue_scopes_to_all_its_connections():
    o = _run()
    assert sorted(o["names1"]) == ["ft-a", "ft-b"]
    assert o["has1"] == [True, True]
    assert sorted(o["connnames1"]) == ["ft-a", "ft-b"]   # both, so What if shows neither alone


def test_the_account_menu_tells_the_two_accounts_apart():
    o = _run()
    items = [i for i in o["items1"] if i["key"] in ("a1", "a2")]
    assert len(items) == 2 and all(i["label"] == "Account 1" for i in items)
    subs = sorted(i["sub"] for i in items)
    assert subs[0].startswith("ft-a") and subs[1].startswith("ft-b")


def test_picking_one_account_narrows_to_its_one_connection():
    o = _run()
    assert o["names1a"] == ["ft-a"]
    assert o["conn1a"] == ["ft-a"]   # a single connection, so What if uses exactly it


def test_two_venues_are_two_rows_without_a_count():
    o = _run()
    keys = sorted(s["key"] for s in o["scopes2"])
    assert keys == ["venue:ccxt", "venue:fortell"]
    assert all(s["count"] == 1 for s in o["scopes2"])
    assert "2 accounts" not in o["bar2"]


def test_one_of_each_groups_only_the_shared_venue():
    o = _run()
    by = {s["key"]: s["count"] for s in o["scopes3"]}
    assert by == {"venue:fortell": 2, "venue:ccxt": 1}


def test_a_saved_old_connection_name_leads_to_its_venue():
    o = _run()
    assert sorted(o["beforeNorm"]) == ["ft-a", "ft-b"]   # a bare name still scopes to its venue
    assert o["afterNorm"] == "venue:fortell"             # and is migrated to the venue row


def test_the_account_menu_survives_picking_one_account():
    """The trap: the menu used to filter to the picked account's one connection, drop below two
    accounts and vanish, so you could not switch back. It now lists the venue's accounts."""
    o = _run()
    for key in ("menuCurrent", "menuPickA", "menuPickB", "menuAll"):
        menu = o[key]
        assert "data-acmenu" in menu, key
        assert 'data-acscope="a1"' in menu and 'data-acscope="a2"' in menu, key
    assert "Accounts trading now" in o["menuCurrent"]
    assert 'aria-selected="true" data-acscope="a1"' in o["menuPickA"]   # a1 selected, a2 still listed
    assert "data-acmenu" in o["menuLookback"] and "ac-back" in o["menuLookback"]   # look-back keeps the menu
