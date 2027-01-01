"""The building blocks an idea is made of: reasons, exits, market states, tools and data.

* **reason**, **exit** and **state** are written by hand in ``library/blocks/*.json``, each with the proof for
  it, the proof against it and links. Few and checked, in our own words.
* **tool** is an indicator or concept of the Library, with the facts of ``library/facts.json``: whether it can be
  written with the helpers an idea may use, and which data it needs. While that file is missing the plain
  helpers stand in (``BASIC``).
* **data** is what can be read beside the price (``inputs.py``).

Every block has the same shape: ``id, kind, name, line, detail, families, kinds, hold, needs, proof_for,
proof_against, stops_when, links, helpers``, and beside them ``strength``, ``words`` and ``buildable``. ``kinds`` are
kinds of market, ``families`` the kinds of idea of ``ideas.FAMILIES``. A reason that does not name a kind of market is
not proven there; it is not forbidden there.

Reads files only. A missing or broken file gives fewer blocks, never an error (``problems`` says what is wrong).
"""
import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import auto_gate, ideas, inputs, library

KINDS = ("reason", "exit", "state", "tool", "data")
MARKET_KINDS = ("crypto", "stocks", "commodities")
HOLDS = ("hours", "days", "weeks")
STRENGTHS = ("strong", "mixed", "weak", "unproven")
DIR = library.DIR / "blocks"
FACTS = library.DIR / "facts.json"
FILES = {"reason": "reasons.json", "exit": "exits.json", "state": "states.json"}
MAX_LIMIT = 200
#: How long a trade lasts where a tool of this speed says something.
SPEED_HOLD = {"fast": ("hours", "days"), "medium": HOLDS, "slow": ("days", "weeks")}

#: What stands in for the tools while library/facts.json is missing: helper -> (name, line, families).
BASIC: Dict[str, Tuple[str, str, Tuple[str, ...]]] = {
    "sma": ("Simple average", "The average price of the last candles, to see which side of normal the price is on.",
            ("trend", "mean_reversion", "momentum", "seasonality", "funding_positioning", "volatility", "pullback", "volume")),
    "ema": ("Fast average", "An average that counts the newest candles most, so it turns sooner.",
            ("trend", "momentum", "pullback", "funding_positioning")),
    "rsi": ("Relative strength index", "How one-sided the last rises and falls were, from 0 to 100.",
            ("mean_reversion", "momentum", "pullback", "volume")),
    "atr_active": ("Average range", "How far a normal candle moves, without the hours in which the real market sleeps.",
                   tuple(f for f in ideas.FAMILIES if f != "other")),
    "highest": ("Highest of a window", "The top of the last candles, the usual line for a break or a yearly high.",
                ("breakout", "momentum", "trend", "mean_reversion", "volume")),
    "lowest": ("Lowest of a window", "The bottom of the last candles, for a break down or a place to buy back.",
               ("breakout", "mean_reversion", "pullback", "volume")),
    "swings": ("Turning points", "Highs and lows that the candles on both sides confirm.",
               ("pullback", "breakout", "mean_reversion", "trend")),
    "structure": ("Order of highs and lows", "Whether highs and lows are rising or falling, and when that changes.",
                  ("trend", "breakout", "pullback")),
    "liquidity_levels": ("Equal highs and lows", "Levels touched several times, where stop orders tend to sit.",
                         ("breakout", "mean_reversion")),
    "fair_value_gaps": ("Skipped prices", "Bands that a fast move left without trading on both sides.",
                        ("pullback", "mean_reversion", "volatility")),
    "order_blocks": ("Last candle before a break", "The candle before a strong move, sometimes visited again.",
                     ("pullback", "breakout")),
    "volume_profile": ("Volume at each price", "Where most of the trading of a window took place.",
                       ("volume", "pullback", "mean_reversion", "volatility")),
    "vwap": ("Average price paid", "The average price of a day, counted by volume.",
             ("volume", "mean_reversion", "pullback", "seasonality")),
}

#: Data beside the price: name -> (kinds of market, families, line). Units and timing are in inputs.py.
_DATA: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...], str]] = {
    "funding": (("crypto",), ("funding_positioning", "mean_reversion", "trend"),
                "What buyers pay sellers to hold a perpetual, or the other way round. High means crowded buyers."),
    "open_interest": (("crypto",), ("funding_positioning", "breakout", "volume"),
                      "How many contracts are open. Rising with the price means new money, not only closing."),
    "insider_buy_usd": (("stocks",), ("funding_positioning",), "How much managers bought of their own shares in the last 90 days."),
    "insider_buyers": (("stocks",), ("funding_positioning",), "How many managers bought their own shares in the last 90 days."),
    "spec_net_pct": (("commodities",), ("funding_positioning",), "How far large speculators lean to one side in futures, weekly."),
    "spec_net_pct_rank": (("commodities",), ("funding_positioning",), "The same, compared with its own last three years, from 0 to 100."),
    "fund_holders": (("stocks",), ("funding_positioning",), "How many funds held the stock at the end of the quarter."),
    "fund_holders_chg": (("stocks",), ("funding_positioning", "momentum"), "How many more or fewer funds hold it than a quarter before."),
    "fund_shares_chg_pct": (("stocks",), ("funding_positioning", "momentum"), "How much more or less of it those funds hold."),
    "news_tone": (("stocks", "crypto", "commodities"), ("mean_reversion", "momentum"), "How friendly the news was in the last week."),
    "news_tone_z": (("stocks", "crypto", "commodities"), ("mean_reversion", "momentum"), "The same, compared with what is usual for this market."),
    "crypto_mood": (("crypto",), ("mean_reversion",), "The fear and greed index of the whole crypto market, from 0 to 100."),
    "market_open": (("stocks", "commodities"), ("mean_reversion", "seasonality"), "How much of the candle the real market behind it was open."),
}

_cache: Dict[Path, Tuple[Tuple[int, int], Any]] = {}
_problems: Dict[str, str] = {}


def problems() -> List[str]:
    """What could not be read, one sentence each. Filled by ``load``."""
    return [_problems[k] for k in sorted(_problems)]


def _json(path: Path) -> Any:
    """The parsed file, or None when it is missing or broken. Read again only when it changed."""
    try:
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        if path not in _cache or _cache[path][0] != sig:
            _cache[path] = (sig, json.loads(path.read_text(encoding="utf-8")))
        _problems.pop(path.name, None)
        return _cache[path][1]
    except FileNotFoundError:
        _problems[path.name] = f"{path.name} is not there."
    except (OSError, ValueError) as e:
        _problems[path.name] = f"{path.name} cannot be read ({type(e).__name__})."
    return None


def _texts(v: Any) -> List[str]:
    return [x for x in v if isinstance(x, str)] if isinstance(v, (list, tuple)) else []


def _written(kind: str) -> List[Dict]:
    rows = _json(DIR / FILES[kind])
    if rows is None:
        return []
    out, bad = [], 0
    for b in rows if isinstance(rows, list) else []:
        ok = isinstance(b, dict) and all(isinstance(b.get(k), str) and b[k] for k in ("id", "name", "line"))
        fams = [f for f in _texts(b.get("families")) if f in ideas.FAMILIES] if ok else []
        kinds = [k for k in _texts(b.get("kinds")) if k in MARKET_KINDS] if ok else []
        hold = [h for h in _texts(b.get("hold")) if h in HOLDS] if ok else []
        if not (fams and kinds and hold):
            bad += 1
            continue
        out.append({"detail": "", "proof_for": "", "proof_against": "", "stops_when": "", "links": [], "helpers": [], "words": [],
                    "strength": "unproven", "buildable": True, **b, "kind": kind, "families": fams, "kinds": kinds, "hold": hold,
                    "needs": _texts(b.get("needs")) or ["candles"]})
    if bad or not isinstance(rows, list):
        _problems[FILES[kind]] = f"{FILES[kind]} holds {bad or 'no'} blocks that cannot be used." if bad else f"{FILES[kind]} is not a list."
    return out


def _block(kind: str, id_: str, name: str, line: str, **more: Any) -> Dict:
    return {"id": id_, "kind": kind, "name": name, "line": line, "detail": "", "families": [], "kinds": list(MARKET_KINDS),
            "hold": list(HOLDS), "needs": ["candles"], "proof_for": "", "proof_against": "", "stops_when": "", "links": [],
            "helpers": [], "words": [], "strength": None, "buildable": True, **more}


def _name(slug: str, fact: Dict, row: Dict) -> str:
    return next((x for x in (row.get("name"), fact.get("name")) if isinstance(x, str) and x), slug.replace("-", " ").capitalize())


def _tools() -> List[Dict]:
    """The Library's indicators and concepts that have facts. A tool measures something; it is no reason."""
    facts = _json(FACTS)
    if not isinstance(facts, dict) or not facts:
        return [_block("tool", h, n, line, families=list(f), helpers=[h], library=None, speed="medium")
                for h, (n, line, f) in BASIC.items() if h in auto_gate.INDICATORS]
    rows = {}
    for lib in ("concepts", "indicators"):          # an indicator wins a slug that both have
        try:
            rows.update({s: (lib, r) for s, r in library._by_slug(lib).items()})
        except Exception:  # noqa: BLE001 - the facts still carry a slug and a line without the Library
            pass
    out = []
    for slug, f in facts.items():
        if not isinstance(f, dict) or not isinstance(f.get("line"), str):
            continue
        lib, row = rows.get(slug, (None, {}))
        speed = f.get("speed") if f.get("speed") in SPEED_HOLD else "medium"
        url = row.get("url")
        out.append(_block("tool", slug, _name(slug, f, row), f["line"],
                          families=[x for x in _texts(f.get("families")) if x in ideas.FAMILIES], hold=list(SPEED_HOLD[speed]),
                          needs=_texts(f.get("needs")) or ["candles"], helpers=_texts(f.get("helpers")), buildable=f.get("buildable") is True,
                          links=[{"name": f"{_name(slug, f, row)} in the Library", "url": url}] if isinstance(url, str) else [],
                          library=lib, library_family=row.get("family"), speed=speed))
    return out


def _data() -> List[Dict]:
    return [_block("data", n, inputs.WORDS[n][:1].upper() + inputs.WORDS[n][1:], _DATA[n][2], detail=inputs.UNITS[n],
                   families=list(_DATA[n][1]), kinds=list(_DATA[n][0]), needs=[n]) for n in inputs.NAMES if n in _DATA]


def load(kind: Optional[str] = None) -> List[Dict]:
    """Every block, or those of one kind, as the caller's own copy."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    out: List[Dict] = []
    for k in [kind] if kind else KINDS:
        out += _tools() if k == "tool" else _data() if k == "data" else _written(k)
    return copy.deepcopy(out)


def get(id_: str, kind: Optional[str] = None) -> Optional[Dict]:
    return next((b for b in load(kind) if b["id"] == id_), None)


#: Words that say nothing about the kind of idea.
_STOP = set("a an and any are as at be but by do does for from go goes had has have i idea ideas if in into is it its just like make me my need not "
            "of on only or out over please price prices so some strategy than that the them then there they this to trade trades trading up "
            "use using very want was when where which while who will with would you your".split())


def tokens(text: Any) -> List[str]:
    """The words of a text that can mean something, in order, each once."""
    found = re.findall(r"[a-z0-9]+", str(text or "")[:4000].lower())
    return list(dict.fromkeys(t for t in found if t not in _STOP and (len(t) > 1 or t.isdigit())))


def _stem(w: str) -> str:
    if w == "funding":          # the rate, not a fund
        return w
    for end in ("ing", "ers", "er", "ed", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[:-len(end)]
    return w


def score(block: Dict, words: Sequence[str], exact: bool = False) -> float:
    """How well a block matches words: its name and search words count most, then the line, then the rest.
    ``exact``: whole words only, for a finished text."""
    parts = ((4, [block["name"], block["id"].replace("-", " "), " ".join(block["words"])]),
             (2, [block["line"], " ".join(ideas.word(f) for f in block["families"])]),
             (1, [block["detail"], block.get("measure") or ""]))
    total = 0.0
    for w in words:
        s = _stem(w)
        for weight, texts in parts:
            hay = [_stem(x) for t in texts for x in re.findall(r"[a-z0-9]+", t.lower())]
            if s in hay:
                total += weight
                break
            if not exact and len(s) >= 3 and any(x.startswith(s) for x in hay):       # while somebody is still typing
                total += weight / 2
                break
    return total


def search(q: Any = "", kind: Optional[str] = None, limit: int = 20, buildable_only: bool = True) -> List[Dict]:
    """Blocks that match the words, best first; without words the first ones. Only what an idea can really be
    built with, unless ``buildable_only`` is off."""
    limit = max(1, min(int(limit), MAX_LIMIT))
    rows = [b for b in load(kind) if b["buildable"] or not buildable_only]
    words = tokens(q)
    if not words:
        return rows[:limit] if not str(q or "").strip() else []
    # every word must be found somewhere when there are few of them, so a second word narrows the list
    scored = [(score(b, words), i, b) for i, b in enumerate(rows)]
    if len(words) <= 3:
        full = [(s, i, b) for s, i, b in scored if s and all(score(b, [w]) for w in words)]
        scored = full or scored
    return [b for s, _, b in sorted((x for x in scored if x[0]), key=lambda x: (-x[0], x[1]))[:limit]]
