"""The live strip moves at one constant speed whatever its length.

The loop time is set from the measured segment width, so a longer row of watched strategies gives a
longer loop time, not a faster scroll. These tests run the page's real ``tsStripDuration`` (and its
``TS_PX_PER_SEC`` constant) in node, so the on-screen pixels-per-second stays constant across a short
and a long strip, and a renamed knob breaks the test rather than only the live page.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the helper")


def _lift(name: str, src: str) -> str:
    at = src.index(f"export function {name}(")
    depth, j = 0, src.index("{", at)
    while j < len(src):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[at + len("export "):j + 1]
        j += 1
    raise AssertionError(f"{name} never closes")


def _speed(width: float) -> float:
    """pixels per second the page would scroll for a segment of the given width."""
    feed = (STATIC / "feed.js").read_text()
    const = re.search(r"export const TS_PX_PER_SEC = \d+;", feed).group(0)[len("export "):]
    fn = _lift("tsStripDuration", feed)
    harness = (
        f"{const}\n{fn}\n"
        f"const dur = tsStripDuration({width});\n"
        "const secs = parseFloat(dur);\n"
        f"console.log({width} / secs);\n"
    )
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return float(p.stdout.strip())


def test_speed_is_constant_whatever_the_length():
    # a short strip (a few items) and a long one (many watched strategies) scroll at the same pace,
    # within rounding of the 2-decimal duration string the page writes.
    short, long = _speed(500), _speed(2600)
    assert abs(short - 40) < 1.0
    assert abs(long - 40) < 1.0
    assert abs(short - long) < 1.0


def test_a_wider_strip_gets_a_longer_loop_not_a_faster_one():
    feed = (STATIC / "feed.js").read_text()
    const = re.search(r"export const TS_PX_PER_SEC = \d+;", feed).group(0)[len("export "):]
    fn = _lift("tsStripDuration", feed)
    harness = f"{const}\n{fn}\nconsole.log(JSON.stringify([tsStripDuration(600), tsStripDuration(1800)]));"
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    import json
    a, b = json.loads(p.stdout.strip())
    assert parse_s(b) > parse_s(a)                       # three times the width, about three times the time
    assert abs(parse_s(b) / parse_s(a) - 3) < 0.1


def parse_s(v: str) -> float:
    return float(str(v).rstrip("s"))


def _phase(current_ms, old_dur_ms, new_dur_ms):
    feed = (STATIC / "feed.js").read_text()
    fn = _lift("tsPhasedTime", feed)
    harness = f"{fn}\nconsole.log(JSON.stringify(tsPhasedTime({current_ms},{old_dur_ms},{new_dur_ms})));"
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    import json
    return json.loads(p.stdout.strip())


def test_changing_duration_preserves_the_phase_after_a_long_run():
    # an hour into a short loop, then the segment grows a few px (loop 21.80s -> 21.93s). The
    # restored current-time must leave the within-loop progress identical, so the strip does not jump.
    old_ms, new_ms = 21800.0, 21930.0
    cur = 3600_000.0 + 7000.0            # about an hour in, part-way through a loop
    out = _phase(cur, old_ms, new_ms)
    before = (cur % old_ms) / old_ms
    after = (out % new_ms) / new_ms
    assert abs(after - before) < 1e-9    # same phase, so translateX moves only with the width, not a jump


def test_phased_time_falls_back_to_null_on_bad_input():
    assert _phase(0, 0, 1000) is None        # no old duration
    assert _phase(1000, 1000, 0) is None     # no new duration


def test_zero_or_missing_width_gives_no_duration():
    # with nothing to measure the page writes no inline duration and keeps the CSS fallback
    assert _lift  # keep flake8 quiet about the import path
    feed = (STATIC / "feed.js").read_text()
    const = re.search(r"export const TS_PX_PER_SEC = \d+;", feed).group(0)[len("export "):]
    fn = _lift("tsStripDuration", feed)
    harness = f"{const}\n{fn}\nconsole.log(JSON.stringify([tsStripDuration(0), tsStripDuration(NaN)]));"
    p = subprocess.run(["node", "--input-type=module", "-e", harness], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    import json
    assert json.loads(p.stdout.strip()) == ["", ""]
