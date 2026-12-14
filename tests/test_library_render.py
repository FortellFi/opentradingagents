"""The Library view's client logic, run in node against the real library.js.

`node --check` proves the file parses; it cannot prove that switching kind clears the Source
filter, or that the Source control stays reachable once a source is selected. This inlines
the real module (imports stubbed) and exercises those two behaviours directly.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"),
                                reason="node is needed to run the page's render functions")


def module(name: str) -> str:
    src = (STATIC / f"{name}.js").read_text()
    src = re.sub(r"^import .*;$", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


HARNESS = """
const esc = s => String(s == null ? "" : s);
const setHTML = () => {};
const $ = () => null;                 // no page, so paintLibrary returns early
const getJSON = async () => ({kind: "indicators", total: 0, items: []});
const writeHash = () => {};
const S = {view: "library"};
const paint = () => {};
const qs = () => "";
const scrollTo = () => {};
const navigator = {};
const handlers = {};
const document = { addEventListener: (type, fn) => { handlers[type] = fn; } };

__LIBSRC__

function assert(cond, msg){ if(!cond){ console.error("FAIL: " + msg); process.exit(1); } }

// The Source control hides on a stock install (no community content, nothing selected)...
L.about = {sources: {indicators: {luxalgo: 856, community: 0}}};
L.kind = "indicators"; L.source = null;
assert(libSources() === "", "Source control should hide when no community items and no source set");

// ...but stays visible once a source is selected, even if that kind has no community items,
// so a filter that empties a kind can never strand the user with no way back to All.
L.source = "community";
assert(libSources().includes("data-libsource"), "Source control must stay visible when a source is active");

// Switching kind must clear the Source filter (reviewer's point): no unreachable empty state.
L.kind = "indicators"; L.source = "community"; L.family = "trend";
const ev = {target: {closest: () => ({dataset: {libkind: "concepts"}})}};
handlers.click(ev);
assert(L.source === null, "switching kind must reset L.source to null");
assert(L.kind === "concepts", "switching kind must update L.kind");

console.log("OK");
"""


def test_library_source_filter_behaviour():
    harness = HARNESS.replace("__LIBSRC__", module("library"))
    r = subprocess.run(["node", "--input-type=module", "-e", harness],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK" in r.stdout
