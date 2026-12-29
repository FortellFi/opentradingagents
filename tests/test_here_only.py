"""A setting that only the computer itself may change ("never" in remote.POST_RIGHTS): over the remote link its
card shows every control as not available, with one line saying where to change it (hereOnly in state.js). On the
computer the card is what it was. Rendered by the page's own code in node; made-up data."""
import json
import re
import subprocess

import pytest
import test_bookcheck_render as book
import test_eventpause_render as pause
from test_desk_render import (PROF_HARNESS, STATIC, _sceptic_html, module, payloads,  # noqa: F401 - fixtures
                              profile_source, pytestmark, rule_rows, seeded, strat_info)

from dashboard import events, late_signal, news_sources, remote, sceptic, state

SAYS = "use the computer that runs the dashboard."
READ = {"access": "read", "allow_keys": False, "can_unlock": False}
KEYS = {"access": "full", "allow_keys": True, "can_unlock": False}      # the most the link can ever allow
#: What still works over the link: the (i) hovers, "Try again" and the controls that only show more.
STILL_WORKS = re.compile(r'class="itip"|data-look|data-svall|data-copy')


def controls(html):
    return re.findall(r"<(?:button|input|select|textarea)\b[^>]*>", html)


def off(html, says=1):
    """Every control is off, and the page says once where to change it."""
    live = [c for c in controls(html) if " disabled" not in c and not STILL_WORKS.search(c)]
    assert not live, live
    assert html.count(SAYS) == says and controls(html)


def profile(tmp_path, can, **cards):
    src = PROF_HARNESS.replace("Object.assign(P, {data: __DATA__})", f"Object.assign(P, {json.dumps(cards)}, {{data: __DATA__}})")
    f = tmp_path / "p.js"
    f.write_text(src.replace("__CAN__", json.dumps(can)).replace("__PROF__", profile_source()).replace("__RULES__", rule_rows())
                 .replace("__CONNS__", "[]").replace("__DATA__", json.dumps(state.onboarding())).replace("__UTILSRC__", module("util")))
    html = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True).stdout)["html"]
    assert not html.startswith("THREW"), html
    return html


def card(html, title):
    return next(c for c in html.split('<div class="dcard">') if f'<div class="profgrp">{title}</div>' in c)


@pytest.mark.parametrize("title,key,make", [
    ("Late signals", "late", lambda: late_signal.status()),
    ("News check", "news", lambda: news_sources.set_rule({"min_sources": 2}, source="agent") and news_sources.status()),
    ("Sceptic check", "scept", lambda: {**sceptic.setting_status(), "mode": "required", "before": ["live"]})])
def test_the_profile_cards(strat_home, tmp_path, title, key, make):
    st = make()
    here, link = (card(profile(tmp_path, can, **{key: st}), title) for can in (True, False))
    off(link)
    assert SAYS not in here and not [c for c in controls(here) if " disabled" in c]
    # nothing else differs: the same text, the same choice in force
    assert link.replace(f'<p class="dnote hereonly">To change it: {SAYS}</p>', "").replace(" disabled", "") == here


@pytest.mark.parametrize("rights", [READ, KEYS])
def test_the_event_pause_and_the_order_book_check(strat_home, rights):
    events.set_rule({"on": True}, source="dashboard", page=True)
    link = pause._run(pause._fix(), remote=rights)
    off(link)
    assert "data-epkind" in link and 'data-epon="1" aria-pressed="true"' in link       # still readable
    assert SAYS not in pause._run(pause._fix())
    link = book._run(book._fix("block"), "BC.showLimits = true;", remote=rights)
    off(link)
    assert "data-bcf" in link and "data-bcband" in link
    look = next(c for c in controls(book._run(book._fix("block"), remote=rights)) if "data-bclimits" in c)
    assert " disabled" not in look                                                      # the limits can be read
    here = book._run(book._fix("block"), "BC.showLimits = true;")
    assert SAYS not in here and [c for c in controls(here) if " disabled" in c] == \
        [c for c in controls(here) if "data-bcsave" in c]                               # nothing changed yet, as before


def test_a_card_that_could_not_be_read_can_be_tried_again_over_the_link(strat_home):
    for run, var in ((pause._run, "EP"), (book._run, "BC")):
        html = run(None, f'{var}.err = "no answer";', remote=KEYS)
        assert "Try again" in html and " disabled" not in html


def test_the_answer_to_a_sceptics_verdict(payloads, strat_info, tmp_path):  # noqa: F811
    here, link = (_sceptic_html(payloads, strat_info, tmp_path, can=can) for can in (True, False))
    off(link)
    assert f"To answer: {SAYS}" in link and "data-svover" in link and SAYS not in here
    assert SAYS not in _sceptic_html(payloads, strat_info, tmp_path, history=(), can=False)      # nothing to answer yet


#: Pages that post to such a route and do not say so over the link yet. A page leaves this list, none joins it.
NOT_YET = {"away", "bookrecord", "data", "eventcal", "newscheck", "screen"}


def test_a_new_card_with_such_a_setting_wraps_its_controls():
    """One hereOnly( per route the server never takes over the link. remote.js has its own page for the link."""
    never = {p for p, right in remote.POST_RIGHTS.items() if right == "never"}
    for f in sorted(STATIC.glob("*.js")):
        src = f.read_text()
        routes = {p for p in re.findall(r'"(/api/[a-z/-]+)"', src) if (p in never or p.startswith("/api/alerts/"))
                  and re.search(rf'post\((?:[^)]*\? )?"{p}"', src)}
        if f.stem not in NOT_YET and f.stem != "remote":
            assert src.count("hereOnly(") >= len(routes), f"{f.name}: wrap the controls that post to {sorted(routes)} in hereOnly(...)"
