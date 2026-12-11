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
    exports = _exports()
    problems = []
    for m in MODULES:
        for names, target in re.findall(r'^import \{([^}]*)\} from "\./([\w.]+)";', m.read_text(), re.M):
            for name in (n.strip() for n in names.split(",") if n.strip()):
                if name not in exports.get(target, set()):
                    problems.append(f"{m.name} imports {name} from {target}, which does not export it")
    assert not problems, "\n".join(problems)


def _exports():
    out = {}
    for m in MODULES:
        src = m.read_text()
        names = set(re.findall(r"^export (?:async function|function|class)\s+([A-Za-z_$][\w$]*)", src, re.M))
        # "export const a = 1, b = 2;" declares both
        for line in re.findall(r"^export (?:const|let|var)\s+(.*)$", src, re.M):
            names.update(re.findall(r"(?:^|,)\s*([A-Za-z_$][\w$]*)\s*=", line))
        out[m.name] = names
    return out


def _code_only(src: str) -> str:
    """Drop comments, so a name mentioned in prose does not count as a use. Strings stay:
    the bug this guards against was a call inside a template literal's ${...}."""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"(^|[^:\\])//[^\n]*", r"\1", src, flags=re.M)


def test_every_shared_name_a_module_uses_is_imported_there():
    """Splitting one script into modules left three helpers used where they were no longer
    in scope: actCls in the signal feed and the activity table, esc and cls in state.js.
    Each is a ReferenceError at render time. The first blanked the whole Desk as soon as
    any signal had been logged; the second blanked Connections -> Overview. Nothing in the
    suite saw it, because the render harness inlines every module into one scope.

    So: a name another module exports, used here, must be imported or declared here."""
    exports = _exports()
    owner = {}
    for mod, names in exports.items():
        for name in names:
            owner.setdefault(name, mod)
    problems = []
    for m in MODULES:
        src = m.read_text()
        imported = set()
        for names in re.findall(r"^import \{([^}]*)\} from", src, re.M):
            imported.update(n.strip().split(" as ")[-1] for n in names.split(",") if n.strip())
        local = set(re.findall(r"\b(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)", src))
        # parameters, so a callback argument that shadows an export is not reported
        for params in re.findall(r"\(([^()]*)\)\s*=>|function\s*[\w$]*\s*\(([^()]*)\)", src):
            for p in ",".join(params).split(","):
                p = p.strip().split("=")[0].strip().lstrip(".")
                if re.fullmatch(r"[A-Za-z_$][\w$]*", p):
                    local.add(p)
        local.update(re.findall(r"(?<![\w$.])([A-Za-z_$][\w$]*)\s*=>", src))
        code = re.sub(r"^import .*$", "", _code_only(src), flags=re.M)
        for name, mod in owner.items():
            if mod == m.name or name in imported or name in local or name in exports[m.name]:
                continue
            if re.search(rf"(?<![\w$.]){re.escape(name)}\s*\(", code):
                problems.append(f"{m.name} calls {name}() but does not import it from {mod}")
    assert not problems, "\n".join(sorted(problems))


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


def test_no_new_view_borrows_a_class_the_old_page_owns():
    """The fifth collision, and the one the duplicate-selector test cannot see: `.in` and
    `.indcard .in` are two different selectors, each defined once, and both apply.

    `.in` is the Connections form's input -- 28px tall, bordered, capped at 320px. The
    Library's card used it for its text block, so the text was capped at 320px inside a
    wider card, with a border around it, while the thumbnail above ran the full width. It
    read as the image overflowing the card. `.lv` leaked the other way: the Desk's live row
    is a grid with padding and a border, and the signal feed uses `.lv` for its stop and
    target line.

    Only unscoped rules leak -- `.bad` inside `.dbtn.bad` cannot reach anything else -- so
    that is what this looks for.

    Shared-on-purpose classes are the exception: Connections was redrawn in the Desk's
    vocabulary, and the connect form borrows the profile's money field rather than growing a
    second one. The same control looking the same on both pages is the point, not a leak.
    """
    SHARED_ON_PURPOSE = {"dcard", "dhead", "dbody", "dbtn", "dtag", "dnote", "dempty", "guard",
                         "hero", "lead", "steps3", "jar", "money"}
    import re
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", PAGE.read_text(), re.S))

    def classes(name):
        out = set()
        for attr in re.findall(r'class="([^"${}]*)"', (STATIC / name).read_text()):
            out.update(c for c in attr.split() if c)
        return out

    def leaks(cls):
        """True when some rule selects this class with no ancestor to hold it in."""
        return bool(re.search(r"(?m)^\.%s(?:[:.\[][^\s,{]*)?\s*[,{]" % re.escape(cls), css))

    old = classes("trading.js") | classes("feed.js") | classes("alerts.js")
    new = {}
    for view in ("desk.js", "library.js", "profile.js"):
        for c in sorted(classes(view) & old - SHARED_ON_PURPOSE):
            if leaks(c):
                new.setdefault(c, []).append(view)
    assert not new, "classes the older page already owns, with a rule that reaches them:\n  " + \
        "\n  ".join(f".{c} -- also used by {', '.join(v)}" for c, v in new.items())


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


def test_every_view_a_module_can_switch_to_exists_on_the_page():
    """Desk 2 removed the "active" view but three places still set S.view = "active": every
    <main> was then hidden and the user saw a blank page under the topbar."""
    html = PAGE.read_text()
    views = set(re.findall(r'<main[^>]*\bid="v-([\w-]+)"', html))
    used = set(re.findall(r'data-view="([\w-]+)"', html))
    for m in MODULES:
        src = m.read_text()
        used.update(re.findall(r'S\.view\s*=\s*"([\w-]+)"', src))
        used.update(re.findall(r'data-view="([\w-]+)"', src))
    missing = sorted(used - views)
    assert not missing, f"views set in code with no <main id=v-...> on the page: {missing}"


def test_module_urls_change_when_a_module_changes():
    """no-store should be enough, and was not in practice: a stale module left the Desk
    showing the empty-desk hero to somebody with strategies, and "have you reloaded?" is not
    a thing a user should ever have to answer. Every relative import carries the newest
    module's stamp, so one edited file changes the URL of everything that reaches it."""
    from dashboard import dashboard as dash
    stamp = dash._static_stamp()
    assert stamp.isdigit() and int(stamp) > 0
    stamped = dash._stamp_imports((STATIC / "app.js").read_text()).decode()
    imports = re.findall(r'from "(\./[^"]+)"', stamped)
    assert imports, "app.js imports nothing"
    assert all(f"?v={stamp}" in i for i in imports), imports
    # and the page's own entry point, which is the one nothing else can stamp
    page = PAGE.read_text()
    assert 'src="/static/app.js"' in page   # stamped when served, plain on disk


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to render the modules")
def test_the_connection_cards_render():
    """Parsing proves nothing about what a card SAYS. A connection card is the only place
    the page states whether an exchange spends real money, so that line and the loss floor
    get rendered and read back. The script lifts the two renderers out of trading.js."""
    r = subprocess.run(["node", str(ROOT / "tests" / "connections_render.mjs")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
