"""The strict reading of code that Auto ideas wrote, before anything of it is imported or run.

``codecheck`` knows what is dangerous and what is fine, and a person reads their strategy too. Nobody
reads this code, so here it is the other way round: only what is on these short lists may be in it, and
everything else is refused, also what nobody thought of. It is parsed, never run (``problems``).

This is the first of two walls. What passes still runs only in a locked process (``locked_code``), so a
way round this list reaches no file, no key and no network. The agent is told the same lists (``RULES``).
"""
import ast
import re
from typing import Dict, List, Optional

MAX_CHARS, MAX_NODES, MAX_TEXT = 12_000, 3_000, 300
MAX_COUNT = 100_000             # the largest number written into range() or beside a list that is repeated

#: The functions of ``indicators.py`` it may use, by what they are for, as the agent reads them. A new one is added here and nowhere else.
HELPERS = (
    ("prices", "closes(c) highs(c) lows(c) volumes(c) typical(c) true_range(c); heikin_ashi(c) -> candles"),
    ("averages", "sma(v,n) ema(v,n) wma(v,n) hma(v,n) dema(v,n) tema(v,n) kama(v,n) smooth(v,n,'ema'|'sma'|'wma'|'rma') "
                 "super_smoother(v,n) vwma(c,n) vwap(c)"),
    ("momentum", "rsi(v,14) roc(v,n) streak(v) williams_r(c,14) cci(c,20); macd(v) -> line, signal, histogram; stochastic(c,14) -> k, d"),
    ("trend", "adx(c,14) -> adx, plus, minus; aroon(c,25) -> up, down; supertrend(c,10,3.0) -> line, direction; "
              "parabolic_sar(c) -> dots, direction; ichimoku(c) -> conversion, base, cloud_a, cloud_b"),
    ("volume", "obv(c) mfi(c,14) cmf(c,20) volume_zscore(c,20); volume_profile(c) -> poc, vah, val"),
    ("bands", "highest(v,n) lowest(v,n); bollinger(v,20,2.0), keltner(c,20,2.0) and donchian(c,20) -> middle, upper, lower"),
    ("volatility", "atr(c,14) atr_active(c,14) choppiness(c,14) "
                   "realised_vol(c,20,'close'|'parkinson'|'garman_klass'|'rogers_satchell'|'yang_zhang')"),
    ("statistics", "stdev(v,n) zscore(v,n) percentile_rank(v,n) slope(v,n) linreg(v,n) r_squared(v,n) correlation(v,w,n) "
                   "efficiency_ratio(v,n)"),
    ("time, UTC", "calendar(c) -> hour, weekday, day, days_left, month, year; period_levels(c,'day'|'week'|'month') -> open, high, low, "
                  "prev_open, prev_high, prev_low, prev_close; pivot_levels(c,'day','floor'|'fibonacci'|'camarilla'|'woodie') -> p, r1..r3, "
                  "s1..s3; session_range(c,start_hour,end_hour) -> open, high, low, close, ago; higher_candles(c,hours) -> finished larger "
                  "candles with i"),
    ("events", "swings(c) -> i, price, kind; zigzag(c,percent) -> i, price, kind, known_i; structure(c) -> i, kind, direction, level; "
               "fair_value_gaps(c) -> i, kind, bottom, top, filled_i; order_blocks(c) -> i, kind, bottom, top, broke_at_i, mitigated_i; "
               "liquidity_levels(c) -> price, kind, touches, last_i, swept_i; divergences(c,line) -> i, kind, hidden; "
               "candle_patterns(c) -> i, name, direction; crossed_above(v,w) and crossed_below(v,w), on the last candle -> True or False"),
)
INDICATORS = tuple(re.findall(r"(\w+)\(", " ".join(text for _, text in HELPERS)))
_LIST = "\n".join(f"  {what}: {text}" for what, text in HELPERS)
#: ``import math`` and ``import statistics``, then only these names of them.
MODULES: Dict[str, tuple] = {
    "math": ("acos", "asin", "atan", "atan2", "ceil", "copysign", "cos", "cosh", "e", "exp", "fabs", "floor", "fmod", "fsum",
             "hypot", "inf", "isclose", "isfinite", "isinf", "isnan", "log", "log10", "log1p", "log2", "nan", "pi", "pow", "sin",
             "sinh", "sqrt", "tan", "tanh", "tau", "trunc"),
    "statistics": ("fmean", "mean", "median", "pstdev", "pvariance", "quantiles", "stdev", "variance"),
}
#: ``from X import name``: only these.
NAMES: Dict[str, tuple] = {
    **MODULES, "dashboard.indicators": INDICATORS, "collections": ("defaultdict", "deque"),
    "typing": ("Any", "Dict", "List", "Optional", "Sequence", "Tuple"),
}
BUILTINS = ("abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "int", "isinstance", "len", "list", "map",
            "max", "min", "pow", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip")
#: Methods of plain lists, dicts, sets, texts and deques. Nothing else may follow a dot.
METHODS = ("append", "extend", "insert", "pop", "sort", "reverse", "index", "count", "copy", "get", "items", "keys", "values",
           "update", "setdefault", "add", "remove", "clear", "appendleft", "popleft", "join", "split", "strip", "startswith",
           "endswith", "lower", "upper")
#: Kinds of code that may be in it: a list of what is fine, so a kind Python gets later is refused too. Not on it: class, while, try, raise, with, global, nonlocal, yield, async,
#: del, assert, match, decorators, import *.
ALLOWED = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.If,
    ast.Break, ast.Continue, ast.Pass, ast.Expr, ast.Import, ast.ImportFrom, ast.alias, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Lambda,
    ast.IfExp, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.Compare, ast.Call,
    ast.keyword, ast.JoinedStr, ast.FormattedValue, ast.Constant, ast.Attribute, ast.Subscript, ast.Starred, ast.Name, ast.List,
    ast.Tuple, ast.Slice, ast.NamedExpr, ast.expr_context, ast.boolop, ast.operator, ast.unaryop, ast.cmpop)
#: What code is called when it is refused, where Python's own name for it says little.
CALLED = {"ClassDef": "class", "GeneratorExp": "generator", "AsyncFunctionDef": "async", "TryStar": "try", "Delete": "del"}

_PLAIN_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
#: Names Python uses for its own insides, also when they are only in a text.
_INSIDES = re.compile(r"__|\b(?:gi|cr|ag|tb|f|co|func)_[a-z]+\b")

RULES = f"""- Imports, at the top only, and only these: import math; import statistics; from dashboard.indicators import NAME
  (the list below); from collections import deque, defaultdict; from typing import Any, Dict, List, Optional, Sequence, Tuple.
  Of math only the plain number functions, of statistics only {', '.join(MODULES['statistics'])}.
  Never change, replace or store anything on what you import. There is one file: no helper files.
- Only functions, no classes, no decorators. No while, try, raise, with, global, nonlocal, yield, del, assert or print.
- Built-in functions: only {', '.join(BUILTINS)}.
- After a dot: only the usual methods of lists, dicts, sets and texts ({', '.join(METHODS)}). No .format: use an f-string.
- Import a name as it is, without "as". Outside functions: only imports, functions and constants that are a number, a text or a tuple of them. Nothing is kept there.
- No name starts with an underscore. No name or text holds two underscores. At most {MAX_CHARS} characters.
- The names of dashboard.indicators. c: candles, v and w: lists of numbers, n: how many candles. Each gives one value per candle, None
  while warming up and never a look ahead; after an arrow: what it gives instead, several lists, or dicts with those keys. A swing at i
  is known only at i + 2. donchian, highest and lowest count this candle too: a breakout compares with the value before it.
  Do not give a variable the name of a function you import.
{_LIST}"""


def problems(code: str) -> List[str]:
    """What is not allowed in it, in sentences the agent can act on. Empty: every part is on a list."""
    if len(code) > MAX_CHARS:
        return [f"signal_py is longer than {MAX_CHARS} characters."]
    if "\0" in code or re.search(r"coding[:=]", "\n".join(code.splitlines()[:2])):
        return ["signal_py must be plain text without a coding line."]
    try:
        tree = ast.parse(code)
        nodes = list(ast.walk(tree))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        line = getattr(e, "lineno", None)
        return [f"signal_py does not parse{f' (line {line})' if line else ''}: {str(getattr(e, 'msg', '') or type(e).__name__)[:120]}."]
    if len(nodes) > MAX_NODES:
        return ["signal_py is too large. Write a simpler rule."]
    out: List[str] = []

    def no(node: ast.AST, text: str) -> None:
        said = f"line {getattr(node, 'lineno', 1)}: {text}"
        if said not in out:
            out.append(said)

    written = list(_written(nodes))
    modules = {al.asname or al.name: al.name for n in nodes if isinstance(n, ast.Import) for al in n.names}
    taken = {al.asname or al.name for n in nodes if isinstance(n, ast.ImportFrom) for al in n.names}   # imported names
    given = {name for name, _ in written} | set(modules) | taken
    after_dot = {id(n.value) for n in nodes if isinstance(n, ast.Attribute)}
    top = set(map(id, tree.body))
    for n in nodes:
        if not isinstance(n, ALLOWED):
            no(n, f"{CALLED.get(type(n).__name__, type(n).__name__.lower())} is not allowed here.")
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            if id(n) not in top:
                no(n, "imports go at the top of the file.")
            if any(al.asname for al in n.names):
                no(n, "import a name as it is, without \"as\".")
            _imports(n, no)
        elif isinstance(n, ast.FunctionDef):
            if n.decorator_list:
                no(n, "decorators are not allowed.")
            for d in [*n.args.defaults, *(d for d in n.args.kw_defaults if d is not None)]:
                if not _constant(d):
                    no(d, "a default value must be a number or a text.")
        elif isinstance(n, ast.Name):
            if isinstance(n.ctx, ast.Load) and n.id not in given and n.id not in BUILTINS:
                no(n, f"{n.id} is not a name that can be used here.")
            elif n.id in modules and id(n) not in after_dot:
                no(n, f"{n.id} may only be used as {n.id}.something.")
        elif isinstance(n, ast.Attribute):
            base = n.value.id if isinstance(n.value, ast.Name) else None
            if not isinstance(n.ctx, ast.Load):
                no(n, "nothing can be stored or changed after a dot.")
            elif base in modules:
                if n.attr not in MODULES.get(modules[base], ()):
                    no(n, f"{modules[base]}.{n.attr} is not on the list.")
            elif base in taken:
                no(n, f"{base} is imported: only call it.")
            elif isinstance(n.value, ast.Attribute) and isinstance(n.value.value, ast.Name) and n.value.value.id in modules:
                no(n, "what a module holds is only used as it is.")
            elif n.attr not in METHODS:
                no(n, f".{n.attr} is not on the list of methods.")
        elif isinstance(n, ast.Subscript):
            if not isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name) and n.value.id in taken:
                no(n, f"{n.value.id} is imported and cannot be changed.")
        elif isinstance(n, ast.Constant):
            _value(n, no)
        elif isinstance(n, ast.BinOp):
            pair = (n.left, n.right)
            if isinstance(n.op, ast.Pow) and all(_whole(x) is not None for x in pair):
                no(n, "write that number out.")
            if isinstance(n.op, ast.Mult) and any(isinstance(x, (ast.List, ast.Tuple, ast.JoinedStr)) or
                                                  isinstance(getattr(x, "value", None), str) for x in pair) \
                    and any((_whole(x) or 0) > MAX_COUNT for x in pair):
                no(n, "that is far too long a list.")
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "range":
            if any((_whole(a) or 0) > MAX_COUNT for a in n.args):
                no(n, "that loop is far too long.")
    for name, node in written:
        if name != "_" and (not _PLAIN_NAME.fullmatch(name) or _INSIDES.search(name)):
            no(node, f"{name[:40]} is not a plain name.")
        if name in BUILTINS or (not isinstance(node, ast.alias) and (name in modules or name in taken)):
            no(node, f"{name} is already the name of something else.")
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef)) or _is_text(n):
            continue
        value = n.value if isinstance(n, (ast.Assign, ast.AnnAssign)) else None
        if value is None or not _constant(value):
            no(n, "outside functions there may only be imports, functions and constants.")
    main = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "generate"]
    if len(main) != 1 or [a.arg for a in main[0].args.args] != ["candles", "params", "position"] or main[0].args.vararg \
            or main[0].args.kwonlyargs or main[0].args.kwarg or getattr(main[0].args, "posonlyargs", None):
        out.append("signal_py must define generate(candles, params, position), once.")
    return out[:12]


def _imports(n: ast.AST, no) -> None:
    if isinstance(n, ast.Import):
        for al in n.names:
            if al.name not in MODULES:
                no(n, f"import {al.name} is not allowed.")
        return
    allowed = NAMES.get(n.module or "") if not n.level else None
    for al in n.names:
        if allowed is None or al.name not in allowed:
            no(n, f"from {n.module or '.'} import {al.name} is not allowed.")


def _value(n: ast.Constant, no) -> None:
    v = n.value
    if v is None or isinstance(v, bool):
        return
    if isinstance(v, str):
        if len(v) > (MAX_TEXT if "\n" not in v else 2000):
            no(n, "that text is too long.")
        if _INSIDES.search(v):
            no(n, "a text may not hold names of Python's insides.")
    elif isinstance(v, int):
        if abs(v) > 10 ** 14:
            no(n, "that number is too large.")
    elif not isinstance(v, float):
        no(n, "only numbers and texts are allowed as values.")


def _is_text(n: ast.AST) -> bool:
    return isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)


def _constant(n: ast.AST) -> bool:
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        n = n.operand
    return isinstance(n, ast.Constant) or (isinstance(n, ast.Tuple) and all(map(_constant, n.elts)))


def _whole(n: ast.AST) -> Optional[int]:
    """The whole number a node is, written out or as a product of whole numbers. A power counts as huge."""
    if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
        return n.value
    if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult, ast.Pow)):
        a, b = _whole(n.left), _whole(n.right)
        if a is not None and b is not None:
            return a * b if isinstance(n.op, ast.Mult) else MAX_COUNT + 1
    return None


def _written(nodes: List[ast.AST]):
    """Every name the code gives to something, with where."""
    for n in nodes:
        if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
            yield n.id, n
        elif isinstance(n, ast.FunctionDef):
            yield n.name, n
        elif isinstance(n, ast.arg):
            yield n.arg, n
        elif isinstance(n, ast.keyword) and n.arg and (not _PLAIN_NAME.fullmatch(n.arg) or _INSIDES.search(n.arg)):
            yield n.arg, n.value
        elif isinstance(n, ast.alias) and n.asname:
            yield n.asname, n
