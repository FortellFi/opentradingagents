"""The shared model picker panel (dashboard/static/modelpick.js), rendered in node against the shape
/api/model-list serves. No network, no real DOM: the page's own mpBody runs over a fixture catalog.
Proves the panel shows the default ("Whatever my agent uses"), the "Used here before" section, each
company with its newest few and a "Show all", the Claude alias note ("follows new versions"), that a
search filters and an unlisted name offers "Use "…"", that an unloaded list says so, and that a
hostile model name is escaped."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's render function")


def _module(name):
    src = re.sub(r"^import .*;$", "", (STATIC / f"{name}.js").read_text(), flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def _cat():
    anth = [{"id": "opus", "name": "Newest Opus", "created": 99, "alias": True, "resolves": "Claude Opus 5.6"}]
    anth += [{"id": f"claude-opus-5-{n}", "name": f"Claude Opus 5.{n}", "created": 90 - n,
              "alias": False, "resolves": None, "used_here": n == 6} for n in range(6, -1, -1)]
    openai = [{"id": "gpt-6-sol", "name": "GPT-6 Sol", "created": 50, "alias": False, "resolves": None, "used_here": False}]
    return {"groups": [
        {"company": "Anthropic", "vendor": "anthropic", "here": 1, "newest": 99, "count": len(anth), "models": anth},
        {"company": "OpenAI", "vendor": "openai", "here": 0, "newest": 50, "count": 1, "models": openai},
    ], "fetched_at": 1700000000, "stale": False, "refreshing": False, "could_not_load": False, "note": ""}


HARNESS = """
const pop = {innerHTML: "", hidden: true, classList: {toggle(){}}, style: {},
  querySelectorAll: () => [], getBoundingClientRect: () => ({height: 10})};
const document = {getElementById: () => pop, createElement: () => pop, body: {appendChild: () => {}},
  querySelector: () => null, addEventListener: () => {}};
__UTIL__
const getJSON = async () => ({});
__MP__
mpRegister("f", {filter: "x"});
mpCat("f".filter);
MP.cats["x"] = {loading: false, data: __CAT__, err: null, pollT: 0};
MP.reg["f"].filter = "x";
MP.open = "f";
MP.search = __SEARCH__;
__EXTRA__
process.stdout.write(mpBody());
"""


def _run(search="", cat=None, extra=""):
    js = (HARNESS.replace("__UTIL__", _module("util"))
          .replace("__MP__", _module("agentmarks") + "\n" + _module("modelpick"))
          .replace("__CAT__", json.dumps(_cat() if cat is None else cat))
          .replace("__SEARCH__", json.dumps(search))
          .replace("__EXTRA__", extra))
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_default_first_and_companies_shown():
    out = _run()
    assert "Whatever my agent uses" in out and 'data-mp-pick=""' in out
    assert "Anthropic" in out and "OpenAI" in out
    assert 'data-mp-pick="claude-opus-5-6"' in out


def test_used_here_before_section():
    out = _run()
    assert "Used here before" in out
    # the used model appears both in its section and in its company group
    assert out.count('data-mp-pick="claude-opus-5-6"') >= 2


def test_alias_shows_it_moves_to_new_versions():
    out = _run()
    assert 'data-mp-pick="opus"' in out
    assert "moves to new versions by itself" in out and "now Claude Opus 5.6" in out
    assert "·" not in out                      # no middle dots anywhere


def test_company_chips_and_current_check():
    out = _run()
    assert 'data-mp-co=""' in out and ">All<" in out       # the All chip
    assert 'data-mp-co="anthropic"' in out                 # a company chip
    # the default is the current choice (field value empty), so it carries the check mark
    assert "mp-check" in out


def test_show_all_when_more_than_a_few():
    out = _run()
    assert "Show all" in out and 'data-mp-all="anthropic"' in out


def test_search_filters_to_matches():
    out = _run(search="sonnet")
    assert "gpt-6-sol" not in out          # no OpenAI match
    out2 = _run(search="gpt")
    assert 'data-mp-pick="gpt-6-sol"' in out2


def test_an_unlisted_name_offers_use_it():
    out = _run(search="my-own-model")
    assert 'Use &quot;my-own-model&quot;' in out or 'Use "my-own-model"' in out
    assert 'data-mp-pick="my-own-model"' in out


def test_list_not_loaded_says_so():
    cat = {"groups": [], "fetched_at": None, "stale": True, "refreshing": False,
           "could_not_load": True, "note": "The model list could not be loaded, so type the model your agent uses."}
    out = _run(cat=cat)
    assert "could not be loaded" in out


def test_hostile_model_name_is_escaped():
    cat = _cat()
    cat["groups"][1]["models"][0]["name"] = "<script>alert(1)</script>"
    out = _run(cat=cat)
    assert "<script>alert(1)</script>" not in out
    assert "&lt;script&gt;" in out


def test_a_repaint_of_the_page_does_not_send_the_panel_to_the_corner():
    """The button that was pressed is replaced by a repaint while the person types: the panel finds the
    new one. When the field is gone from the page, the panel closes."""
    js = """
const box = {innerHTML: "", hidden: true, classList: {toggle(){}, remove(){}}, style: {}, offsetHeight: 300,
  querySelectorAll: () => [], getBoundingClientRect: () => ({height: 300})};
let onPage = [];
const document = {getElementById: () => box, createElement: () => box, body: {appendChild: () => {}},
  querySelector: () => null, addEventListener: () => {}, querySelectorAll: () => onPage};
const window = {innerWidth: 1440, innerHeight: 900, scrollX: 0, scrollY: 0, addEventListener: () => {}};
const button = (left, connected) => ({isConnected: connected, dataset: {mpOpen: "f"}, focus(){},
  getBoundingClientRect: () => connected ? {left, top: 100, bottom: 130, width: 400} : {left: 0, top: 0, bottom: 0, width: 0}});
""" + _module("util") + "\nconst getJSON = async () => ({});\n" + _module("agentmarks") + "\n" + _module("modelpick") + """
mpRegister("f", {});
MP.cats["_all"] = {loading: false, data: """ + json.dumps(_cat()) + """, err: null, pollT: 0};
MP.open = "f"; MP.anchor = button(700, true); mpPaint();
const out = [box.style.left];
MP.anchor.isConnected = false; onPage = [button(700, true)];
MP.search = "opus"; mpPaint(); out.push(box.style.left, box.style.top);
MP.anchor.isConnected = false; onPage = [];
mpPaint(); out.push(MP.open, box.hidden);
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["700px", "700px", "136px", None, True]


def _cat_makers():
    """A catalog of the makers the marks module knows, so the chips and rows show each one's own mark."""
    def one(v, co, mid):
        return {"company": co, "vendor": v, "here": 0, "newest": 1, "count": 1,
                "models": [{"id": mid, "name": co + " One", "created": 1, "alias": False, "resolves": None, "used_here": False}]}
    return {"groups": [one("anthropic", "Anthropic", "anthropic/claude-x"), one("openai", "OpenAI", "openai/gpt-x"),
                       one("google", "Google", "google/gemini-x"), one("x-ai", "xAI", "x-ai/grok-x"),
                       one("qwen", "Qwen", "qwen/qwen-x"), one("mistral", "Mistral", "mistral/mistral-x"),
                       one("deepseek", "DeepSeek", "deepseek/deepseek-x")],
            "fetched_at": 1700000000, "stale": False, "refreshing": False, "could_not_load": False, "note": ""}


def test_company_chips_and_model_rows_carry_the_makers_mark():
    """Every company chip and model row shows its maker's own mark, never the neutral one."""
    html = _run(cat=_cat_makers(), extra="MP.more = true;")
    mark = r'<span class="mp-logo"[^>]*><svg(?:(?!</span>).)*</span>'
    for label in ["Anthropic", "OpenAI", "Google", "xAI", "Qwen", "Mistral", "DeepSeek"]:
        assert re.search(r'data-mp-co="[^"]+">' + mark + re.escape(label), html, re.S), f"chip {label}"
        assert re.search(r'class="mp-optn">' + mark + re.escape(label + " One"), html, re.S), f"row {label}"
    assert "#4D6BFE" in html      # DeepSeek
    assert "gold" in html         # Mistral
    assert "#082dff" in html      # Qwen
    assert "M12 3.5 20.5 12" not in html                      # the neutral LOGO_MODEL token is unused here


def test_no_model_maker_is_left_without_a_mark():
    """MODEL_MARKS_MISSING is empty and modelMark resolves a real (non-neutral) mark for every maker the
    picker shows, so no chip falls back to the neutral token."""
    js = (_module("util") + "\n" + _module("agentmarks") + "\n"
          + "const v = ['anthropic','openai','google','x-ai','qwen','alibaba','mistral','mistralai','deepseek'];\n"
          + "process.stdout.write(JSON.stringify({missing: MODEL_MARKS_MISSING, "
          + "neutral: v.filter(x => modelMark(x).missing)}));")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["missing"] == []
    assert out["neutral"] == []
