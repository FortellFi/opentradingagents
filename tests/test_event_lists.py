"""Every event name the engine writes is known everywhere the names are listed.

The engine journals each thing that happens under a name (``trader._journal`` into trades.jsonl,
``state.journal`` into journal.jsonl). Several places read those names from a list of their own:
the ``wait`` command, the away alerts, the alert panel and the activity of the page, and the
strategy page. A name missing from one of them is silent there: ``wait`` calls it a problem, an
alert is never sent, an activity row reads as raw words. So each list either handles a name or
leaves it out on purpose in a second list next to it, and this test fails on any engine name that
is in neither, and on a listed name the engine does not write.
"""
import ast
import re
from pathlib import Path

from dashboard import strategy_page

PKG = Path(strategy_page.__file__).resolve().parent
STATIC = PKG / "static"
#: The two wrappers whose first argument is passed on: their callers' names are collected instead.
WRAPPERS = {("lessons.py", "event"), ("remote.py", "f'remote_{event}'")}


def _names(node):
    """The constant names a first argument can take: a string, or each side of an ``a if c else b``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        a, b = _names(node.body), _names(node.orelse)
        return a + b if a and b else []
    return []


def engine_names():
    """(names written to trades.jsonl, names written to journal.jsonl), read from the code."""
    trades, journal, unknown = set(), set(), []
    for f in sorted(PKG.glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text())):
            if not (isinstance(n, ast.Call) and n.args):
                continue
            fn = n.func
            name = getattr(fn, "attr", getattr(fn, "id", None))
            base = getattr(getattr(fn, "value", None), "id", None)
            to_trades = name == "_journal" and (base == "trader" or (base is None and f.name == "trader.py"))
            # ``_state`` is the same module imported under another name (chat.py does so)
            to_journal = (name == "journal" and (base in ("state", "_state") or (base is None and f.name == "state.py"))) \
                or (name == "_journal" and base is None and f.name == "lessons.py")
            remote_note = name == "_note" and base is None and f.name == "remote.py"
            if not (to_trades or to_journal or remote_note):
                continue
            got = _names(n.args[0])
            if not got:
                if (f.name, ast.unparse(n.args[0])) not in WRAPPERS:
                    unknown.append(f"{f.name}:{n.lineno} {ast.unparse(n.args[0])}")
                continue
            if remote_note:
                journal.update("remote_" + g for g in got)
            else:
                (trades if to_trades else journal).update(got)
    assert not unknown, f"an event name that cannot be read from the code: {unknown}"
    assert {"opened", "closed"} <= trades   # core trade events present in this branch's engine
    assert {"deployment", "news_answer"} <= journal   # journal events present in this branch
    return trades, journal


TRADES, JOURNAL = engine_names()
ALL = TRADES | JOURNAL


def _js_set(src: str, const: str) -> set:
    m = re.search(r"const " + const + r" = new Set\(\[(.*?)\]\)", src, flags=re.S)
    assert m, const
    return set(re.findall(r'"(\w+)"', m.group(1)))


def _covered(name, handled, left_out, wanted=TRADES):
    missing = sorted(wanted - set(handled) - set(left_out))
    assert not missing, f"{name}: decide what to do with these engine events: {missing}"
    both = sorted(set(handled) & set(left_out))
    assert not both, f"{name}: both handled and left out: {both}"
    stale = sorted((set(handled) | set(left_out)) - ALL)
    assert not stale, f"{name}: names the engine never writes: {stale}"


def test_the_desk_activity_draws_or_leaves_out_every_trade_event():
    src = (STATIC / "desk-v3.js").read_text()
    a = src.index("function activityItems")
    body = src[a:src.index("return collapseRepeats", a)]
    drawn = set(re.findall(r'e\.event === "(\w+)"', body))
    for group in re.findall(r"\[((?:\"\w+\",?\s*)+)\]\.includes\(e\.event\)", body):
        drawn |= set(re.findall(r'"(\w+)"', group))
    _covered("desk-v3.js activityItems / ACTIVITY_NOT_DRAWN", drawn & TRADES, _js_set(src, "ACTIVITY_NOT_DRAWN"))


def test_a_missing_name_fails(monkeypatch):
    """The check itself: an engine event left out of a list is caught and named."""
    import pytest
    with pytest.raises(AssertionError, match="closed"):
        _covered("a list", TRADES - {"closed"}, ())
