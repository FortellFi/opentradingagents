"""The chat panel renders agent text as escaped text with only safe minimal formatting: no raw
HTML, no script, and links only for http(s) with rel=noopener and the full address shown."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHAT_JS = ROOT / "dashboard" / "static" / "chat.js"


def _fn(name: str) -> str:
    src = CHAT_JS.read_text()
    m = re.search(r"^function %s\(.*?^\}" % re.escape(name), src, re.S | re.M)
    assert m, f"{name} not found"
    return m.group(0)


def _renderer() -> str:
    """The whole self-contained renderer region, which node can run with no DOM."""
    src = CHAT_JS.read_text()
    m = re.search(r"/\* RENDERER:START.*?/\* RENDERER:END \*/", src, re.S)
    assert m, "renderer block not found"
    return _fn("acEsc") + "\n" + m.group(0)


def _run_format(cases):
    harness = _renderer() + "\nconsole.log(JSON.stringify(%s.map(acFormat)));" % json.dumps(cases)
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_agent_text_is_escaped_and_only_safe_formatting_survives():
    out = _run_format([
        "<img src=x onerror=alert(1)>",
        "<script>alert(1)</script>",
        "**bold** and `code` and plain",
        "line one\nline two\n\npara two",
        "see https://example.com/a?b=c for more",
        "javascript:alert(1) not a link",
        "a <b>raw</b> tag",
    ])
    joined = "".join(out)
    # no real tag from the input survives: the dangerous ones are escaped to &lt;...
    assert "<script" not in joined and "<img" not in joined
    assert 'href="javascript' not in joined   # no javascript: link is ever produced
    # the image/script/raw tags are shown as text, escaped
    assert "&lt;img" in out[0] and "&lt;script" in out[1]
    assert "&lt;b&gt;raw&lt;/b&gt;" in out[6]
    # bold and code become their safe tags; plain text stays
    assert "<b>bold</b>" in out[2] and "<code>code</code>" in out[2]
    # newlines and paragraphs
    assert "<br>" in out[3] and out[3].count("<p>") == 2
    # an http(s) link is linked, with rel=noopener and the full address visible
    assert 'href="https://example.com/a?b=c"' in out[4]
    assert "rel=\"noopener" in out[4] and "https://example.com/a?b=c</a>" in out[4]


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_rich_markdown_subset_renders_and_stays_safe():
    out = _run_format([
        "# Title\n## Sub\ntext",                                   # 0 headings
        "- a\n- b\n  - nested\n- c",                               # 1 nested list
        "1. one\n2. two",                                          # 2 ordered
        "| Strat | PnL |\n|---|---:|\n| A | +$10.00 |\n| B | -$4.50 |",  # 3 table
        "```\nconst x=1;\n<script>bad</script>\n```",              # 4 code block
        "> quoted **bold**\n> more",                              # 5 blockquote
        "[Open Positions](#positions) then [go](#bad target)",    # 6 in-page links
        "**+$5.00** up and **-$3.00** down and **12%** flat",     # 7 signed colours
        "a\n\nb\n\nc",                                            # 8 paragraphs
    ])
    # headings become small h3/h4, not h1
    assert "<h3" in out[0] and "<h4" in out[0] and "<h1" not in out[0]
    # nested list is one level deep inside the parent list
    assert out[1].count("<ul") == 2 and "sub" in out[1]
    assert out[2].startswith("<ol")
    # table is wrapped so it can scroll, with a right-aligned numeric column
    assert 'class="actable"' in out[3] and "al-right" in out[3] and "+$10.00" in out[3]
    # code block keeps a copy button and escapes its contents
    assert "accopytxt" in out[4] and "&lt;script&gt;" in out[4] and "<script" not in out[4]
    assert "<blockquote" in out[5] and "<b>bold</b>" in out[5]
    # a valid in-page link becomes a nav button; an invalid target is shown as plain text
    assert 'data-acnav="positions"' in out[6] and "data-acnav=\"bad" not in out[6]
    # signed money is coloured; an unsigned percent is left neutral
    assert 'acsign pos' in out[7] and 'acsign neg' in out[7] and out[7].count("acsign") == 2
    assert out[8].count("<p>") == 3


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_hostile_input_is_safe_and_does_not_hang():
    # these must each return quickly and never produce an executable tag or bad scheme
    hostile = [
        "*" * 60000,
        "`" * 40000,
        "a" * 300000,
        ("|x" * 6000) + "\n|---|\n" + ("|y" * 6000),      # a table with thousands of cells
        "**" * 20000 + "x",
        "[" * 20000 + "](" * 20000,
        "> " * 10000 + "deep",
        "[a](javascript:alert(1)) [b](data:text/html,x) [c](file:///etc/passwd)",
        "[good.com](https://evil.example/phish)",          # spoofed link text
        "https://ok.example/path\u0000<script>",           # a NUL and a tag
    ]
    harness = _renderer() + """
const t = Date.now();
const out = %s.map(acFormat);
console.log(JSON.stringify({ms: Date.now() - t, joined: out.join("\\n")}));
""" % json.dumps(hostile)
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)
    assert res["ms"] < 4000, f"renderer too slow on hostile input: {res['ms']}ms"
    j = res["joined"]
    # never an executable tag or a dangerous scheme, however the input was shaped
    for bad in ("<script", "<img", "javascript:", "data:text", "file://", "\x00"):
        assert bad not in j, f"hostile output leaked {bad!r}"
    # the spoofed link shows its real https target, not the misleading text
    assert "https://evil.example/phish" in j


# a small whitelist tag-balance check, so fuzz output is well-formed and only safe tags appear
_VOID = {"br", "hr", "rect", "path", "circle", "line", "polyline", "polygon"}
_TAG_OK = _VOID | {"p", "b", "i", "code", "a", "h3", "h4", "h5", "ul", "ol", "li", "blockquote",
                   "span", "div", "table", "thead", "tbody", "tr", "th", "td", "pre", "button",
                   "svg", "time"}


def _assert_balanced_whitelisted(html):
    stack = []
    for m in re.finditer(r"<(/?)([a-z0-9]+)([^>]*?)(/?)>", html):
        closing, name, _attrs, selfclose = m.group(1), m.group(2), m.group(3), m.group(4)
        assert name in _TAG_OK, f"unexpected tag <{name}> in {html[:120]!r}"
        if name in _VOID or selfclose:
            continue
        if closing:
            assert stack and stack[-1] == name, f"unbalanced </{name}> in {html[:120]!r}"
            stack.pop()
        else:
            stack.append(name)
    assert not stack, f"tags left open {stack} in {html[:120]!r}"


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_renderer_never_stalls_and_fuzz_is_balanced():
    # the two shapes that used to strand the paragraph loop (a block-ending predicate that did not
    # match the block-starting one): a hash with a leading space, and a pipe row above a divider
    _run_format([" # not a heading", "a|b\n---\nc", ">", "```", "- \n- ", "|\n|-|\n|"])
    harness = _renderer() + r"""
const C = "#*_-`>|[]()". split("");
const SP = [" ", "\n", "\t", "x", "1", "$", "%", "+"];
function rnd(n){ let s=""; for(let i=0;i<n;i++){ const p=Math.random(); s += p<0.6 ? C[(Math.random()*C.length)|0] : SP[(Math.random()*SP.length)|0]; } return s; }
const t = Date.now(); const outs = [];
for (let n=0;n<3000;n++){ outs.push(acFormat(rnd(1 + ((Math.random()*80)|0)))); }
console.log(JSON.stringify({ms: Date.now()-t, outs}));
"""
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)
    assert res["ms"] < 4000, f"fuzz too slow: {res['ms']}ms"      # would hang forever before the fix
    for html in res["outs"]:
        _assert_balanced_whitelisted(html)


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_labelled_link_shows_real_host_and_hidden_chars_are_stripped():
    out = _run_format([
        "[totally safe](https://evil.example/a)",                      # 0 label -> host shown
        "see https://plain.example/x here",                            # 1 bare url -> no host suffix
        "[go\u200bod](https://evil.example/\u202emoc.doog)",          # 2 zero-width + RTL in label
        "normal \u200b\u202e text",                                    # 3 hidden chars in plain text
    ])
    # a labelled link always shows the real host in quiet text beside the label
    assert 'class="achost">(evil.example)' in out[0]
    # a bare auto-link needs no host suffix (the text already is the address)
    assert "achost" not in out[1]
    # zero-width and direction characters never survive into the output
    for bad in ("\u200b", "\u202e", "\u200e", "\ufeff"):
        assert bad not in "".join(out)
    assert 'class="achost">(evil.example)' in out[2]


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_link_address_is_parsed_strictly():
    out = _run_format([
        "[a](https://user:pass@evil.example/x)",     # 0 credentials in authority -> not a link
        "[b](https://evil.example\\@good.example)",  # 1 backslash in authority -> not a link
        "[c](http://plain.example/x)",               # 2 not https -> not a link
        "[d](https://xn--e1afmkfd.example/x)",       # 3 punycode host kept as xn--
        "[e](https://good.example/ok)",              # 4 a clean https link
    ])
    assert "<a " not in out[0] and "pass@" not in out[0]
    assert "<a " not in out[1]
    assert "<a " not in out[2] and "http://plain" not in out[2]
    assert "<a " in out[3] and "xn--e1afmkfd.example" in out[3]
    assert 'href="https://good.example/ok"' in out[4]


def _anchor_text(html):
    """the visible text inside the first <a>...</a>, tags stripped."""
    m = re.search(r"<a\b[^>]*>(.*?)</a>", html, re.S)
    assert m, f"no anchor in {html[:120]!r}"
    return re.sub(r"<[^>]+>", "", m.group(1))


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_no_regex_backtracks_on_huge_hostile_lines():
    # each line is 100k characters that keep a greedy matcher busy, then end in a character that
    # makes the match fail; a linear matcher finishes all of them fast
    # build the giant strings inside node (too long to pass on the command line)
    harness = _renderer() + r"""
const N = 100000, R = (s, n) => s.repeat(n);
const hostile = [
  R("|", N) + "x", R("-", N) + "|", R("|-", N/2) + "x", R("| :-", N/4) + "y",
  R("*", N) + "a", R("`", N) + "b", R("[", N) + "c", R("](", N/2) + "d",
  R(" ", N) + "#x", R("_", N) + "z", R("- ", N/2) + "q",
];
const t = Date.now();
hostile.forEach(acFormat);
// also drive the number-colouring path with a long signed-looking digit run in a table cell
acFormat("| x |\n|--:|\n| +" + R("1", N) + "! |");
acFormat("**+" + R("1", N) + "!**");
console.log(JSON.stringify({ms: Date.now() - t}));
"""
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["ms"] < 2500


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_hidden_chars_stripped_inside_code_table_and_quote():
    out = _run_format([
        "```\nco\u200bde\u202ehere\n```",                       # 0 inside a code block
        "| a\u200bb | c\u061cd |\n|---|---|\n| 1 | 2 |",        # 1 inside table header cells
        "> qu\u200bote\u2066d",                                  # 2 inside a quote
        "plain\u200b\u061c\u2066 text",                          # 3 plain
    ])
    for bad in ("\u200b", "\u202e", "\u061c", "\u2066", "\ufeff", "\u200e"):
        assert bad not in "".join(out), f"hidden char {bad!r} survived"


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_bare_link_shows_parsed_address_and_labelled_spoof_shows_real():
    out = _run_format([
        "visit https://EXAMPLE.com/A then stop",                 # 0 bare: host lowercased by the parser
        "look https://xn--e1afmkfd.example/p here",              # 1 bare: punycode host kept
        "[https://good.example/safe](https://evil.example/x)",  # 2 labelled spoof -> show real
        "[Read the docs](https://docs.example/guide)",          # 3 labelled, plain label kept
    ])
    # a bare link's visible text is the parsed address, not the raw typed text
    assert _anchor_text(out[0]) == "https://example.com/A"
    assert _anchor_text(out[1]) == "https://xn--e1afmkfd.example/p"
    # a label that reads as an address to another host is replaced by the real address
    assert _anchor_text(out[2]) == "https://evil.example/x"
    assert "achost" in out[2] and "evil.example" in out[2]
    # an ordinary label is kept, with the real host shown beside it
    assert _anchor_text(out[3]) == "Read the docs"
    assert 'class="achost">(docs.example)' in out[3]


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_the_three_states_have_distinct_words():
    src = CHAT_JS.read_text()
    m = re.search(r"const AC_STATE = \{.*?\n\};", src, re.S)
    assert m
    harness = m.group(0) + "\nconsole.log(JSON.stringify(Object.fromEntries(Object.entries(AC_STATE).map(([k,v])=>[k,v.word]))));"
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    words = json.loads(r.stdout)
    assert words == {"listening": "Listening", "working": "Working", "not_listening": "Not listening"}


def test_the_panel_never_covers_an_open_window():
    """Stop all trading asks once more in a .modal: that question must be above the chat."""
    css = (ROOT / "dashboard" / "static" / "chat.css").read_text()
    page = (ROOT / "dashboard" / "dashboard.html").read_text()
    windows = [int(re.search(r"^%s\{[^}]*z-index:(\d+)" % re.escape(w), page, re.M).group(1)) for w in (".modal", ".cxwrap")]
    mine = [int(z) for z in re.findall(r"\.ask(?:panel|fab)\{[^}]*?z-index:(\d+)", css)]
    assert len(mine) == 2 and max(mine) < min(windows)


def test_the_panel_is_loaded_once():
    """Two addresses for one module are two panels, and both answer a click."""
    users = [f.name for f in (ROOT / "dashboard" / "static").glob("*.js") if "./chat.js" in f.read_text()]
    assert users == ["live.js"]


@pytest.mark.skipif(not shutil.which("node"), reason="node is needed to run the renderer")
def test_the_header_and_each_reply_show_the_right_agent():
    """The agent listening now shows its logo and proper name; nobody or an unknown agent the neutral robot.
    A reply keeps the logo of the agent that wrote it, whoever listens now."""
    marks = (ROOT / "dashboard" / "static" / "agentmarks.js").read_text()
    marks = re.sub(r"^export ", "", re.sub(r"^import .*;$", "", marks, flags=re.M), flags=re.M)
    fns = "\n".join(_fn(n) for n in ("acBrand", "acReplyMark", "acPaintHeader", "acReplyHtml"))
    src = CHAT_JS.read_text()
    fns += "\n" + re.search(r"^function acEsc\(.*?\n.*$", src, re.M).group(0) + "\n" + re.search(r"^function acLabelOk\(.*$", src, re.M).group(0)
    harness = "const esc = s => String(s);\n" + marks + "\n" + fns + """
let hd, acData, acLastHead = "", acSettings = false;
const acEl = id => id === "acHd" ? hd : null, acStateInfo = () => ({cls: "", word: "", note: ""}), acPermSummary = () => "";
const acFormat = t => t, acAbs = () => "", acAgo = () => "", acCopyIcon = () => "", acToggleSettings = () => {}, acToggle = () => {};
const head = s => { hd = {innerHTML: ""}; acLastHead = ""; acData = {summary: s}; acPaintHeader(); return hd.innerHTML; };
console.log(JSON.stringify({
  known: head({state: "listening", agent: "claude-code"}), work: head({state: "working", agent: "codex"}),
  other: head({state: "listening", agent: "sample-agent"}), away: head({state: "not_listening", agent: "claude-code"}),
  hostile: head({state: "listening", agent: "claude<img>"}),
  mine: acReplyHtml({id: "1", text: "x", agent: "codex"}), plain: acReplyHtml({id: "2", text: "x"}),
  openai: SI_OPENAI, claude: SI_CLAUDE, robot: LOGO_AGENT}));"""
    r = subprocess.run(["node", "-"], input=harness, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["claude"] in o["known"] and '<span class="ses">Claude Code</span>' in o["known"]
    assert o["openai"] in o["work"] and '<span class="ses">Codex</span>' in o["work"]
    for k in ("other", "away", "hostile"):
        assert "ask-av-brand" not in o[k] and '<rect x="5" y="8"' in o[k], k
    assert '<span class="ses">Claude Code</span>' in o["away"]
    assert '<span class="ses">sample-agent</span>' in o["other"] and "<img" not in o["hostile"]
    # the last header had another agent listening: the reply still shows its own writer
    assert o["openai"] in o["mine"] and 'aria-label="Codex"' in o["mine"]
    assert o["robot"] in o["plain"] and "Your agent" in o["plain"]
