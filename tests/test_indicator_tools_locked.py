"""The tools in the locked process that runs code nobody has read: they load there, give what they give here, and strategies built
from Library entries marked buildable pass the strict reading and run."""
import json
from pathlib import Path

import pytest

from dashboard import auto_draft, auto_gate, locked_code as lc, spec
from test_indicator_tools import calls, candles

pytestmark = pytest.mark.skipif(lc._wall() is None, reason="this system has no sandbox (macOS: sandbox-exec, Linux: bwrap)")
FACTS = json.loads((Path(__file__).resolve().parents[1] / "library" / "facts.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clean():
    lc.stop_all()
    yield
    lc.stop_all()


def locked(name, code):
    assert auto_gate.problems(code) == []
    auto_draft.place(name, f"---\nname: {name}\ntimeframe: 4h\nmarkets: [ZEPH]\nlookback: 300\nparams: {{}}\n---\n\nx\n", code)
    return spec.load_strategy(spec.user_dir() / name)


def test_the_tools_give_the_same_numbers_in_the_locked_process(strat_home):
    cs = candles(200)
    code = ("from dashboard.indicators import closes, hma, realised_vol, percentile_rank, supertrend, higher_candles, candle_patterns\n"
            "def generate(candles, params, position):\n    c = closes(candles)\n"
            "    got = [hma(c, 9)[-1], realised_vol(candles, 9, 'yang_zhang')[-1], percentile_rank(c, 30)[-1], supertrend(candles, 7, 2.0)[0][-1],\n"
            "           higher_candles(candles, 24)[-1]['close'], len(candle_patterns(candles))]\n"
            "    return {'action': 'hold', 'reason': ' '.join([str(x) for x in got])}\n")
    here = calls(cs)
    want = [here["hma"][-1], here["realised_vol"][4][-1], here["percentile_rank"][-1], here["supertrend"][0][-1],
            here["higher_candles"][-1]["close"], len(here["candle_patterns"])]
    assert locked("same-numbers", code).generate(cs, "flat")["reason"] == " ".join(map(str, want))


#: Library entry -> the rule of it, in the words of the gate. Each must have been called buildable with these helpers.
RULES = {
    "bollinger-squeeze": ("bollinger, keltner, closes", "c = closes(candles)\nm, up, lo = bollinger(c, 20, 2.0)\nk, ku, kl = keltner(candles, 20, 1.5)\n"
                          "was = up[-2] < ku[-2] and lo[-2] > kl[-2]\ngo = was and c[-1] > up[-1]"),
    "gartley": ("zigzag", "z = zigzag(candles, 3.0)\nif len(z) < 5:\n    return {'action': 'hold'}\nx, a, b, c, d = [p['price'] for p in z[-5:]]\n"
                "go = x < a and abs((a - b) / (a - x) - 0.618) < 0.05 and abs((a - d) / (a - x) - 0.786) < 0.05"),
    "asia-sweep-reversals": ("session_range", "s = session_range(candles, 0, 8)[-1]\ngo = s is not None and s['ago'] > 0 and candles[-1]['low'] < s['low'] "
                             "and candles[-1]['close'] > s['low']"),
    "rolling-liquidity-clusters-channel": ("highs, lows, closes", "body = [max(x['open'], x['close']) for x in candles[-50:]]\n"
                                           "wicks = sorted([h for h in highs(candles)[-50:] if h > max(body)])\ngo = bool(wicks) and closes(candles)[-1] > wicks[0] * 0.99"),
    "polynomial-regression": ("closes", "y = closes(candles)[-30:]\nn = len(y)\nx = [i - (n - 1) / 2 for i in range(n)]\ns2 = sum([v * v for v in x])\n"
                              "s4 = sum([v ** 4 for v in x])\nm = sum(y) / n\nb = sum([p * q for p, q in zip(x, y)]) / s2\n"
                              "q2 = sum([p * p * q for p, q in zip(x, y)])\na = (n * q2 - s2 * m * n) / (n * s4 - s2 * s2)\ngo = b + 2 * a * x[-1] > 0"),
    "turn-of-month-effects": ("calendar", "d = calendar(candles)[-1]\ngo = d['days_left'] <= 1 or d['day'] <= 3"),
    "laguerre-rsi": ("closes", "g, l0, l1, l2, l3 = 0.5, 0.0, 0.0, 0.0, 0.0\nfor v in closes(candles):\n    a = (1 - g) * v + g * l0\n    b = l0 - g * a + g * l1\n"
                     "    c = l1 - g * b + g * l2\n    d = l2 - g * c + g * l3\n    l0, l1, l2, l3 = a, b, c, d\n"
                     "up = max(l0 - l1, 0) + max(l1 - l2, 0) + max(l2 - l3, 0)\ndown = max(l1 - l0, 0) + max(l2 - l1, 0) + max(l3 - l2, 0)\n"
                     "go = up + down > 0 and up / (up + down) < 0.2"),
}


@pytest.mark.parametrize("slug", RULES)
def test_entries_called_buildable_really_run(strat_home, slug):
    names, body = RULES[slug]
    assert FACTS[slug]["buildable"]
    code = (f"from dashboard.indicators import {names}\n\n\ndef generate(candles, params, position):\n    if len(candles) < 60:\n"
            "        return {'action': 'hold'}\n" + "".join(f"    {line}\n" for line in body.split("\n"))
            + "    return {'action': 'long' if go else 'hold', 'reason': 'x'}\n")
    s = locked(f"try-{slug[:40]}", code)
    cs = candles(300, 8)
    assert {s.generate(cs[:k], "flat")["action"] for k in range(20, 301, 10)} <= {"long", "hold"}
