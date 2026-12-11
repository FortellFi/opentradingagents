"""The dashboard is ES modules with no build step, so nothing catches a typo before the
browser does. One syntax error stops that module and every button it wired goes dead.

Modules at least fail by name: an import that is not exported is an error naming the symbol
and the file, where the single script this replaced died silently in a paint frame.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "dashboard" / "dashboard.html"
STATIC = ROOT / "dashboard" / "static"
MODULES = sorted(STATIC.glob("*.js"))


def test_the_page_loads_one_module_and_nothing_inline():
    html = PAGE.read_text()
    assert '<script type="module" src="/static/app.js"></script>' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", html), \
        "the page has inline script again; it belongs in a module"
    assert "<body" in html


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to parse the modules")
@pytest.mark.parametrize("mod", MODULES, ids=lambda p: p.name)
def test_each_module_parses(mod):
    r = subprocess.run(["node", "--check", str(mod)], capture_output=True, text=True)
    assert r.returncode == 0, f"{mod.name} does not parse:\n{r.stderr}"


def test_every_import_resolves_to_something_the_other_module_exports():
    """The reason for the split. A name that is not exported is an error at load, naming the
    symbol and the file -- not a dead frame with nothing in the log."""
    exports = {}
    for m in MODULES:
        src = m.read_text()
        names = set()
        for decl in re.findall(r"^export (?:async function|function|class)\s+([A-Za-z_$][\w$]*)", src, re.M):
            names.add(decl)
        # "export const a = 1, b = 2;" declares both
        for line in re.findall(r"^export (?:const|let|var)\s+(.*)$", src, re.M):
            names.update(re.findall(r"(?:^|,)\s*([A-Za-z_$][\w$]*)\s*=", line))
        exports[m.name] = names
    problems = []
    for m in MODULES:
        for names, target in re.findall(r'^import \{([^}]*)\} from "\./([\w.]+)";', m.read_text(), re.M):
            for name in (n.strip() for n in names.split(",") if n.strip()):
                if name not in exports.get(target, set()):
                    problems.append(f"{m.name} imports {name} from {target}, which does not export it")
    assert not problems, "\n".join(problems)


def test_nothing_imports_a_module_that_is_not_there():
    missing = []
    for m in MODULES:
        for target in re.findall(r'from "\./([\w.]+)";', m.read_text()):
            if not (STATIC / target).exists():
                missing.append(f"{m.name} imports {target}, which does not exist")
    assert not missing, "\n".join(missing)


def test_no_two_rules_claim_the_same_selector():
    """Four bugs came from this. A new view reuses a class the old page already had -- .seg,
    .foot, .chips, .safe -- and both rules apply: a ring inside a ring, a legal footer's
    border on every card, 16px of padding around a chip row, a warning border on a
    reassurance box. None of it errors anywhere.

    Anything genuinely shared is listed here on purpose, so adding to the list is a decision
    rather than an accident."""
    import re
    from collections import Counter
    SHARED = {".row .sym"}
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))
    selectors = [x.strip() for x in re.findall(r"^([.#][\w.#\s,>:\[\]=-]*?)\{", css, re.M)]
    clashes = sorted(s for s, n in Counter(selectors).items() if n > 1 and s not in SHARED)
    assert not clashes, "defined twice, and both apply:\n  " + "\n  ".join(clashes)


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the function")
def test_the_rails_live_data_card_follows_the_connection(tmp_path):
    """The card was drawn with the shell and never written to: it said "Connecting…" under a
    green, pulsing dot for as long as the page was open, while the topbar said "Live"."""
    import json
    src = (STATIC / "feed.js").read_text()
    fn = re.search(r"^export function paintSideState\(.*?^}", src, re.S | re.M).group(0)
    harness = """
const els = {"#sideDot": {dataset: {s: "wait"}}, "#sideState": {textContent: "Connecting…"}};
const $ = q => els[q];
%s
const out = [];
for (const [s, txt, n] of [["wait", "Connecting…", 0], ["live", "Live", 3], ["live", "Live", 1],
                           ["idle", "Connected", 0], ["wait", "Market feed reconnecting…", 2]]) {
  paintSideState(s, txt, n);
  out.push([els["#sideDot"].dataset.s, els["#sideState"].textContent]);
}
console.log(JSON.stringify(out));
""" % fn.replace("export ", "", 1)
    f = tmp_path / "side.js"
    f.write_text(harness)
    r = subprocess.run(["node", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [
        ["wait", "Connecting…"], ["live", "Streaming 3 markets"], ["live", "Streaming 1 market"],
        ["idle", "Connected"], ["wait", "Market feed reconnecting…"]]
    assert "paintSideState(s, txt" in src, "paintClock no longer feeds the rail's card"
