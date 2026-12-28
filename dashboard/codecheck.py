"""Common-mistake checks for a strategy's ``signal.py`` and the other files beside it.

A strategy's code runs inside the process that trades: it can read the exchange keys, and a
wrong one gives a backtest that looks good and loses real money. ``validate`` already checks
the frontmatter and runs the function once; this module looks for the mistakes that slip past
that. It uses the standard library only (``ast`` for reading the code, plus running the
function on made-up candles).

Honest about what it is: this catches common mistakes. It is NOT a sandbox and does NOT make
untrusted code safe. A strategy written by someone you do not know still has to be read.

Two kinds of check:

* static (read the code, never run it): reaching outside the calculation -- imports or calls
  that touch the network, files, processes, the environment or keys. Anything that could reach
  outside is reported but NOT run by the behavioural checks below (the gate fails closed).
* behavioural (run ``generate`` on synthetic candles): the same candles and params give the same
  answer every time, the call does not change the candles or params it is given, entries carry a
  stop on the right side, numbers are finite, and the code does not crash on a short history,
  flat prices or zero volume. (The engine only ever passes closed candles, so there is nothing
  here about looking into the future.)

Every message says what, where (the line), why it matters and how to fix it, in plain words.
"""
import array
import ast
import bisect
import builtins
import collections
import copy
import dataclasses
import datetime
import decimal
import enum
import fractions
import functools
import heapq
import importlib
import io
import itertools
import json
import math
import operator
import os
import random
import re
import shutil
import signal as signal_mod
import statistics
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from . import spec

#: One honest sentence for docs and the dashboard hover.
DISCLAIMER = ("This finds common mistakes. It is not a sandbox and does not make untrusted code "
              "safe; a strategy from someone you do not know still needs reading.")

#: How long the behaviour checks may run in the child process before it is killed. A legitimate
#: strategy finishes in well under a second; a strategy that loops for ever fails here with a
#: plain message rather than hanging validate.
BEHAVIOUR_TIMEOUT_S = 10

#: The checks call generate many times over synthetic windows -- far more often, and on fuller
#: windows, than a real backtest, which steps one bar at a time. To stay well under two seconds
#: even for a strategy with a large lookback, the synthetic windows are capped at this many bars
#: (enough to warm up any normal indicator) and sampled to a handful of lengths per market.
CHECK_MAX_BARS = 400
CHECK_WINDOW_SAMPLES = 8
#: A ceiling for a ranking strategy's window. The engine starts generate_universe at max(lookback,
#: 50) bars, so the check uses the full declared lookback, capped here only to bound the runtime.
CHECK_UNIVERSE_MAX_BARS = 1500

# ---------------------------------------------------------------- what is allowed ----------

#: Standard-library modules a pure strategy may import. Chosen because none of them reaches the
#: network, the filesystem, processes, the environment or the clock-as-input. ``sys`` is here
#: because importing it is harmless; its dangerous attributes are flagged separately below.
ALLOWED_STDLIB = {
    "math", "cmath", "statistics", "itertools", "functools", "collections", "typing",
    "dataclasses", "datetime", "bisect", "operator", "enum", "decimal", "fractions", "heapq",
    "re", "copy", "numbers", "array", "random", "string", "textwrap", "json", "unicodedata",
    "abc", "contextlib", "calendar", "zoneinfo", "types", "difflib", "pprint", "__future__",
}
#: ``sys`` and ``time`` are deliberately NOT allowed: a pure strategy never needs them, and both
#: are easy ways to reach the interpreter internals or the wall clock. Importing one is an error.

#: Toolkit modules a strategy may import: the indicator helpers and the Library, both pure. Any
#: other ``dashboard.*`` import reaches into the engine's own secrets, state, trader or adapters.
ALLOWED_TOOLKIT = {"dashboard.indicators", "dashboard.library"}

#: Names an allowed module offers that belong to Python itself and are plain types. Every other name
#: taken from a module must be defined in it, or in another module on the two lists above.
PURE_NAMES = {"EllipsisType", "GeneratorType", "MappingProxyType", "NoDefault", "NoneType",
              "NotImplementedType", "Text"}
#: What an allowed module defines itself and a strategy still has no use for, with why.
_FOR_ALL = "changes the module for the app and every other strategy"
REACHING_NAMES = {("dashboard.library", "image_path"): "downloads a picture and writes it to disk",
                  ("random", "seed"): _FOR_ALL + " (random.Random(7) is one of your own)",
                  ("random", "setstate"): _FOR_ALL, ("calendar", "setfirstweekday"): _FOR_ALL,
                  ("decimal", "setcontext"): _FOR_ALL + " (use decimal.localcontext())",
                  ("zoneinfo", "reset_tzpath"): _FOR_ALL}

#: Module roots that reach outside the calculation, with why in plain words.
DANGEROUS_MODULES = {
    "os": "the environment, files and processes", "subprocess": "other processes",
    "socket": "the network", "ssl": "the network", "select": "the operating system",
    "selectors": "the operating system", "asyncio": "the network and the event loop",
    "multiprocessing": "other processes", "threading": "other threads", "_thread": "other threads",
    "concurrent": "other processes or threads", "ctypes": "arbitrary memory and libraries",
    "cffi": "arbitrary libraries", "mmap": "memory-mapped files", "shutil": "files",
    "tempfile": "files", "pathlib": "files", "glob": "files", "fileinput": "files",
    "pickle": "files and arbitrary code", "shelve": "files", "marshal": "files",
    "dbm": "files", "sqlite3": "a database file", "importlib": "importing code dynamically",
    "imp": "importing code dynamically", "pkgutil": "importing code dynamically",
    "runpy": "running other modules", "pty": "the operating system", "fcntl": "the operating system",
    "termios": "the terminal", "tty": "the terminal", "resource": "the operating system",
    "pwd": "the user database", "grp": "the group database", "crypt": "the password database",
    "platform": "the host machine", "getpass": "the user and the environment",
    "webbrowser": "a web browser", "urllib": "the network", "http": "the network",
    "ftplib": "the network", "poplib": "the network", "imaplib": "the network",
    "smtplib": "the network", "telnetlib": "the network", "nntplib": "the network",
    "xmlrpc": "the network", "requests": "the network", "httpx": "the network",
    "aiohttp": "the network", "urllib3": "the network", "websocket": "the network",
    "websockets": "the network", "paramiko": "the network", "boto3": "the network",
    "dotenv": "the environment", "signal": "operating-system signals",
    "builtins": "the interpreter internals", "__builtin__": "the interpreter internals",
    "sys": "the interpreter internals", "time": "the wall clock and the operating system",
}

#: Builtins that run code, read input or reach outside; never needed in a pure calculation. Used
#: as a name at all (called, or taken as a value like ``f = open``) is an error.
DANGEROUS_BUILTINS = {"eval", "exec", "compile", "__import__", "open", "input",
                      "breakpoint", "exit", "quit"}

#: Builtins for dynamic access to names and attributes: an easy way to reach things by a string.
#: Using one does not fail validation, but the code is then NOT run (the gate fails closed).
DYNAMIC_BUILTINS = {"getattr", "setattr", "delattr", "globals", "locals", "vars"}

#: Attribute names that build a callable from a string or turn data into code -- a way to reach a
#: dunder or run arbitrary code even without importing anything dangerous. Using one blocks the
#: run (fails closed), e.g. operator.attrgetter("__subclasses__")(object)().
ESCAPE_ATTRS = {"attrgetter", "methodcaller", "FunctionType", "CodeType", "get_type_hints",
                "ForwardRef", "evaluate_forward_ref", "LambdaType", "MethodType",
                "Formatter", "get_field", "make_dataclass",
                "singledispatch", "singledispatchmethod", "wraps", "update_wrapper"}

#: Attributes of generators, coroutines, tracebacks and frames that lead to the interpreter's own
#: names (``f_builtins``, ``f_globals``) without a dunder or a private name.
FRAME_ATTRS = {"gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "cr_await", "cr_origin",
               "ag_frame", "ag_code", "ag_await", "tb_frame", "tb_next", "f_back", "f_builtins",
               "f_globals", "f_locals", "f_code"}

#: Attribute names a strategy may read on its own values: the public ones of the plain data types
#: it works with. A list of what is known to be fine, so a way round nobody thought of is not run.
_PLAIN_TYPES = (str, bytes, int, float, complex, list, tuple, dict, set, frozenset, range, slice,
                collections.deque, collections.Counter, collections.OrderedDict, collections.defaultdict,
                datetime.datetime, datetime.date, datetime.time, datetime.timedelta, datetime.timezone,
                decimal.Decimal, fractions.Fraction, random.Random, statistics.NormalDist, enum.Enum,
                re.Pattern, re.Match, array.array, itertools.chain)
PLAIN_ATTRS = {a for t in _PLAIN_TYPES for a in dir(t) if not a.startswith("_")} | {"name", "value"}

#: What Python's own objects (errors, functions, partials) expose beyond plain data.
BUILTIN_ATTRS = ({a for t in vars(builtins).values() if isinstance(t, type) for a in dir(t)}
                 | {"obj", "object", "func", "args", "keywords", "tb"}) - PLAIN_ATTRS

#: Any dunder attribute (``__subclasses__``, ``__globals__``, ``__class__`` ...) is used to climb
#: out to the interpreter internals; ``_is_dunder`` recognises them, so no fixed list is needed.

#: Attribute names that read the wall clock whatever they are reached through (datetime.now(),
#: a module alias, datetime.datetime.now()). A strategy decides from candle timestamps instead.
CLOCK_ATTRS = {"now", "utcnow", "today"}

#: Methods that change a list/dict/set in place -- a way module-level state leaks between calls.
MUTATORS = {"append", "extend", "insert", "update", "add", "pop", "clear", "setdefault",
            "popitem", "remove", "discard", "sort", "reverse", "__setitem__"}
#: The same for the data a module owns: every method that changes a container in place.
CHANGING = MUTATORS | {"appendleft", "extendleft", "popleft", "rotate", "move_to_end", "subtract",
                       "difference_update", "intersection_update", "symmetric_difference_update"}
#: Functions of allowed modules that change what they are given.
CHANGES_ITS_ARGUMENT = [
    random.shuffle, bisect.insort_left, bisect.insort_right, dataclasses.dataclass, functools.total_ordering,
    operator.setitem, operator.delitem,
    *(getattr(heapq, n) for n in dir(heapq) if n.startswith("heap") and callable(getattr(heapq, n))),
    *(getattr(operator, n) for n in dir(operator) if n.startswith("i") and hasattr(operator, f"__{n}__")
      and n not in ("index", "inv", "invert"))]
#: Builtins that only read what they are given, and those that also hand its items on.
READS = {"len", "sum", "any", "all", "str", "repr", "bool", "float", "int", "round", "abs", "hash", "id",
         "isinstance", "print", "range", "type"}
HANDS_ON = {"iter", "next", "reversed", "enumerate", "zip", "list", "sorted", "tuple", "min", "max", "set",
            "frozenset", "dict"}


def _fmt(line: Optional[int], text: str, where: str = "signal.py") -> str:
    return f"{where} line {line if line else 1}: {text}"


# ---------------------------------------------------------------- the public entry ---------

def check(strategy, execute: bool = True) -> Dict:
    """Return ``{"errors": [...], "warnings": [...], "says": "..."}`` for one strategy.

    Two separate answers are kept apart: what to REPORT (errors fail validation, warnings do
    not), and whether the code may be RUN. The run gate fails closed: anything that could reach
    outside the calculation -- a dangerous or unknown import, a relative or star import, a
    dangerous or dynamic builtin, a dunder or private attribute, a module reached through an
    attribute -- stops the behaviour checks, which are reported plainly as "not run" and never
    silently skipped. When the code may run, it runs in a separate, isolated process with a time
    limit (see ``_run_behaviour_sandboxed``), so a loop never hangs validate and the run never
    touches the real home folder. This catches mistakes; it is not a sandbox.
    """
    errors: List[str] = []
    warnings: List[str] = []
    path = strategy.path / "signal.py"
    if not path.exists():
        return _result(errors, warnings)  # an idea with no code yet; nothing to check

    raw, src, tree, problem = _read(path)
    if problem:
        errors.append(problem)
        return _result(errors, warnings)

    static_errors, static_warnings, run_blocks = _static_scan(tree, _names_beside(path.parent))
    errors += static_errors
    warnings += static_warnings
    beside_errors, beside_warnings, beside_blocks = _files_beside(path.parent)
    errors += beside_errors
    warnings += beside_warnings
    run_blocks += beside_blocks
    warnings += _param_warnings(tree, strategy, src)
    warnings += _lookback_warnings(tree, strategy)

    line = _fn_line(strategy)
    not_run = None
    if not execute:
        pass
    elif run_blocks:
        # Fail closed: the code may reach outside the calculation, so it is not run. Say why.
        not_run = "; ".join(dict.fromkeys(run_blocks))
        warnings.append(_fmt(line, f"the behaviour checks were not run, because the code may reach "
                                   f"outside the calculation ({not_run}). Nothing was executed; fix the "
                                   f"above and validate will run it."))
    else:
        beh_errors, beh_warnings, not_run = _run_behaviour_sandboxed(strategy, raw)
        errors += beh_errors
        warnings += beh_warnings

    return _result(errors, warnings, not_run)


def _read(path: Path) -> Tuple[bytes, str, Optional[ast.AST], Optional[str]]:
    """One code file as ``(bytes, text, parsed code, what is wrong with it)``."""
    raw = path.read_bytes()
    try:
        # Read it the way Python will. A file that declares another encoding can say one thing to
        # a reader and another to the interpreter, so only UTF-8 is accepted.
        # Python also ends a line at a lone \r, so that is made a plain newline before looking.
        lines = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        encoding = tokenize.detect_encoding(io.BytesIO(lines).readline)[0]
        src = raw.decode("utf-8-sig")
    except (SyntaxError, UnicodeDecodeError):
        encoding, src = "", ""
    if encoding not in ("utf-8", "utf-8-sig"):
        return raw, src, None, _fmt(1, "the file is not plain UTF-8 text, so what is read here may differ from "
                                       "what runs. Save it as UTF-8 and remove any 'coding:' line.", path.name)
    try:
        return raw, src, ast.parse(raw), None   # the bytes that will run, not a decoded copy of them
    except ValueError as e:   # a NUL byte
        return raw, src, None, _fmt(1, f"the code will not parse ({e}). Save it as plain UTF-8 text.", path.name)
    except SyntaxError as e:
        return raw, src, None, _fmt(e.lineno, f"the code will not parse ({e.msg}). Fix the Python syntax; "
                                              f"validate cannot run the strategy until it parses.", path.name)


def _names_beside(folder: Path) -> Set[str]:
    return set(spec.helper_names(folder)[0])


def _files_beside(folder: Path) -> Tuple[List[str], List[str], List[str]]:
    """The other files in the strategy's folder, as (errors, warnings, run_blocks). signal.py can
    import a ``.py`` file beside it and the locked version copies it, so each is read with the same
    rules. What cannot be read that way is an error: a name Python already has, a package, compiled
    code. The loader (``spec._OwnFiles``) never loads those either."""
    errors: List[str] = []
    warnings: List[str] = []
    blocks: List[str] = []
    helpers, others = spec.helper_names(folder)

    def refuse(p: Path, text: str) -> None:
        errors.append(_fmt(1, text, p.name))
        blocks.append(f"{p.name} cannot be part of a strategy")

    for p in sorted(folder.iterdir()):
        if p.name in ("signal.py", "__pycache__"):
            continue
        if p.is_dir():
            if any(p.glob("__init__.*")):
                refuse(p, "is a package, which is not read here, not loaded and not part of the locked "
                          "version. Put the code in one .py file beside signal.py.")
        elif p.suffix in (".so", ".pyd", ".pyc", ".pyo"):
            refuse(p, "is compiled code, which cannot be read. Remove it; use the .py file it came from.")
        elif p.suffix == ".py" and p.stem in others:
            refuse(p, f"has the name of the module {p.stem!r} that {others[p.stem]} already has, so "
                      f"it is not clear which one runs. Rename it.")
        elif p.suffix == ".py":
            _, _, tree, problem = _read(p)
            if problem:
                errors.append(problem)
                blocks.append(f"{p.name} could not be read")
                continue
            e, w, b = _static_scan(tree, set(helpers))
            errors += [p.name + m[len("signal.py"):] for m in e]
            warnings += [p.name + m[len("signal.py"):] for m in w]
            blocks += [f"{p.name}: {x}" for x in b]
    return errors, warnings, blocks


def _result(errors: List[str], warnings: List[str], not_run: Optional[str] = None) -> Dict:
    ne, nw = len(errors), len(warnings)
    if ne:
        says = f"{ne} problem{'s' if ne != 1 else ''} to fix"
        if nw:
            says += f", {nw} warning{'s' if nw != 1 else ''} to read"
    elif not_run:
        # The behaviour was not checked, so do not say "ok". Exit code and ok stay as warnings.
        says = f"not fully checked: {not_run}"
    elif nw:
        says = f"ok, {nw} warning{'s' if nw != 1 else ''} to read"
    else:
        says = "ok"
    return {"errors": errors, "warnings": warnings, "says": says}


# ---------------------------------------------------------------- static scan ---------------

def _module_root(name: Optional[str]) -> str:
    return (name or "").split(".")[0]


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and len(name) > 4


def _module_is_safe(fullname: str) -> bool:
    """Is a module one a strategy may reach? An allowed standard-library module (and its
    submodules, e.g. collections.abc), or the two toolkit helpers. Nothing else."""
    root = _module_root(fullname)
    if root in ("dashboard", "opentradingagents"):
        return fullname in ALLOWED_TOOLKIT
    return root in ALLOWED_STDLIB


def _resolve_module(fullname: str):
    """Import an ALLOWED module so its names can be looked up for real. Returns the module or
    None. Only ever called for modules already judged safe, so importing has no side effect a
    pure strategy would not already cause."""
    try:
        return importlib.import_module(fullname)
    except BaseException:  # noqa: BLE001 - an import that fails just means we cannot verify names
        return None


def _classify_import(fullname: str, beside=frozenset()) -> Tuple[str, str]:
    """('ok'|'error'|'warn', reason) for an imported module name. ``beside``: the names of the
    other .py files in the strategy's folder."""
    root = _module_root(fullname)
    if root in ("dashboard", "opentradingagents"):
        if fullname in ALLOWED_TOOLKIT:
            return "ok", ""
        return ("error", f"imports the toolkit's own {fullname!r}. A strategy may use only "
                         f"dashboard.indicators and dashboard.library; the rest holds the engine's "
                         f"secrets, state, trader and adapters. Compute from candles and params instead.")
    if root in DANGEROUS_MODULES:
        return ("error", f"imports {fullname!r}, which reaches {DANGEROUS_MODULES[root]}. A strategy "
                         f"is a pure function; remove it and decide only from candles and params.")
    if root in ALLOWED_STDLIB:
        return "ok", ""
    if root in beside:
        return ("warn", f"imports {fullname!r}, a file beside it. That file is read with the same rules, but "
                        f"the behaviour checks run one file only. Write the helper in signal.py to have "
                        f"everything checked.")
    return ("warn", f"imports {fullname!r}, which this check does not know. If it reaches the network, "
                    f"files or processes, remove it; the core ships with the standard library and "
                    f"PyYAML only.")


def _not_its_own(module: str, name: str, obj) -> Optional[str]:
    """Why ``name`` of an allowed module is not for a strategy, or None when it is fine. A module's
    public names include what it uses itself: ``dashboard.library`` has ``Path`` and folders."""
    if (module, name) in REACHING_NAMES:
        return f"{module}.{name}, which {REACHING_NAMES[(module, name)]}"
    if name in PURE_NAMES or type(obj) in (bool, int, float, complex, str, bytes, type(None), tuple, list,
                                           dict, set, frozenset):
        return None
    if isinstance(obj, type) and issubclass(obj, BaseException):
        return None
    home = getattr(obj, "__module__", None)
    if not isinstance(home, str):   # a value, or a method of one (random.random): where its type is from
        owner = getattr(obj, "__self__", None)
        home = type(obj if owner is None else owner).__module__
    # "_heapq" is the compiled half of heapq
    if _module_is_safe(home) or _module_is_safe(home.lstrip("_")):
        return None
    return f"{module}.{name}, which belongs to {home} and not to {module}"


_MISSING = object()
#: An internal name inside a string: "__class__", "{0.__class__}", "0.__globals__[os]", "gi_frame".
_REACHING_TEXT = re.compile(r"__[a-zA-Z]\w*__|\b(?:" + "|".join(sorted(FRAME_ATTRS)) + r")\b")


def _check_from_names(base: str, aliases, lineno: int, add, bindings) -> None:
    """Check each name imported FROM an allowed module by looking it up in the real module. A
    name that is itself a module, starts with an underscore, or does not exist is an error and
    blocks the run (``from random import _os``, ``from dataclasses import sys``). A safe imported
    submodule is remembered so attribute access on it can be resolved too."""
    mod = _resolve_module(base)
    if mod is None:
        add("warn", _fmt(lineno, f"imports from {base!r}, which this check could not import to verify "
                                 f"its names. Import only the public values you use."),
            block=f"cannot verify names imported from {base!r}")
        return
    for al in aliases:
        name, local = al.name, (al.asname or al.name)
        obj = getattr(mod, name, _MISSING)
        if obj is _MISSING:
            add("error", _fmt(lineno, f"imports {name!r} from {base}, which does not exist there. Import "
                                      f"a name the module really has."), block=f"imports missing {base}.{name}")
        elif name.startswith("_"):
            add("error", _fmt(lineno, f"imports the private name {name!r} from {base}. Private names reach "
                                      f"past the public interface; use a public one."),
                block=f"imports private {base}.{name}")
        elif name in ESCAPE_ATTRS or name in CLOCK_ATTRS:
            # by its real name, so ``import attrgetter as g`` does not hide it
            add("warn", _fmt(lineno, f"imports {name} from {base}, which can build a callable from a string, "
                                     f"turn data into code or read the clock. Do the lookup directly."),
                block=f"imports {base}.{name}")
        elif _ismodule(obj):
            full = getattr(obj, "__name__", name)
            if _module_is_safe(full):
                bindings[local] = full  # a safe submodule; allow attribute access on it
            else:
                add("error", _fmt(lineno, f"imports the module {name!r} ({full}) through {base}, which "
                                          f"reaches outside the calculation. Remove it."),
                    block=f"imports the module {base}.{name}")
        elif _not_its_own(base, name, obj):
            add("error", _fmt(lineno, f"imports {_not_its_own(base, name, obj)}. A strategy decides only from "
                                      f"candles and params. Remove it."), block=f"imports {base}.{name}")
        # a plain function/class/constant is fine; nothing to bind


HANDED_ON = ("uses the module {name} as a value, so what is reached through it cannot be checked. "
             "Write {name}.something where you need it.")


def _chain_module(expr, bindings: Dict[str, str]):
    """The safe module a name or a dotted chain stands for (``json``, ``json.decoder``), or None."""
    if isinstance(expr, ast.Name):
        return _resolve_module(bindings[expr.id]) if expr.id in bindings else None
    if isinstance(expr, ast.Attribute):
        owner = _chain_module(expr.value, bindings)
        obj = getattr(owner, expr.attr, None) if owner is not None else None
        if _ismodule(obj) and _module_is_safe(getattr(obj, "__name__", "")):
            return obj
    return None


def _unknown(fullname: str, beside) -> str:
    return "a file beside it" if _module_root(fullname) in beside else "which this check does not know"


def _ismodule(obj) -> bool:
    import types as _types
    return isinstance(obj, _types.ModuleType)


class _Shared:
    """Finds where a strategy changes something it shares: a module, or a list, dict or object that a
    module owns. One import is the same object for the app and every strategy, so ``statistics.mean =
    mine`` or ``library.load("repos").clear()`` changes it for all of them.

    Names are followed through the file: another name for it, a loop over it, a function it is given to
    or that returns it. What cannot be followed is not run. ``data``: names (and attributes) that may
    hold a module's own data. ``code``: those that hold its functions and classes, whose attributes are
    shared, but which a local list of the same name (``highs = []``) has nothing to do with."""

    _PLAIN = (bool, int, float, complex, str, bytes, type(None), type(Ellipsis), range, slice, enum.Enum,
              decimal.Decimal, fractions.Fraction, datetime.date, datetime.time, datetime.timedelta,
              datetime.tzinfo, re.Pattern, property)

    def __init__(self, tree: ast.AST, bindings: Dict[str, str]):
        self.tree, self.bindings = tree, bindings
        self.taken: Dict[str, Any] = {}      # local name -> the real object it was imported as
        self.unread: Set[str] = set()        # modules this check cannot look into: a file beside it, say
        self.data: Set[str] = set()
        self.code: Set[str] = set()
        self.returns: Set[str] = set()       # functions that hand a module's own data back
        self.defs: Dict[str, List[Any]] = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                self.unread |= {a.asname or _module_root(a.name) for a in n.names} - set(bindings)
            elif isinstance(n, ast.ImportFrom) and not n.level and _module_is_safe(n.module or ""):
                mod = _resolve_module(n.module or "")
                self.taken.update({a.asname or a.name: getattr(mod, a.name) for a in n.names
                                   if mod is not None and hasattr(mod, a.name)})
            elif isinstance(n, ast.ImportFrom):
                self.data |= {a.asname or a.name for a in n.names} - set(bindings)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.defs.setdefault(n.name, []).append(n)
            elif isinstance(n, ast.ClassDef):
                self.defs.setdefault(n.name, []).extend(
                    f for f in n.body if isinstance(f, ast.FunctionDef) and f.name == "__init__")
            elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Lambda):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        self.defs.setdefault(t.id, []).append(n.value)
        self.data |= self.unread
        size = -1
        while size != (size := len(self.data) + len(self.code) + len(self.returns) + len(self.taken)):
            for n in ast.walk(tree):
                self._follow(n)

    # -- what an expression stands for
    def real(self, e) -> Any:
        """The object itself, for a name taken from an allowed module (``math.pi``, ``timezone.utc``)."""
        if isinstance(e, ast.Name):
            return _resolve_module(self.bindings[e.id]) if e.id in self.bindings else self.taken.get(e.id, _MISSING)
        if isinstance(e, ast.Attribute) and not e.attr.startswith("_"):
            base = self.real(e.value)
            if isinstance(base, type) or (_ismodule(base) and _module_is_safe(base.__name__)):
                return getattr(base, e.attr, _MISSING)
        return _MISSING

    def _kind(self, obj) -> Optional[str]:
        if obj is _MISSING or _ismodule(obj) or isinstance(obj, self._PLAIN):
            return None
        if isinstance(obj, (tuple, frozenset)):
            return "data" if any(self._kind(x) == "data" for x in obj) else None
        home = getattr(type(obj), "__module__", "")
        return "code" if callable(obj) or home == "typing" else "data"

    def owned(self, e) -> Optional[str]:
        """"data" or "code" when ``e`` may be something a module owns, else None."""
        k = self._kind(self.real(e))
        if k == "data" or isinstance(e, (ast.Constant, ast.JoinedStr, ast.Compare, ast.Lambda)):
            return k
        parts: List[Any] = []
        if isinstance(e, ast.Name):
            return "data" if e.id in self.data else "code" if e.id in self.code else k
        if isinstance(e, ast.Attribute):
            return "data" if e.attr in self.data else self.owned(e.value) or k
        if isinstance(e, ast.Call):
            return self._result(e)
        if isinstance(e, (ast.Subscript, ast.Starred, ast.NamedExpr, ast.Await, ast.DictComp)):
            parts = [e.value]
        elif isinstance(e, ast.IfExp):
            parts = [e.body, e.orelse]
        elif isinstance(e, (ast.BoolOp, ast.Dict)):
            parts = [v for v in e.values if v is not None]
        elif isinstance(e, (ast.List, ast.Tuple, ast.Set)):
            parts = e.elts
        elif isinstance(e, ast.BinOp):
            parts = [e.left, e.right]
        elif isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            parts = [e.elt]
        kinds = {self.owned(p) for p in parts}
        return "data" if "data" in kinds else "code" if "code" in kinds else None

    @staticmethod
    def _given(call: ast.Call) -> List[Any]:
        return [a.value if isinstance(a, ast.Starred) else a for a in call.args] + [k.value for k in call.keywords]

    def _gives_data(self, call: ast.Call) -> bool:
        return any(self.owned(a) == "data" for a in self._given(call))

    def _result(self, call: ast.Call) -> Optional[str]:
        f, obj = call.func, self.real(call.func)
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        if name in self.returns or obj is decimal.getcontext or (
                callable(obj) and getattr(obj, "__module__", "") == "dashboard.library"):
            return "data"
        if isinstance(f, ast.Lambda):
            return self.owned(f.body)
        if isinstance(f, ast.Attribute) and self.owned(f.value) == "data" and not self._is_unread(f.value):
            return "data" if f.attr in ("get", "values", "items", "setdefault", "pop", "popitem", "copy") else None
        if obj is copy.deepcopy:
            return None
        holds = (isinstance(f, ast.Name) and name in HANDS_ON) or isinstance(obj, type) \
            or getattr(obj, "__module__", "") in ("copy", "itertools")
        return "data" if holds and self._gives_data(call) else None

    def _is_unread(self, e) -> bool:
        return isinstance(e, ast.Name) and e.id in self.unread

    # -- where it goes
    def _bind(self, target, kind: Optional[str]) -> None:
        if not kind:
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            for t in target.elts:
                self._bind(t, kind)
        elif isinstance(target, (ast.Starred, ast.Subscript)):
            self._bind(target.value, kind)
        else:
            name = {ast.Name: "id", ast.Attribute: "attr", ast.arg: "arg"}.get(type(target))
            if name:
                getattr(self, kind).add(getattr(target, name))

    def _follow(self, n) -> None:
        if isinstance(n, ast.Assign):
            obj = self.real(n.value)
            for t in n.targets:
                if isinstance(t, ast.Name) and self._kind(obj) and t.id not in self.taken:
                    self.taken[t.id] = obj
                self._bind(t, self.owned(n.value))
        elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
            self._bind(n.target, self.owned(n.value))
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
            self._bind(n.target, self.owned(n.iter))
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            self._bind(n.optional_vars, self.owned(n.context_expr))
        elif isinstance(n, ast.Call):
            name = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", None)
            for fn in self.defs.get(name, ()):
                params = [*getattr(fn.args, "posonlyargs", []), *fn.args.args]
                if params and params[0].arg in ("self", "cls"):
                    params = params[1:]
                every = [*params, *fn.args.kwonlyargs, *(a for a in (fn.args.vararg, fn.args.kwarg) if a)]
                for i, a in enumerate(n.args):
                    known = i < len(params) and not any(isinstance(x, ast.Starred) for x in n.args[:i + 1])
                    for p in [params[i]] if known else every:
                        self._bind(p, self.owned(a))
                for k in n.keywords:
                    for p in [p for p in every if p.arg == k.arg] or every:
                        self._bind(p, self.owned(k.value))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            plain = [*getattr(n.args, "posonlyargs", []), *n.args.args]
            for p, d in [*zip(plain[len(plain) - len(n.args.defaults):], n.args.defaults),
                         *zip(n.args.kwonlyargs, n.args.kw_defaults)]:
                self._bind(p, self.owned(d) if d is not None else None)
        for name, fns in (self.defs.items() if isinstance(n, ast.Module) else ()):
            for fn in fns:
                out = [fn.body] if isinstance(fn, ast.Lambda) else [
                    r.value for r in ast.walk(fn) if isinstance(r, (ast.Return, ast.Yield, ast.YieldFrom)) and r.value]
                if any(self.owned(v) == "data" for v in out):
                    self.returns.add(name)

    # -- what is done with it
    def report(self, add) -> None:
        def changes(node, what) -> None:
            text = ast.unparse(what)[:60]
            add("error", _fmt(node.lineno, f"changes {text}, which a module owns, so the app and every other "
                                           f"strategy would get the change too. Keep it in a list, dict or name "
                                           f"of your own."), block=f"changes {text}")

        for n in ast.walk(self.tree):
            if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load):
                kind_of = isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) \
                    and n.value.func.id == "type"
                if _ismodule(self.real(n.value)) or self.owned(n.value) or kind_of:
                    changes(n, n)
            elif isinstance(n, ast.Subscript) and not isinstance(n.ctx, ast.Load):
                if self.owned(n.value) == "data":
                    changes(n, n)
            elif isinstance(n, ast.AugAssign):
                if isinstance(n.target, ast.Name) and self.owned(n.target) == "data":
                    changes(n, n.target)
                elif self.owned(n.value) == "data":
                    self._lost(n, n.value, add)
            elif isinstance(n, ast.Attribute) and n.attr in CHANGING:
                if self.owned(n.value) == "data" and not self._is_unread(n.value):
                    changes(n, n)
            elif isinstance(n, ast.Call):
                self._called(n, changes, add)

    def _called(self, n: ast.Call, changes, add) -> None:
        f, obj, given = n.func, self.real(n.func), self._given(n)
        mine = next((a for a in given if self.owned(a) == "data"), None)
        if any(obj is c for c in CHANGES_ITS_ARGUMENT):
            hit = next((a for a in given if self.owned(a)), None)
            if hit is not None:
                changes(n, hit)
            return
        if mine is None:
            return
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.attr in CHANGING \
                and isinstance(getattr(builtins, f.value.id, None), type):
            changes(n, mine)   # dict.update(theirs, ...)
            return
        calls_back = any(k.arg == "key" for k in n.keywords)
        reads = (isinstance(f, ast.Name) and name in READS | HANDS_ON and not calls_back) \
            or isinstance(f, ast.Lambda) or name in self.defs and self.defs[name] or name in ("join", "format") \
            or (callable(obj) and getattr(obj, "__module__", "") not in ("functools", "itertools"))
        if not reads:
            self._lost(n, mine, add)

    @staticmethod
    def _lost(node, what, add) -> None:
        text = ast.unparse(what)[:60]
        add("warn", _fmt(node.lineno, f"hands on {text}, which a module owns, to where this check cannot follow "
                                      f"it. Hand on a copy.deepcopy of it."), block=f"hands on {text}")


def _static_scan(tree: ast.AST, beside=frozenset()) -> Tuple[List[str], List[str], List[str]]:
    """Return (errors, warnings, run_blocks). ``run_blocks`` are short reasons the behaviour
    checks must not run. Every error also blocks; some warnings block too (fail closed)."""
    errors: List[str] = []
    warnings: List[str] = []
    blocks: List[str] = []
    seen = set()

    def add(kind, msg, block=None):
        bucket = errors if kind == "error" else warnings
        if msg not in seen:
            seen.add(msg)
            bucket.append(msg)
        if block:
            blocks.append(block)

    # Pass 1: imports. Report dangerous/unknown/relative/star imports, check the names taken from
    # an allowed module, and remember safe module bindings for the attribute checks in pass 2.
    bindings: Dict[str, str] = {}  # local name -> module fullname, for safe module imports only
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                kind, reason = _classify_import(alias.name, beside)
                if kind == "error":
                    add("error", _fmt(node.lineno, reason), block=f"imports {alias.name!r}")
                elif kind == "warn":
                    add("warn", _fmt(node.lineno, reason),
                        block=f"imports {alias.name!r}, {_unknown(alias.name, beside)}")
                else:  # ok: bind for attribute resolution (asname -> full, else top -> top)
                    bindings[alias.asname or _module_root(alias.name)] = (
                        alias.name if alias.asname else _module_root(alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                add("warn", _fmt(node.lineno, "uses a relative import into the package. A strategy is a "
                                              "single file; import only from dashboard.indicators or "
                                              "dashboard.library, or write the helper in this file."),
                    block="a relative import this check cannot follow")
                continue
            if any(a.name == "*" for a in node.names):
                add("warn", _fmt(node.lineno, f"uses 'from {node.module} import *', which hides what it "
                                              f"pulls in. Import the names you use by name."),
                    block="a star import that hides what it pulls in")
                continue
            base = node.module or ""
            if base == "dashboard":
                # The one allowed toolkit form here: `from dashboard import indicators|library`.
                for alias in node.names:
                    if alias.name in ("indicators", "library"):
                        bindings[alias.asname or alias.name] = "dashboard." + alias.name
                    else:
                        add("error", _fmt(node.lineno, f"imports {alias.name!r} from the toolkit, which is "
                                                       f"not a strategy helper. Use only dashboard.indicators "
                                                       f"and dashboard.library."),
                            block=f"imports {alias.name!r} from the toolkit")
                continue
            kind, reason = _classify_import(base, beside)
            if kind == "error":
                add("error", _fmt(node.lineno, reason), block=f"imports from {base!r}")
            elif kind == "warn":
                add("warn", _fmt(node.lineno, reason),
                    block=f"imports from {base!r}, {_unknown(base, beside)}")
            else:  # base is allowed: verify each imported name against the real module
                _check_from_names(base, node.names, node.lineno, add, bindings)

    # Pass 2: attributes and dunder string constants. ``owners``: what a dot follows directly.
    owners = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    # what the file's own classes define: self.x = ..., a field, a method
    own_attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                 and isinstance(n.value, ast.Name) and n.value.id in ("self", "cls")}
    for c in ast.walk(tree):
        if isinstance(c, ast.ClassDef):
            for n in c.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    own_attrs.add(n.name)
                elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                    own_attrs.add(n.target.id)
    own_attrs -= BUILTIN_ATTRS   # declaring a field ``obj`` does not make an error's ``.obj`` plain data
    _Shared(tree, bindings).report(add)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if not isinstance(node.ctx, ast.Load) and _chain_module(node.value, bindings) is not None:
                pass   # a write, reported by _Shared: not to be judged as a read of that name
            elif node.attr in CLOCK_ATTRS:
                add("error", _fmt(node.lineno, f"reads the wall clock with .{node.attr}(), so the decision "
                                               f"depends on when it runs, not on the candles. Use the "
                                               f"candle timestamps (candles[-1]['ts']) instead."),
                    block="reads the wall clock")
            elif _is_dunder(node.attr):
                add("error", _fmt(node.lineno, f"reads {node.attr!r}, used to climb out to the interpreter "
                                               f"internals. Remove it."), block=f"reads {node.attr!r}")
            elif node.attr in FRAME_ATTRS:
                add("error", _fmt(node.lineno, f"reads {node.attr!r}, which leads to the interpreter "
                                               f"internals. Remove it."), block=f"reads {node.attr!r}")
            elif node.attr in ESCAPE_ATTRS:
                add("warn", _fmt(node.lineno, f"uses .{node.attr}, which can build a callable from a string "
                                              f"or turn data into code and so reach a dunder. Do the lookup "
                                              f"directly."), block=f"uses .{node.attr}")
            elif _chain_module(node.value, bindings) is not None:
                # attribute of a safe module, however deep (json.decoder.x): resolve it for real
                mod = _chain_module(node.value, bindings)
                full = getattr(mod, "__name__", "the module")
                obj = getattr(mod, node.attr, _MISSING)
                if node.attr.startswith("_"):
                    add("error", _fmt(node.lineno, f"reads the private {full}.{node.attr}, which reaches past "
                                                   f"the public interface. Use a public value."),
                        block=f"reads {full}.{node.attr}")
                elif obj is _MISSING:
                    add("error", _fmt(node.lineno, f"reads {full}.{node.attr}, which the module does not have. "
                                                   f"Use a name it really has."), block=f"reads missing {full}.{node.attr}")
                elif _ismodule(obj) and not _module_is_safe(getattr(obj, "__name__", "")):
                    add("error", _fmt(node.lineno, f"reaches the module {getattr(obj, '__name__', node.attr)} "
                                                   f"through {full}.{node.attr}, which is outside the "
                                                   f"calculation. Remove it."),
                        block=f"reaches module {full}.{node.attr}")
                elif _ismodule(obj) and id(node) not in owners:
                    add("warn", _fmt(node.lineno, HANDED_ON.format(name=f"{full}.{node.attr}")),
                        block=f"hands on the module {full}.{node.attr}")
                elif not _ismodule(obj) and _not_its_own(full, node.attr, obj):
                    add("error", _fmt(node.lineno, f"uses {_not_its_own(full, node.attr, obj)}. A strategy "
                                                   f"decides only from candles and params. Remove it."),
                        block=f"uses {full}.{node.attr}")
            elif node.attr.startswith("_") and not (isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")):
                add("warn", _fmt(node.lineno, f"reads the private attribute {node.attr!r}, which this check "
                                              f"cannot follow. Use the public value instead."),
                    block=f"reads the private attribute {node.attr!r}")
            elif node.attr not in PLAIN_ATTRS and node.attr not in own_attrs:
                add("warn", _fmt(node.lineno, f"reads .{node.attr}, which is not something plain data has, so "
                                              f"this check cannot follow it."), block=f"reads .{node.attr}")
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in bindings \
                and id(node) not in owners:
            # `r = random`, `f(json)`, `[math]`: once a module travels under another name, what is
            # reached through it can no longer be checked. Only `module.name` can.
            add("warn", _fmt(node.lineno, HANDED_ON.format(name=node.id)), block=f"hands on the module {node.id}")
        elif hasattr(ast, "MatchClass") and isinstance(node, ast.MatchClass):
            # ``case X(name=y)`` and ``case X(y)`` read attributes without a dot
            add("warn", _fmt(node.lineno, "matches on a class pattern, which reads attributes this check "
                                          "cannot follow. Use a plain if."), block="matches on a class pattern")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and _REACHING_TEXT.search(node.value):
            add("warn", _fmt(node.lineno, f"has the text {node.value[:60]!r}, which names an interpreter "
                                          f"internal. A strategy has no need for one."),
                block=f"text {node.value[:60]!r}")
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            add("warn", _fmt(node.lineno, "uses a bare 'except:', which hides every error, including the "
                                          "bugs these checks look for. Catch the specific exception you "
                                          "expect, e.g. 'except (TypeError, ValueError)'."))

    # Pass 3: dangerous and dynamic builtins, by scope, so a local variable that happens to be
    # named like a builtin (open = candles[-1]["open"]) is not mistaken for the builtin.
    _scan_builtin_names(tree, add)

    # module-level names and the mutable ones among them, for the state check
    module_names: Dict[str, int] = {}
    module_mutables: Dict[str, int] = {}
    _MUT = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets = [node.target]
        for t in targets:
            if isinstance(t, ast.Name):
                module_names.setdefault(t.id, node.lineno)
                val = getattr(node, "value", None)
                if isinstance(val, _MUT) or (isinstance(val, ast.Call) and isinstance(val.func, ast.Name)
                                             and val.func.id in ("list", "dict", "set")):
                    module_mutables.setdefault(t.id, node.lineno)

    # module-level state written from a function
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        hit = None
        for sub in ast.walk(node):
            if isinstance(sub, ast.Global) and any(n in module_names for n in sub.names):
                hit = next((n, sub.lineno) for n in sub.names if n in module_names)
                break
            if isinstance(sub, ast.AugAssign) and isinstance(sub.target, ast.Name) and sub.target.id in module_mutables:
                hit = (sub.target.id, sub.lineno)
                break
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) \
                    and isinstance(sub.func.value, ast.Name) and sub.func.value.id in module_mutables \
                    and sub.func.attr in MUTATORS:
                hit = (sub.func.value.id, sub.lineno)
                break
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id in module_mutables:
                        hit = (t.value.id, sub.lineno)
                        break
            if hit:
                break
        if hit:
            nm, ln = hit
            add("warn", _fmt(ln, f"writes the module-level {nm!r} from inside a function, so one call "
                                 f"can change what the next call does. A strategy must be a pure "
                                 f"function; keep that value inside the function or derive it each call."))
    return errors, warnings, blocks


# ---------------------------------------------------------------- scope-aware builtin names -

_DUNDER_NAMES = {"__builtins__", "__loader__", "__spec__", "__import__", "__debug__"}
_SCOPE_EXPR = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _target_names(target, out: Set[str]) -> None:
    if isinstance(target, ast.Name):
        out.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for e in target.elts:
            _target_names(e, out)
    elif isinstance(target, ast.Starred):
        _target_names(target.value, out)


def _function_bound_names(fn) -> Set[str]:
    """Names local to a function scope: its arguments, plus every name it binds in its own body
    (assignments, for/with/except targets, walrus, nested def/class/import), minus names it
    declares global or nonlocal. Nested function and comprehension bodies are separate scopes and
    are not descended into."""
    bound: Set[str] = set()
    declared_elsewhere: Set[str] = set()
    a = fn.args
    for arg in list(getattr(a, "posonlyargs", [])) + list(a.args) + list(a.kwonlyargs):
        bound.add(arg.arg)
    if a.vararg:
        bound.add(a.vararg.arg)
    if a.kwarg:
        bound.add(a.kwarg.arg)
    body = [fn.body] if isinstance(fn, ast.Lambda) else list(fn.body)

    def handle(node):
        # Record what this node binds, then recurse into its children in the SAME scope. A nested
        # function, class or comprehension is a separate scope: record the name it binds (a def or
        # class), but do not descend into its body.
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            declared_elsewhere.update(node.names)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
            return
        if isinstance(node, _SCOPE_EXPR):
            return
        if isinstance(node, ast.Assign):
            for t in node.targets:
                _target_names(t, bound)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            _target_names(node.target, bound)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            _target_names(node.target, bound)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                if al.name != "*":
                    bound.add((al.asname or al.name).split(".")[0])
        elif isinstance(node, ast.withitem):
            if node.optional_vars:
                _target_names(node.optional_vars, bound)
        elif isinstance(node, ast.ExceptHandler):
            if node.name:
                bound.add(node.name)
        for child in ast.iter_child_nodes(node):
            handle(child)

    for stmt in body:
        handle(stmt)
    return bound - declared_elsewhere


def _comp_targets(node) -> Set[str]:
    out: Set[str] = set()
    for gen in node.generators:
        _target_names(gen.target, out)
    return out


def _scan_builtin_names(tree: ast.AST, add) -> None:
    """Flag a dangerous or dynamic builtin used as a name, but only where it is really the
    builtin -- not where an enclosing function (parameter, assignment, for/with/except target)
    has bound that name to something of its own. Module and class bodies never shadow, and a name
    declared ``global`` is never a local shadow."""
    # A name any function declares ``global`` is looked up at the top there, so it never counts
    # as somebody's local variable.
    global_names = {n for node in ast.walk(tree) if isinstance(node, ast.Global) for n in node.names}

    def visit(node, scopes: List[Set[str]]):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            # Only the body is inside the function. Decorators, defaults and annotations are
            # worked out outside it: in ``def f(open=open)`` the second ``open`` is the builtin.
            body = [node.body] if isinstance(node, ast.Lambda) else node.body
            inner = scopes + [_function_bound_names(node) - global_names]
            inside = {id(n) for n in body}
            for child in ast.iter_child_nodes(node):
                visit(child, inner if id(child) in inside else scopes)
            return
        if isinstance(node, _SCOPE_EXPR) and not isinstance(node, ast.Lambda):
            inner = scopes + [_comp_targets(node) - global_names]
            visit(node.generators[0].iter, scopes)   # the first list is read outside, as Python does
            for child in ast.iter_child_nodes(node):
                if child is node.generators[0]:
                    for part in [child.target, *child.ifs]:
                        visit(part, inner)
                else:
                    visit(child, inner)
            return
        if isinstance(node, (ast.arg, ast.Name)):
            name = node.arg if isinstance(node, ast.arg) else node.id
            if _is_dunder(name) or name in _DUNDER_NAMES:   # bound or read, in any scope
                add("error", _fmt(node.lineno, f"uses {name}, an interpreter internal a strategy never "
                                               f"needs. Remove it."), block=f"uses {name}")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if any(node.id in s for s in scopes):
                pass  # a local variable of that name, not the builtin
            elif node.id in DANGEROUS_BUILTINS:
                add("error", _fmt(node.lineno, f"uses {node.id}, which runs code or reaches outside the "
                                               f"calculation (whether called or kept as a value). A strategy "
                                               f"never needs it; remove it."), block=f"uses {node.id}")
            elif node.id in DYNAMIC_BUILTINS:
                add("warn", _fmt(node.lineno, f"uses {node.id}, dynamic access to names or attributes by "
                                              f"string, an easy way to reach things a strategy should not. "
                                              f"Access the value you want directly."), block=f"uses {node.id}")
        for child in ast.iter_child_nodes(node):
            visit(child, scopes)

    visit(tree, [])


# ---------------------------------------------------------------- param & lookback warnings -

def _read_params(tree: ast.AST) -> set:
    """Literal string keys the code reads from ``params`` (params.get("x") / params["x"])."""
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "params" \
                and node.func.attr in ("get", "pop", "setdefault") and node.args:
            a = node.args[0]
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                keys.add(a.value)
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "params":
            idx = node.slice
            if isinstance(idx, ast.Constant) and isinstance(idx.value, str):
                keys.add(idx.value)
    return keys


def _param_line(src: str, key: str) -> Optional[int]:
    """Best-effort line of a param key inside strategy.md (not shown; used for the message)."""
    for i, line in enumerate(src.splitlines(), 1):
        if line.strip().startswith(key + ":"):
            return i
    return None


def _params_opaque(tree: ast.AST) -> bool:
    """Is ``params`` handed on whole somewhere -- passed to a helper, aliased, spread with
    ``**params``, iterated, read with a non-literal key? Then we cannot know which keys the code
    reads, so we must not warn that a declared one is unused."""
    def is_params(n):
        return isinstance(n, ast.Name) and n.id == "params"
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and is_params(node.value):
            return True  # f(x=params) or f(**params)
        if isinstance(node, ast.Call):
            if any(is_params(a) or (isinstance(a, ast.Starred) and is_params(a.value)) for a in node.args):
                return True
            # params.items()/keys()/values(), or a .get/.pop with a non-literal key
            if isinstance(node.func, ast.Attribute) and is_params(node.func.value):
                if node.func.attr in ("items", "keys", "values", "copy"):
                    return True
                if node.func.attr in ("get", "pop", "setdefault") and node.args \
                        and not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                    return True
        if isinstance(node, ast.Assign) and is_params(node.value):
            return True
        if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)) and is_params(node.iter):
            return True
        if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops) \
                and any(is_params(c) for c in node.comparators):
            return True
        if isinstance(node, ast.Return) and is_params(node.value):
            return True
        if isinstance(node, ast.Subscript) and is_params(node.value):
            idx = node.slice
            if not (isinstance(idx, ast.Constant) and isinstance(idx.value, str)):
                return True  # params[variable]
    return False


def _param_warnings(tree: ast.AST, strategy, src: str) -> List[str]:
    out: List[str] = []
    declared = set(strategy.params)
    read = _read_params(tree)
    if not _params_opaque(tree):
        for key in sorted(declared - read):
            out.append(_fmt(_param_line(strategy_md(strategy), key) or 1,
                            f"the parameter {key!r} is set in strategy.md but never read in signal.py. "
                            f"Read it with params.get({key!r}, ...), or remove it so a backtest does not "
                            f"sweep a setting that does nothing.", where="strategy.md"))
    for key in sorted(read - declared):
        ln = _param_first_use(tree, key)
        out.append(_fmt(ln, f"reads the parameter {key!r} but strategy.md does not declare it under "
                            f"params:. Add it there with its default so a backtest can sweep it, or "
                            f"drop the read."))
    return out


def strategy_md(strategy) -> str:
    try:
        return (strategy.path / "strategy.md").read_text()
    except OSError:
        return ""


def _param_first_use(tree: ast.AST, key: str) -> Optional[int]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "params" and node.args:
            a = node.args[0]
            if isinstance(a, ast.Constant) and a.value == key:
                return node.lineno
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "params":
            idx = node.slice
            if isinstance(idx, ast.Constant) and idx.value == key:
                return node.lineno
    return None


def _lookback_warnings(tree: ast.AST, strategy) -> List[str]:
    """A declared lookback shorter than the largest fixed window the code can use, when that
    window is a plain integer literal (certain). Windows built from params are not flagged: their
    value is not known here, so flagging them would be guessing."""
    biggest = 0
    big_line = None
    for node in ast.walk(tree):
        # slicing a fixed tail: candles[-N:] / values[-N:]
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            lo = node.slice.lower
            if isinstance(lo, ast.UnaryOp) and isinstance(lo.op, ast.USub) \
                    and isinstance(lo.operand, ast.Constant) and isinstance(lo.operand.value, int):
                if lo.operand.value > biggest:
                    biggest, big_line = lo.operand.value, node.lineno
        # a warm-up guard: len(candles) < N
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Call) \
                and isinstance(node.left.func, ast.Name) and node.left.func.id == "len" \
                and len(node.comparators) == 1:
            c = node.comparators[0]
            if isinstance(c, ast.Constant) and isinstance(c.value, int) and c.value > biggest:
                biggest, big_line = c.value, node.lineno
    if biggest > strategy.lookback:
        return [_fmt(big_line, f"the code can use the last {biggest} bars, but strategy.md sets "
                               f"lookback: {strategy.lookback}, fewer than that. The engine passes only "
                               f"lookback bars, so the strategy may never warm up. Raise lookback to at "
                               f"least {biggest}.")]
    return []


# ---------------------------------------------------------------- synthetic candles ---------

_TF = 3_600_000  # 1h in ms; only the spacing matters to a strategy


def _same_signal(a: dict, b: dict) -> bool:
    """Equal decisions, treating two NaNs as equal so a (separate) non-finite-stop bug does not
    masquerade as non-determinism."""
    for k in ("action", "stop", "target", "reason"):
        x, y = a.get(k), b.get(k)
        if isinstance(x, float) and isinstance(y, float) and x != x and y != y:
            continue  # both NaN
        if x != y:
            return False
    return True


def _from_closes(closes: List[float], vol=1.0) -> List[dict]:
    """Build candles from a close series. ``vol`` is one number for every bar, or a list of the
    same length for a changing volume (so a volume-spike market can be built)."""
    out = []
    prev = closes[0]
    for i, c in enumerate(closes):
        c = max(0.01, c)
        o = max(0.01, prev)
        v = vol[i] if isinstance(vol, list) else vol
        out.append({"ts": i * _TF, "open": o, "high": max(o, c) + 0.5,
                    "low": max(0.01, min(o, c) - 0.5), "close": c, "volume": v})
        prev = c
    return out


def _with_inputs(candles: List[dict], inputs) -> List[dict]:
    """Declared inputs (``inputs:``) on each candle, as the engine gives them: a mix of values and
    unknowns (``None``), never a missing key."""
    for i, c in enumerate(candles):
        for k in inputs or ():
            c[k] = None if i % 5 == 4 else ((i % 7) - 3) * 0.5 if k == "funding" else 1000.0 + i
    return candles


def _markets(n: int, inputs=()) -> Dict[str, List[dict]]:
    """Several shapes of market, each n bars long. The first five are plain trends and noise; the
    last three are richer: a breakout out of a quiet range on a volume spike, a sharp fall and
    recovery, and a slow uptrend with regular pullbacks. Between them they fire most entry rules."""
    up = [100 + i * 0.5 for i in range(n)]
    down = [100 + (n - 1 - i) * 0.4 for i in range(n)]
    flat = [100.0 for _ in range(n)]
    choppy = [100 + 7 * math.sin(i / 2.3) + 2 * math.sin(i / 11.0) for i in range(n)]
    gappy = [100 + i * 0.1 + (9 if i % 13 == 0 else 0) for i in range(n)]

    quiet = max(10, int(n * 0.6))
    breakout = [100 + 0.6 * math.sin(i / 3.0) if i < quiet else 100 + 1.4 * (i - quiet) for i in range(n)]
    bvol = [1.0 if i < quiet else (6.0 if i < quiet + 5 else 2.0) for i in range(n)]

    mid = n // 2
    vshape = [100 - (40.0 * i / mid if i <= mid else 40.0 - 40.0 * (i - mid) / max(1, n - mid))
              for i in range(n)]

    pull = []
    base = 100.0
    for i in range(n):
        base += 0.4
        pull.append(base - (3.0 if i % 10 >= 7 else 0.0))  # a 3-bar pullback every ten bars

    out = {"rising": _from_closes(up), "falling": _from_closes(down), "flat": _from_closes(flat),
           "choppy": _from_closes(choppy), "gappy": _from_closes(gappy),
           "breakout": _from_closes(breakout, bvol), "v-reversal": _from_closes(vshape),
           "pullback-trend": _from_closes(pull)}
    return {k: _with_inputs(v, inputs) for k, v in out.items()}


def _windows(mk: List[dict], minw: int, n: int, cap: int = CHECK_WINDOW_SAMPLES) -> List[List[dict]]:
    """Growing windows of a market, as the engine feeds them bar by bar: from ``minw`` bars up
    to ``n``, sampled to at most ``cap`` windows so the check stays well under its time budget."""
    if n <= minw:
        return [mk[:n]] if mk else []
    step = max(1, (n - minw) // cap)
    ends = list(range(minw, n + 1, step))
    if ends[-1] != n:
        ends.append(n)
    return [mk[:e] for e in ends]


def _fn_line(strategy) -> int:
    try:
        tree = ast.parse((strategy.path / "signal.py").read_text())
    except Exception:  # noqa: BLE001
        return 1
    want = "generate_universe" if strategy.is_universe else "generate"
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == want:
            return node.lineno
    return 1


# ---------------------------------------------------------------- behavioural checks --------

#: Driver run in the child process. It puts the toolkit on the path, loads the strategy from its
#: folder and runs the behaviour checks, writing the result as text to the file it is given. What
#: writes the result, and what looks for a changed module, is taken hold of before the strategy loads
#: and kept in local names, so nothing the strategy replaces can change what is reported. It never reads the real home folder (OPENTRADINGAGENTS_HOME is a throwaway) and never imports
#: anything from the current directory (started with -I).
_CHILD_DRIVER = r"""
def main():
    import os, sys
    parent, folder, outpath = sys.argv[1], sys.argv[2], sys.argv[3]
    sys.path.insert(0, parent)
    write, text, kind = os.write, repr, type
    out = os.open(outpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    errors, warnings, fatal, changed = [], [], None, None
    try:
        from pathlib import Path
        from dashboard import spec, codecheck
        s, run, changed = spec.load_strategy(Path(folder)), codecheck._behavioural, codecheck._watch()
        errors, warnings = run(s)
    except BaseException as exc:  # noqa: BLE001 - reported back to the parent, never swallowed
        fatal = kind(exc).__name__
        try:
            fatal += ": %s" % exc
        except BaseException:  # noqa: BLE001 - an error of the strategy's own that cannot be shown
            pass
    if changed is not None:
        errors = changed() + errors
    left = text({"errors": errors, "warnings": warnings, "fatal": fatal}).encode("utf-8")
    while left:
        left = left[write(out, left):]
main()
"""


def _run_behaviour_sandboxed(strategy, raw: bytes) -> Tuple[List[str], List[str], Optional[str]]:
    """Run the behaviour checks in a separate, isolated Python process: a cleared environment, a
    throwaway folder as home and working directory, and a time limit so a strategy that loops for
    ever fails with a plain message instead of hanging validate. The result comes back as text.
    What runs is ``raw``, the very bytes that were scanned, written to a fresh folder: not the
    file again (it may have changed) and never a cached ``.pyc`` beside it. The third value says
    why nothing was checked, when nothing was.

    This is not a sandbox: a determined piece of code can still do damage in its own process. It
    keeps an accidental mistake away from the real home folder and stops a hang; it does not make
    untrusted code safe.
    """
    line = _fn_line(strategy)
    toolkit_parent = str(Path(spec.__file__).resolve().parent.parent)
    home = tempfile.mkdtemp(prefix="opentradingagents-codecheck-")
    outpath = os.path.join(home, "result.json")
    # A minimal environment: enough to start Python, nothing of the user's. -I already ignores
    # PYTHON* variables and the user site; the toolkit path is injected inside the driver.
    env = {k: v for k, v in (
        ("PATH", os.environ.get("PATH", "")),
        ("HOME", home), ("TMPDIR", home), ("OPENTRADINGAGENTS_HOME", home),
        ("SYSTEMROOT", os.environ.get("SYSTEMROOT", "")),  # Windows needs this to start Python
    ) if v}
    # Start the child in its own process group (session) so that, on a timeout, the whole group
    # can be killed -- not just the child, which might have left grandchildren behind.
    popen_kwargs = {}
    if hasattr(os, "setsid"):
        popen_kwargs["start_new_session"] = True
    try:
        run_dir = Path(home) / "strategy" / Path(strategy.path).name
        run_dir.mkdir(parents=True)
        (run_dir / "signal.py").write_bytes(raw)
        shutil.copyfile(strategy.path / "strategy.md", run_dir / "strategy.md")
        folder = str(run_dir)
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-c", _CHILD_DRIVER, toolkit_parent, folder, outpath],
                cwd=home, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **popen_kwargs)
        except (OSError, ValueError) as e:  # a separate process could not be started here
            return ([], [_fmt(line, f"the behaviour checks were skipped: a separate Python process could "
                                    f"not be started ({type(e).__name__}). The static checks still ran.")],
                    "a separate Python process could not be started")
        try:
            proc.communicate(timeout=BEHAVIOUR_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            _kill_process_group(proc)
            proc.communicate()
            return ([_fmt(line, f"the strategy did not finish within {BEHAVIOUR_TIMEOUT_S} seconds, so it "
                                f"was stopped. generate must return quickly; look for an unbounded loop "
                                f"or something it waits on.")], [], None)
        try:
            data = ast.literal_eval(Path(outpath).read_text(encoding="utf-8"))
        except (OSError, ValueError, SyntaxError):
            return ([], [_fmt(line, "the behaviour checks were skipped: the check process returned no "
                                    "result. The static checks still ran.")],
                    "the check process returned no result")
        if data.get("fatal"):
            return (list(data["errors"]),
                    [_fmt(line, f"the behaviour checks were skipped: {data['fatal']}. The static "
                                f"checks still ran.")], "the check process stopped early")
        return list(data.get("errors") or []), list(data.get("warnings") or []), None
    finally:
        shutil.rmtree(home, ignore_errors=True)


def _kill_process_group(proc) -> None:
    """Kill the child and anything it started. Use the process group where the platform has one."""
    try:
        if hasattr(os, "killpg") and hasattr(os, "getpgid"):
            os.killpg(os.getpgid(proc.pid), signal_mod.SIGKILL)
        else:
            proc.kill()
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            pass


def _watch():
    """Remember every public name of the modules a strategy shares with the app, and return a function
    that says which ones changed since. A second look behind ``_Shared``, for a way round it: it runs in
    the check process, holds what it compares with, and calls nothing by a name that could be replaced."""
    for name in ALLOWED_STDLIB | ALLOWED_TOOLKIT:
        _resolve_module(name)   # now, not when the strategy first imports it
    gone, boxes = object(), (dict, list, set)
    held = [(f"{name}.{k}", vars(m), k, v, type(v)(v) if type(v) in boxes else None)
            for name, m in list(sys.modules.items())
            if _ismodule(m) and (_module_root(name) in ALLOWED_STDLIB or _module_root(name) in ("builtins", "dashboard"))
            for k, v in list(vars(m).items()) if not k.startswith("_")]

    def changed() -> List[str]:
        return [f"signal.py line 1: changes {what} while it runs, which the app and every other strategy share. "
                f"Keep it in a name of your own."
                for what, names, k, v, was in held
                if names.get(k, gone) is not v or (was is not None and v != was)]
    return changed


def _behavioural(strategy) -> Tuple[List[str], List[str]]:
    if strategy.is_universe:
        return _behavioural_universe(strategy)
    return _behavioural_single(strategy)


def _behavioural_single(strategy) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    line = _fn_line(strategy)
    n = min(max(strategy.lookback, 50), CHECK_MAX_BARS)
    minw = min(strategy.lookback, 50)
    try:
        fn = spec._load_generate(strategy.path / "signal.py", strategy.name, "generate")
    except Exception as e:  # noqa: BLE001
        return [_fmt(line, f"signal.py could not be loaded to test it: {e}. Fix the import or "
                           f"top-level error so the function can run.")], warnings
    params = dict(strategy.params)

    def call(candles, position):
        return spec.normalize_signal(fn(candles, dict(params), position))

    seen = set()

    def add(bucket, msg, key=None):
        # Dedupe by `key` so a mistake found on several markets or windows is reported once,
        # with one representative example, instead of flooding the output.
        k = key if key is not None else msg
        if k not in seen:
            seen.add(k)
            bucket.append(msg)

    ins = list(strategy.inputs or [])
    mkts = _markets(n, ins)

    # (2a) same input twice, with a different call in between, gives the same output
    try:
        r1 = call(mkts["choppy"], "flat")
        call(mkts["falling"], "flat")          # a different call in between
        r2 = call(_markets(n, ins)["choppy"], "flat")  # a fresh, identical input
        if not _same_signal(r1, r2):
            add(errors, _fmt(line, "returns different decisions for the same candles depending on when "
                                   "or in what order it is called. It is reading a clock, a random "
                                   "number or state kept between calls. Decide only from the candles "
                                   "and params passed in."))
    except spec.SpecError:
        pass  # a bad return value is reported by the stop/action loop below
    except Exception:  # noqa: BLE001 - a crash is reported by the robustness loop below
        pass

    # (2b) the call does not change the candles or params it was given
    try:
        mk = _markets(n, ins)["choppy"]
        before_c = copy.deepcopy(mk)
        p = dict(params)
        before_p = copy.deepcopy(p)
        spec.normalize_signal(fn(mk, p, "flat"))
        if mk != before_c:
            add(errors, _fmt(line, "changes the candles it is given. The same list is reused for the "
                                   "next bar, so this corrupts later decisions. Read the candles; never "
                                   "write to them (copy first if you must)."))
        if p != before_p:
            add(errors, _fmt(line, "changes the params it is given, so a later call sees different "
                                   "settings. Treat params as read-only; copy it before changing a copy."))
    except (spec.SpecError, Exception):  # noqa: BLE001
        pass

    # (3) entries, stops, finite numbers, known action. The engine calls generate on a growing
    # window, bar by bar, so an entry fires on the bar its condition is met -- not only the last
    # one. We sample windows across each market and check every signal, which is how a wrong-side
    # stop or a no-stop entry shows up at all.
    for name, mk in mkts.items():
        for sub in _windows(mk, minw, n):
            close = sub[-1]["close"]
            for pos in ("flat", "long", "short"):
                try:
                    sig = call(sub, pos)
                except spec.SpecError as e:
                    add(errors, _fmt(line, f"returns something validate cannot use on the {name} "
                                           f"market when {pos}: {e}. Return {{'action': 'long'|"
                                           f"'short'|'flat'|'hold', 'stop': float|None, 'target': "
                                           f"float|None, 'reason': str}} every time."), key="bad-return")
                    continue
                except Exception:  # noqa: BLE001 - reported by the robustness loop
                    continue
                act, stop, target = sig["action"], sig["stop"], sig["target"]
                # Stop checks apply to a NEW entry or a flip (act != position), where the stop
                # sizes the trade and so must be on the right side. When the strategy is only
                # maintaining a position it already holds (act == position), it may return an
                # updated trailing stop that has crossed the price -- that means "exit", which the
                # engine handles -- so a "wrong side" there is not a bug.
                if act in ("long", "short") and act != pos:
                    if stop is None:
                        add(errors, _fmt(line, f"enters a {act} on the {name} market with no stop. An "
                                               f"entry with no stop is refused by the risk gate (it sets "
                                               f"the position size), so the trade never happens. Return "
                                               f"a stop price with every entry."), key="no-stop")
                    elif not math.isfinite(stop):
                        add(errors, _fmt(line, f"enters a {act} on the {name} market with a stop that is "
                                               f"not a finite number ({stop}). Compute a real price; a "
                                               f"NaN or infinity switches the risk check off."), key="stop-nonfinite")
                    elif act == "long" and stop >= close:
                        add(errors, _fmt(line, f"enters a long on the {name} market with the stop at "
                                               f"{stop:g} at or above the last close {close:g}. A long's "
                                               f"stop must be below the price, or it is hit at once. "
                                               f"Subtract the stop distance, do not add it."), key="stop-side-long")
                    elif act == "short" and stop <= close:
                        add(errors, _fmt(line, f"enters a short on the {name} market with the stop at "
                                               f"{stop:g} at or below the last close {close:g}. A short's "
                                               f"stop must be above the price. Add the stop distance, do "
                                               f"not subtract it."), key="stop-side-short")
                if target is not None and not math.isfinite(target):
                    add(errors, _fmt(line, f"returns a target that is not a finite number ({target}) on "
                                           f"the {name} market. Compute a real price or return None."),
                        key="target-nonfinite")

    # (4) crashes on a short history, flat prices or zero volume (e.g. dividing by zero). The
    # flat market is genuinely degenerate (every OHLC equal) so a divide by the high-low range,
    # or by a return of zero, is actually exercised.
    dead_flat = [{"ts": i * _TF, "open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0,
                  "volume": 1.0} for i in range(n)]
    crash = {"flat": _with_inputs(dead_flat, ins), "zero-volume": _with_inputs(_from_closes(
        [100 + 3 * math.sin(i / 2.3) for i in range(n)], vol=0.0), ins), "gappy": _markets(n, ins)["gappy"]}
    if ins:   # and the newest candle with every input unknown, as when a source is late
        ch = _markets(n, ins)["choppy"]
        crash["inputs-unknown"] = ch[:-1] + [{**ch[-1], **{k: None for k in ins}}]
    for name, mk in list(crash.items()):
        for length in (minw, n):
            sub = mk[:length]
            if not sub:
                continue
            for pos in ("flat", "long", "short"):
                try:
                    call(sub, pos)
                except spec.SpecError:
                    pass  # a bad return is already covered above
                except ZeroDivisionError:
                    add(errors, _fmt(line, f"divides by zero on the {name} market ({length} bars). This "
                                           f"happens on flat prices or zero volume. Guard the "
                                           f"denominator: return 'hold' when it would be zero."),
                        key="divide-by-zero")
                except Exception as e:  # noqa: BLE001
                    add(errors, _fmt(line, f"crashes on the {name} market ({length} bars): "
                                           f"{type(e).__name__}: {e}. Handle a short or degenerate "
                                           f"history by returning 'hold' until the indicators are ready."),
                        key=f"crash-{type(e).__name__}")

    # (2c) does the decision on the SAME newest bar change when it is given more past bars? Both
    # windows END on the same bar; the longer one just has more history before it. A strategy
    # that reads only a fixed recent window (a plain SMA) gives the same answer; one whose value
    # carries forward (Wilder's RSI/ATR, a trailing state) can differ, which is the hint.
    try:
        full = mkts["choppy"]
        short_sig = call(full[n - minw:n], "flat")  # last minw bars
        long_sig = call(full[:n], "flat")           # all n bars, same final bar
        if n > minw and short_sig["action"] != long_sig["action"] \
                and short_sig["action"] in ("long", "short", "flat") \
                and long_sig["action"] in ("long", "short", "flat"):
            add(warnings, _fmt(line, f"the decision on the newest bar changes when the strategy is given "
                                     f"{n} past bars instead of {minw}, with the same recent bars. This "
                                     f"can be normal for a running indicator like Wilder's RSI or ATR, "
                                     f"but check it is not reading bars older than lookback as an anchor."))
    except (spec.SpecError, Exception):  # noqa: BLE001
        pass

    return errors, warnings


def _behavioural_universe(strategy) -> Tuple[List[str], List[str]]:
    """Ranking strategies implement generate_universe and return target weights, not a stop, so
    the checks are: same input twice gives the same weights, the call does not change its inputs,
    weights are finite, and it does not crash on a short or degenerate history."""
    errors: List[str] = []
    warnings: List[str] = []
    line = _fn_line(strategy)
    # The engine never calls generate_universe with fewer than max(lookback, 50) bars, so the
    # check gives it the full declared lookback (capped only to bound runtime). A ranking strategy
    # with, say, a 365 day lookback is then tested with enough history, not cut short.
    n = min(max(strategy.lookback, 50), CHECK_UNIVERSE_MAX_BARS)
    minw = n
    syms = ["AAAUSDT", "BBBUSDT", "CCCUSDT"]
    try:
        fn = spec._load_generate(strategy.path / "signal.py", strategy.name, "generate_universe")
    except Exception as e:  # noqa: BLE001
        return [_fmt(line, f"signal.py could not be loaded to test it: {e}. Fix the import or "
                           f"top-level error so the function can run.")], warnings
    params = dict(strategy.params)

    def basket(length):
        mk = _markets(length, strategy.inputs or ())
        shapes = list(mk.values())
        return {syms[i]: shapes[i] for i in range(len(syms))}

    def call(candles):
        w = fn(candles, dict(params), {})
        return spec.normalize_weights(w, set(candles), strategy.risk["max_leverage"],
                                      allow_short=strategy.risk["allow_short"])

    seen = set()

    def add(bucket, msg):
        if msg not in seen:
            seen.add(msg)
            bucket.append(msg)

    try:
        r1 = call(basket(n))
        call(basket(n))
        r2 = call(basket(n))
        if r1 != r2:
            add(errors, _fmt(line, "returns different weights for the same candles depending on when or "
                                   "in what order it is called. It is reading a clock, a random number "
                                   "or state kept between calls. Decide only from the candles given."))
    except spec.SpecError as e:
        add(errors, _fmt(line, f"returns weights validate cannot use: {e}. Return a dict of symbol -> "
                               f"signed fraction of equity, e.g. {{'AAAUSDT': 0.1, 'BBBUSDT': -0.1}}."))
    except Exception:  # noqa: BLE001
        pass

    try:
        b = basket(n)
        before = copy.deepcopy(b)
        p = dict(params)
        before_p = copy.deepcopy(p)
        fn(b, p, {})
        if b != before:
            add(errors, _fmt(line, "changes the candles it is given; the same lists are reused next "
                                   "rebalance. Read them, never write to them."))
        if p != before_p:
            add(errors, _fmt(line, "changes the params it is given. Treat params as read-only."))
    except (spec.SpecError, Exception):  # noqa: BLE001
        pass

    for length in (minw, n):
        try:
            call(basket(length))
        except spec.SpecError:
            pass
        except ZeroDivisionError:
            add(errors, _fmt(line, f"divides by zero with {length} bars of history. Guard the "
                                   f"denominator and return an empty dict until the inputs are ready."))
        except Exception as e:  # noqa: BLE001
            add(errors, _fmt(line, f"crashes with {length} bars of history: {type(e).__name__}: {e}. "
                                   f"Return an empty dict until there is enough history."))

    return errors, warnings
