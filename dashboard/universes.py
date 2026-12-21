"""Named lists of markets for a pooled backtest (``backtest <name> --universe <list>``).

A list is a JSON file with symbols only, never prices or candles::

    {"name": "us-sector-etfs", "description": "...", "symbols": ["XLB", "XLC", ...],
     "source_hint": "yahoo", "timeframe_hint": "1d", "as_of": "2026-12-21", "note": "..."}

Built-in lists ship in ``dashboard/universes/``. A file of the same name in
``~/.opentradingagents/universes/<name>.json`` overrides a built-in one, and any other file
there adds a list of the user's own.

Not to be confused with a strategy's ``universe:`` block, which marks a strategy that ranks
markets against each other. A list here is just the markets a single-market rule is tested
across, one market at a time, with the results pooled.

Every built-in list is today's members, so a backtest over it carries survivorship bias; each
file's ``note`` says so.
"""
import json
from pathlib import Path
from typing import Dict, List

from . import state

BUILTIN_DIR = Path(__file__).resolve().parent / "universes"
MAX_SYMBOLS = 60
KEYS = ("name", "description", "symbols", "source_hint", "timeframe_hint", "as_of", "note")


def user_dir() -> Path:
    return state.home() / "universes"


def _files() -> Dict[str, Path]:
    """Every list by name; a user file wins over a built-in one of the same name."""
    out: Dict[str, Path] = {}
    for d in (BUILTIN_DIR, user_dir()):
        if d.is_dir():
            for p in sorted(d.glob("*.json")):
                out[p.stem] = p
    return out


def names() -> List[str]:
    return sorted(_files())


def validate(obj) -> List[str]:
    """Problems with a list, as plain sentences. Empty means it is usable."""
    if not isinstance(obj, dict):
        return ["a list must be a JSON object"]
    errors = []
    unknown = set(obj) - set(KEYS)
    if unknown:
        errors.append(f"unknown keys: {', '.join(sorted(unknown))}")
    if not isinstance(obj.get("name"), str) or not obj.get("name"):
        errors.append("name must be a non-empty string")
    syms = obj.get("symbols")
    if not isinstance(syms, list) or not all(isinstance(s, str) and s.strip() for s in syms):
        errors.append("symbols must be a list of symbol strings")
    elif len(syms) < 2:
        errors.append("symbols must list at least two markets")
    elif len(syms) > MAX_SYMBOLS:
        errors.append(f"symbols lists {len(syms)} markets; at most {MAX_SYMBOLS}")
    elif len({s.strip().upper() for s in syms}) != len(syms):
        errors.append("symbols lists a market twice")
    for k in ("description", "source_hint", "timeframe_hint", "as_of", "note"):
        if k in obj and obj[k] is not None and not isinstance(obj[k], str):
            errors.append(f"{k} must be a string")
    return errors


def get(name: str) -> Dict:
    """One list by name, validated. Raises ValueError with a plain sentence otherwise."""
    files = _files()
    path = files.get(name)
    if path is None:
        raise ValueError(f"no list named {name!r}. Lists: {', '.join(sorted(files)) or 'none'}")
    try:
        obj = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise ValueError(f"the list {name!r} in {path} is not valid JSON: {e}") from e
    bad = validate(obj)
    if bad:
        raise ValueError(f"the list {name!r} in {path} has problems: " + "; ".join(bad))
    out = {k: obj.get(k) for k in KEYS}
    out["symbols"] = [s.strip().upper() for s in obj["symbols"]]
    out["origin"] = "user" if path.parent == user_dir() else "built-in"
    out["path"] = str(path)
    return out


def summary() -> List[Dict]:
    """Every list, short form, for ``list --universes``. A broken user file is listed with
    its error rather than hiding the rest."""
    rows = []
    for n in names():
        try:
            u = get(n)
            rows.append({"name": n, "description": u["description"], "markets": len(u["symbols"]),
                         "symbols": u["symbols"], "source_hint": u["source_hint"],
                         "timeframe_hint": u["timeframe_hint"], "as_of": u["as_of"],
                         "origin": u["origin"]})
        except ValueError as e:
            rows.append({"name": n, "error": str(e)})
    return rows
