"""Phone review fixes that must not regress.

Two things are pinned here:

* The "closed" row reads as English for every close reason. The shared ``closedTail`` helper joins the
  reason with "at" for a bare level ("closed at target") but with a comma for a reason that is already
  a clause ("closed, the time limit ran out"), and never prints "closed at you closed it on the
  dashboard". A renamed or reverted helper breaks the test, not only the live line.

* The by-position mobile column labels (Opened / Side / In -> out ...) belong to one table only, the
  backtest "every trade" table (``.twlab``). They must never be written against the bare ``.tw table``
  selector again, or they leak into the account-setup limit rows and every other ``.tw`` table.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HTML = (ROOT / "dashboard" / "dashboard.html").read_text()

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helper")


def _lift_any(name: str, src: str) -> str:
    """Lift a function body whether or not it is written with a leading ``export``."""
    for head in (f"export function {name}(", f"function {name}("):
        at = src.find(head)
        if at < 0:
            continue
        depth, j = 0, src.index("{", at)
        while j < len(src):
            if src[j] == "{":
                depth += 1
            elif src[j] == "}":
                depth -= 1
                if depth == 0:
                    body = src[at:j + 1]
                    return body[len("export "):] if body.startswith("export ") else body
            j += 1
    raise AssertionError(f"{name} not found")


def _node(harness: str):
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip())


def test_whatif_ticks_are_r_values_not_step_counts():
    wf = (STATIC / "whatif.js").read_text()
    witicks = _lift_any("wiTicks", wf)
    # domains chosen so the step is 0.5, 1, 2, 2.5, 5 and 10 in turn
    doms = [[-1, 1.5, 0.5], [-1, 2, 1], [-2, 6, 2], [-2.5, 5, 2.5], [-5, 10, 5], [-10, 20, 10]]
    harness = f"{witicks}\nconst D={json.dumps(doms)};console.log(JSON.stringify(D.map(([lo,hi,s])=>wiTicks(lo,hi,s))));"
    got = _node(harness)
    PLOT_PX = 240  # .wi-plot min-height on the phone
    for (lo, hi, step), ticks in zip(doms, got):
        assert ticks[0] == lo, (lo, hi, step, ticks)      # first tick = lo
        assert ticks[-1] == hi, (lo, hi, step, ticks)     # last tick = hi
        assert 0 in ticks, ticks                          # zero line shows
        for t in ticks:
            assert lo - 1e-9 <= t <= hi + 1e-9            # inside the domain
            assert abs(t / step - round(t / step)) < 1e-6  # a clean multiple of the step (an R value)
        for a, b in zip(ticks, ticks[1:]):
            assert abs((b - a) - step) < 1e-6             # evenly spaced by one step
        gap = PLOT_PX / (len(ticks) - 1) if len(ticks) > 1 else PLOT_PX
        assert gap >= 14, (step, len(ticks), gap)         # labels at least 14px apart


def test_losing_streak_warning_sign_kept_bullet_gone():
    detail = (STATIC / "detail.js").read_text()
    fn = _lift_any("streakRow", detail)
    stub = (
        "const isNum=x=>typeof x==='number'&&!Number.isNaN(x);"
        "const esc=x=>String(x==null?'':x);"
        "function streakHover(){return '';}"
    )
    harness = (
        f"{stub}\n{fn}\n"
        "const past=streakRow({ok:true,normal_up_to:3,current_run:5,past_normal:true,typical:1},true);"
        "const ok=streakRow({ok:true,normal_up_to:3,current_run:1,past_normal:false,typical:1},true);"
        "const few=streakRow({ok:false,current_run:0},true);"
        "console.log(JSON.stringify({past,ok,few}));"
    )
    r = _node(harness)
    # a streak past its normal length keeps the "!" warning icon
    assert '<span class="ck-ic">!</span>' in r["past"]
    # a normal streak, and the too-few case, show no icon at all (the bullet "•" is gone)
    assert "ck-ic" not in r["ok"]
    assert "\u2022" not in r["ok"] and "\u2022" not in r["past"] and "\u2022" not in r["few"]
    assert "ck-ic" not in r["few"]


def _closed_tails(reasons):
    src = (STATIC / "desk-v3.js").read_text()
    # lift the CLOSE_AT set and the closedTail function verbatim
    set_at = src.index("const CLOSE_AT = new Set(")
    set_end = src.index(");", set_at) + 2
    const_block = src[set_at:set_end]
    fn_at = src.index("export function closedTail(")
    depth, j = 0, src.index("{", fn_at)
    while True:
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                break
        j += 1
    fn = src[fn_at + len("export "):j + 1]
    harness = (
        f"{const_block}\n{fn}\n"
        f"const rs = {json.dumps(reasons)};\n"
        "console.log(JSON.stringify(rs.map(closedTail)));"
    )
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip())


def test_close_reasons_all_read_as_english():
    reasons = [
        "target", "stop", "signal exit",
        "the time limit ran out", "you closed it on the dashboard",
        "target hit at the exchange", "stop-loss hit at the exchange",
        "trailing stop hit at the exchange",
        "closed by this app", "closed elsewhere (someone)", "closed at the exchange",
        "",
    ]
    got = _closed_tails(reasons)
    expect = [
        " at target", " at stop", " at signal exit",
        ", the time limit ran out", ", you closed it on the dashboard",
        ", target hit at the exchange", ", stop-loss hit at the exchange",
        ", trailing stop hit at the exchange",
        " by this app", " elsewhere (someone)", " at the exchange",
        "",
    ]
    assert got == expect
    # the old bug: a clause glued on after "at"
    joined = " ".join(f"closed{t}" for t in got)
    assert "closed at you closed it on the dashboard" not in joined
    assert "closed at the time limit ran out" not in joined


def test_tw_table_labels_are_data_driven_not_positional():
    # No .tw/.twlab table may carry a POSITIONAL label (nth-child ::before content); such a rule leaked
    # the backtest column names into every other .tw table.
    assert ".twlab table td:nth-child(1)::before" not in HTML
    assert '.tw table td:nth-child(1)::before{content:"Opened"}' not in HTML
    # The single data-driven rule reads each cell's own header from data-label.
    assert ".twlab table td::before{content:attr(data-label)" in HTML

    detail = (STATIC / "detail.js").read_text()
    trading = (STATIC / "trading.js").read_text()
    # Every labelled table is marked .twlab and gives each cell a data-label.
    assert detail.count('class="tw twlab"') >= 2  # every-trade + walk-forward blocks
    assert 'data-label="Opened"' in detail and 'data-label="Block"' in detail
    assert 'class="tw twlab"><table><thead><tr><th>Market</th>' in trading  # positions table
    assert 'data-label="Market"' in trading and 'data-label="Liquidation"' in trading
    assert 'data-label="Limit"' in trading and 'data-label="Value"' in trading  # hard-limits table

    # The setup "recommended limits" table stays plain .tw (name / amount / explanation, no labels).
    assert 'class="tw"><table><thead><tr><th>Limit</th><th class="num">Recommended</th>' in trading
