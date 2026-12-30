"""Which kind of idea Auto ideas tries next, and the building blocks it gets for it.

``choose`` picks a direction: a reason why the price should move, a kind of idea, a kind of market, how long a
trade lasts and the candle size. Only what fits the account is drawn from (``idea_brief.fit``: markets of the venue,
history, order size, costs, data that is there). Three ways:

* **agent** (the default). The kind of idea is drawn by chance from its likely pass share, as ``ideas.suggest``
  does: shares are pulled toward the overall share by pretend ideas (``_ab``), so a few results never
  rule a kind out and never crown one. A part of all draws (``EXPLORE``) goes to the kind that was tried least, and a
  little of that to any kind that fits, so none ever drops to zero. A kind that already runs comes up somewhat less
  often, because a second bet of the same kind adds less, and so does one with weaker proof. Then market and holding
  time are drawn the same way, and a reason: better proof more often, one tried often less often.
* **random**. Any kind that fits, each as likely as the next, then any direction of that kind. No results are used.
* **mine**. The person's picks and words narrow what may be drawn, then it goes on as for the agent. A pick that
  does not fit is said in ``parked`` with why and what would change it; nothing is put in its place.

The same seed and the same facts give the same answer. ``cards`` then lays out about 12 blocks: the reason with what is
known about it, two market states, six tools that differ from each other, three exits, and data that is there.

``families_for`` gives a kind to strategies that carry none, from their tags, words and data.

It reads and suggests. It starts nothing and changes no setting.
"""
import random
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import auto_gate, blocks, ideas, inputs, markets

WHO = ("agent", "random", "mine")
#: The part of the agent's draws that goes to the kind tried least. Twice the part of ``ideas.py``, because here
#: every draw is tested and most kinds have hardly been tried.
EXPLORE = 0.2
ANY = 0.25      # of that part: any kind that fits, whatever its record
#: Candle sizes that suit a holding time.
TIMEFRAMES = {"hours": ("4h",), "days": ("4h", "1d"), "weeks": ("1d",)}
#: A time limit in candles that suits a holding time, for the card of that exit.
HOLD_CANDLES = {("hours", "4h"): 6, ("days", "4h"): 30, ("days", "1d"): 5, ("weeks", "1d"): 30}
HOLD_WORDS = {"hours": "hours", "days": "a few days", "weeks": "weeks"}
#: How often a reason comes up for its proof, against one that is unproven. A choice, not a finding.
PROOF = {"strong": 4.0, "mixed": 3.0, "weak": 2.0, "unproven": 1.0}
#: States of a record that say something about its kind. Parked, unfinished and never tested ones do not.
PASSED, FAILED = ("candidate", "trial", "proven"), ("dropped", "retired")
#: Causes that say nothing about whether the kind works.
NOT_JUDGED = ("duplicate", "does_not_fit")
#: Where the tools come from when a kind of idea has too few of its own: they find the moment, the reason is elsewhere.
NEAR = {"funding_positioning": ("mean_reversion", "trend", "breakout"), "seasonality": ("volatility", "trend")}
MAX_PARKED, MAX_TOOLS, MAX_TEXT = 12, 6, 1000

_KIND_OF = {"crypto": "crypto", "us_equity": "stocks", "etf": "stocks", "index": "stocks", "commodity": "commodities"}
_KIND_NAMES = {**{k: k for k in blocks.MARKET_KINDS}, "stock": "stocks", "etf": "stocks", "etfs": "stocks", "commodity": "commodities"}
#: Helpers nearly every rule uses: sharing one does not make two tools alike.
_PLAIN = {"closes", "highs", "lows", "opens", "volumes", "sma", "ema", "highest", "lowest", "crossed_above", "crossed_below"}


# ------------------------------------------------------------------ what was tried

def _direction_of(r: Dict) -> Dict:
    d = r.get("direction") if isinstance(r.get("direction"), dict) else {}
    got = {k: d.get(k) if d.get(k) is not None else r.get(k) for k in ("family", "kind", "hold", "timeframe", "reason")}
    return {k: v if isinstance(v, str) else None for k, v in got.items()}


def _seen(records: Any) -> List[Dict]:
    """The records that say whether a kind works: ``family, kind, hold, timeframe, reason, passed, tools``."""
    out = []
    for r in records or []:
        if not isinstance(r, dict) or r.get("state") not in PASSED + FAILED or r.get("cause") in NOT_JUDGED:
            continue
        d = _direction_of(r)
        if d["family"] not in ideas.FAMILIES or d["family"] == "other":
            d["family"] = families_for(r)
        cards = r.get("cards") if isinstance(r.get("cards"), list) else []
        # an idea that failed only in the sealed months passed its first test: what those months said must not
        # steer the next ideas, which are judged on them too
        out.append({**d, "passed": r["state"] in PASSED or r.get("cause") == "sealed_failed",
                    "cards": [c.get("id") if isinstance(c, dict) else c for c in cards]})
    return out


def _count(rows: Iterable[Dict], **want: Any) -> Tuple[int, int]:
    hit = [r for r in rows if all(r.get(k) == v for k, v in want.items())]
    return len(hit), sum(r["passed"] for r in hit)


def _ab(tried: int, passed: int, mean: float) -> Tuple[float, float]:
    """The two sides of a pass share pulled toward ``mean``. As in ``ideas.py``, by ``PRIOR_WEIGHT`` pretend ideas, but by as
    many as hold one pass when passes are rare: at 1 in 20 the usual four would call a kind hopeless after 20 tries
    without a pass, which happens to a normal kind in more than a third of all cases."""
    m = min(max(mean, 0.01), 0.99)
    w = max(ideas.PRIOR_WEIGHT, 1 / m)
    return passed + w * m, tried - passed + w * (1 - m)


def _share(tried: int, passed: int, p0: float) -> float:
    a, b = _ab(tried, passed, p0)
    return a / (a + b)


def _beta(rng: random.Random, tried: int, passed: int, mean: float) -> float:
    return rng.betavariate(*_ab(tried, passed, mean))


# ------------------------------------------------------------------ what may be drawn

def _candidates(reasons: Sequence[Dict]) -> List[Dict]:
    return [{"family": f, "kind": k, "hold": h, "reason": r["id"], "timeframe": tf}
            for r in reasons for f in r["families"] if f != "other" for k in r["kinds"] for h in r["hold"] for tf in TIMEFRAMES[h]]


def _own_fit(d: Dict, brief: Dict) -> Dict:
    """The plainest checks, while ``idea_brief`` is missing: a market of that kind, and the data is on."""
    rows = brief.get("markets") or []
    if rows and not any(m.get("kind") == d["kind"] and d["timeframe"] in (m.get("timeframes") or [d["timeframe"]]) for m in rows):
        return {"ok": False, "why": f"There is no market for {d['kind']} with {d['timeframe']} candles here.",
                "change": f"Use a venue that offers {d['kind']}."}
    for n in d.get("needs") or []:
        if n in inputs.NAMES and n not in inputs.COMPUTED and n not in (brief.get("data") or []):
            return {"ok": False, "why": f"This needs {inputs.WORDS[n]}, and there is none here.",
                    "change": "Pick a kind of idea without it."}
    return {"ok": True, "why": None, "change": None}


def _fitter(fit: Optional[Callable], brief: Dict, reasons: Dict[str, Dict], symbols: Dict[str, List[str]]) -> Callable[[Dict], Dict]:
    """``fit`` with each question asked once: what fits depends on the data a reason needs, not on its name."""
    if fit is None and "goal" not in brief:
        fit = _own_fit          # not a brief of idea_brief, which asks for the goal
    if fit is None:
        try:
            from . import idea_brief  # lazy: it needs far more than this module
            fit = idea_brief.fit
        except ImportError:
            fit = _own_fit
    known: Dict[Tuple, Dict] = {}

    def ask(d: Dict) -> Dict:
        needs = [n for n in (reasons.get(d["reason"]) or {}).get("needs", []) if n != "candles"]
        # with data named, the kind of idea changes nothing; without it only "funding and positioning" asks for some
        key = (tuple(needs), d["family"] == "funding_positioning", d["kind"], d["hold"], d["timeframe"])
        if key not in known:
            q = {**d, "needs": needs, **({"markets": symbols[d["kind"]]} if symbols.get(d["kind"]) else {})}
            try:
                got = fit(q, brief)
                known[key] = got if isinstance(got, dict) else {"ok": False}
            except Exception as e:  # noqa: BLE001 - what cannot be checked is not tried, and it is said
                known[key] = {"ok": False, "why": f"Whether this fits could not be checked ({type(e).__name__}).", "change": "Try again."}
        return known[key]
    return ask


def _parked(rows: Iterable[Tuple[Dict, Dict]]) -> List[Dict]:
    """What did not fit, one row for each different cause, the cause that rules out most first."""
    by: Dict[Tuple, Dict] = {}
    for d, got in rows:
        why, change = str(got.get("why") or "It does not fit this account."), got.get("change")
        row = by.setdefault((why, change), {"direction": d, "why": why, "change": change, "count": 0, "reasons": []})
        row["count"] += 1
        if d["reason"] not in row["reasons"]:
            row["reasons"].append(d["reason"])
    return sorted(by.values(), key=lambda r: -r["count"])


# ------------------------------------------------------------------ the person's own picks

def _list(v: Any) -> List[str]:
    vals = [v] if isinstance(v, str) else v if isinstance(v, (list, tuple)) else []
    return list(dict.fromkeys(x.strip() for x in vals if isinstance(x, str) and x.strip()))[:40]


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _pick(what: str, pick: str, why: str, change: Optional[str] = None) -> Dict:
    return {"direction": None, "what": what, "pick": pick, "why": why, "change": change}


def _family(name: str) -> Optional[str]:
    key = re.sub(r"[\s-]+", "_", name.strip().lower())
    key = {"funding": "funding_positioning", "positioning": "funding_positioning", "funding_and_positioning": "funding_positioning"}.get(key, key)
    return key if key in ideas.FAMILIES and key != "other" else None


#: Kinds of market and holding times as people write them.
_KIND_WORDS = {"crypto": re.compile(r"\b(crypto\w*|bitcoin|btc|ether\w*|eth|coins?|altcoins?|perps?)\b"),
               "stocks": re.compile(r"\b(stocks?|shares|equit(y|ies)|etfs?|index fund)\b"),
               "commodities": re.compile(r"\b(commodit(y|ies)|gold|silver|oil|crude|copper|natural gas|wheat|corn|soybeans?)\b")}
_HOLD_WORDS = {"hours": re.compile(r"\b(for|few|some) hours\b|\bintraday\b|\bsame day\b|\bday trad\w+"),
               "days": re.compile(r"\b(for|few|some|two|three|five) days\b|\bswing trad\w+"),
               "weeks": re.compile(r"\b(for|few|some|many) (weeks|months)\b|\blong term\b")}


def _by_words(text: str, reasons: List[Dict]) -> List[str]:
    """Up to four reasons that a text comes closest to. A word that fits few reasons says more than one that fits many."""
    total = {r["id"]: 0.0 for r in reasons}
    for w in blocks.tokens(text):
        hit = {r["id"]: blocks.score(r, [w], exact=True) for r in reasons}
        n = sum(1 for v in hit.values() if v)
        for i, v in hit.items():
            total[i] += v / n ** 0.5 if n else 0.0
    top = max(total.values(), default=0.0)
    order = sorted(total, key=lambda i: -total[i])
    return [i for i in order if total[i] >= 1.5 and total[i] >= top * 0.6][:4]


def _narrow(mine: Dict, brief: Dict, reasons: List[Dict]) -> Tuple[List[Dict], List[Dict], Dict[str, List[str]], List[str]]:
    """``(candidates, notes, symbols of each kind of market, says)`` for the person's picks. Every pick that narrows
    to nothing is a note."""
    by_id = {r["id"]: r for r in reasons}
    notes: List[Dict] = []
    says: List[str] = []
    fams, ids = [], []
    for x in _list(mine.get("families")):
        f = _family(x)
        if f:
            fams.append(f)
        else:
            notes.append(_pick("family", x, "This kind of idea is not known.", "Pick one of the kinds in the list."))
    for x in _list(mine.get("reasons")):
        if x in by_id:
            ids.append(x)
        else:
            notes.append(_pick("reason", x, "This reason is not in the library.", "Pick another reason."))

    kinds: List[str] = []
    symbols: Dict[str, List[str]] = {}
    rows = {str(m.get("symbol") or "").upper(): m for m in brief.get("markets") or []}
    for x in _list(mine.get("markets")):
        k = _KIND_NAMES.get(x.lower())
        if k:
            kinds.append(k)
            continue
        k = (rows.get(x.upper()) or {}).get("kind") or _KIND_OF.get(markets.asset_class(x))
        if not k or (rows and x.upper() not in rows and not _same_market(x, rows)):
            notes.append(_pick("market", x, "This venue does not offer this market." if k else "This market is not known.", "Pick a market from the list."))
        else:
            symbols.setdefault(k, []).append(x.upper())
            kinds.append(k)
    holds = []
    for x in _list(mine.get("hold")):
        if x.lower() in blocks.HOLDS:
            holds.append(x.lower())
        else:
            notes.append(_pick("hold", x, "This holding time is not known.", "Pick hours, days or weeks."))

    on = set(brief.get("data") or []) | set(inputs.COMPUTED)
    data = []
    for x in _list(mine.get("data")):
        if x not in inputs.NAMES:
            notes.append(_pick("data", x, "This data is not known.", "Pick data from the list."))
        elif x not in on:
            notes.append(_pick("data", x, f"{_cap(inputs.WORDS[x])} has no history here.", "Pick other data, or none."))
        else:
            data.append(x)
    tools = []
    picked_tools = _list(mine.get("tools"))
    known = {b["id"]: b for b in blocks.load("tool")} if picked_tools else {}
    for x in picked_tools:
        b = known.get(x)
        if b is None:
            notes.append(_pick("tool", x, "This tool is not in the library.", "Pick another tool."))
        elif not _usable(b, on):
            notes.append(_pick("tool", x, f"{b['name']} cannot be built from what an idea may use here.", "Pick a tool that can be built from candles."))
        else:
            tools.append(b)

    text = str(mine.get("text") or "").strip()[:MAX_TEXT]
    if text and not ids and not fams:
        ids = _by_words(text, reasons)
        if ids:
            says.append("Your words come closest to: " + ", ".join(by_id[i]["name"].lower() for i in ids) + ".")
        else:
            says.append("Your words match no reason in the library, so any reason may be drawn. The words go to your agent as they are.")
    if data and not ids and not fams:
        ids = [r["id"] for r in reasons if set(data) & set(r["needs"])]
        if ids:
            says.append("Only reasons that use " + ", ".join(inputs.WORDS[d] for d in data) + " were considered.")
    if tools and not ids and not fams:
        fams = [f for f in ideas.FAMILIES if any(f in b["families"] for b in tools)]
        if fams:
            says.append("Only kinds of idea that suit your tools were considered.")

    every = _candidates(reasons)
    for what, vals, table in (("kind", kinds, _KIND_WORDS), ("hold", holds, _HOLD_WORDS)):       # markets and times named in the words
        said = [v for v, rx in table.items() if rx.search(text.lower())]
        if said and not vals and not _list(mine.get("markets" if what == "kind" else what)):
            here = [d for d in every if (not ids or d["reason"] in ids) and (not fams or d["family"] in fams) and (not kinds or d["kind"] in kinds)]
            names_ = " and ".join(HOLD_WORDS.get(v, v) for v in said)
            if any(d[what] in said for d in here):
                vals += said
                says.append(f"Your words name {names_}.")
            else:
                says.append(f"Your words name {names_}, which does not go with the rest, so your agent only gets them as words.")
    want = {"reason": ids, "family": fams, "kind": list(dict.fromkeys(kinds)), "hold": holds}
    names = {"reason": lambda v: by_id[v]["name"], "family": ideas.word, "kind": str, "hold": lambda v: HOLD_WORDS[v]}
    # a pick that was made and could not be understood narrows to nothing: it is never read as "anything"
    unread = [k for k, key in (("reason", "reasons"), ("family", "families"), ("kind", "markets"), ("hold", "hold"))
              if _list(mine.get(key)) and not want[k]]
    pool = [] if unread else [d for d in every if all(not v or d[k] in v for k, v in want.items())]
    told: set = set()
    if not unread:
        for k, vals in want.items():
            for v in vals:
                if any(d[k] == v for d in pool):
                    continue
                clash = [o for o, ov in want.items() if o != k and ov and not any(d[k] == v and d[o] in ov for d in every)]
                if any(o in told for o in clash):       # already said from the other side
                    continue
                told.add(k)
                also = ", ".join(names[o](x) for o in clash for x in want[o]) or "your other picks together"
                notes.append(_pick("market" if k == "kind" else k, v, f"{_cap(names[k](v))} does not go with {also}: the library has no reason for both.",
                                   "Take one of the two out."))
    return pool, notes, symbols, says


def _same_market(symbol: str, rows: Dict[str, Dict]) -> bool:
    from . import effective_bets
    b = effective_bets.base_symbol(symbol.upper())
    return any(effective_bets.base_symbol(s) == b for s in rows)


# ------------------------------------------------------------------ the draw

def _running(brief: Dict, family: str) -> int:
    return len({r.get("name") for r in brief.get("running") or [] if isinstance(r, dict) and r.get("family") == family})


def _least(rows: List[Dict], seen: List[Dict], keys: Sequence[str], rng: random.Random) -> List[Dict]:
    """The directions whose ``keys`` were tried least, one of them drawn when several tie."""
    cells = sorted({tuple(d[k] for k in keys) for d in rows})
    n = {c: _count(seen, **dict(zip(keys, c)))[0] for c in cells}
    least = rng.choice([c for c in cells if n[c] == min(n.values())])
    return [d for d in rows if tuple(d[k] for k in keys) == least]


def _weighted(rows: List[Dict], seen: List[Dict], reasons: Dict[str, Dict], rng: random.Random) -> Dict:
    w = [PROOF.get(reasons[d["reason"]].get("strength"), 1.0) / (1 + _count(seen, reason=d["reason"])[0]) for d in rows]
    return rng.choices(rows, weights=w)[0]


def _proof(rows: Iterable[Dict], reasons: Dict[str, Dict]) -> float:
    """0.5 to 1 for the best proof among the reasons of some directions."""
    return (max(PROOF.get(reasons[d["reason"]].get("strength"), 1.0) for d in rows) / max(PROOF.values())) ** 0.5


def _best_draw(draw: Callable[[], Dict], keep: Dict, rng: random.Random) -> Any:
    """The highest of some draws, kept as often as ``keep`` says (0 to 1), else drawn again. So 0.5 means that it comes up
    about half as often as its record alone would have it; it is never shut out."""
    for _ in range(20):
        got = draw()
        best = max(got, key=lambda k: got[k])
        if rng.random() < keep[best]:
            break
    return best


def _draw(rows: List[Dict], seen: List[Dict], brief: Dict, reasons: Dict[str, Dict], explore: float, rng: random.Random) -> Tuple[Dict, str]:
    """One direction, and how it was drawn: ``"least"``, ``"any"`` or ``"share"``."""
    tried, passed = _count(seen)
    p0 = min(max(passed / tried if tried else 0.0, 0.01), 0.99)
    if rng.random() < explore:
        how = "any" if rng.random() < ANY else "least"
        fam = rng.choice(sorted({d["family"] for d in rows}))
        some = [d for d in rows if d["family"] == fam] if how == "any" else _least(rows, seen, ("family",), rng)
        return _weighted(_least(some, seen, ("family", "kind", "hold", "timeframe"), rng), seen, reasons, rng), how
    fams = sorted({d["family"] for d in rows})
    keep = {f: _proof([d for d in rows if d["family"] == f], reasons) / (1 + _running(brief, f)) ** 0.5 for f in fams}
    fam = _best_draw(lambda: {f: _beta(rng, *_count(seen, family=f), p0) for f in fams}, keep, rng)
    inside = [d for d in rows if d["family"] == fam]
    means, keep = {}, {}
    for c in sorted({(d["kind"], d["hold"], d["timeframe"]) for d in inside}):
        mean = p0
        for k, v in zip(("kind", "hold", "timeframe"), c):          # an untried cell starts near its own kind of market and time
            mean *= _share(*_count(seen, **{k: v}), p0) / max(p0, 0.01)
        means[c] = (*_count(seen, family=fam, kind=c[0], hold=c[1], timeframe=c[2]), mean)
        keep[c] = _proof([d for d in inside if (d["kind"], d["hold"], d["timeframe"]) == c], reasons)
    cell = _best_draw(lambda: {c: _beta(rng, *m) for c, m in means.items()}, keep, rng)
    return _weighted([d for d in inside if (d["kind"], d["hold"], d["timeframe"]) == cell], seen, reasons, rng), "share"


def _considered(every: List[Dict], good: List[Dict], seen: List[Dict], got: Optional[Dict]) -> List[Dict]:
    """Each kind of idea that was looked at, with its record: the table behind the pick."""
    tried, passed = _count(seen)
    p0 = passed / tried if tried else 0.0
    out = []
    for f in ideas.FAMILIES:
        n = sum(d["family"] == f for d in every)
        if not n:
            continue
        t, p = _count(seen, family=f)
        low, high = ideas._beta_band(*_ab(t, p, p0), random.Random(ideas.BAND_SEED + 7919 * t + p))
        out.append({"family": f, "name": ideas.word(f), "tried": t, "passed": p, "share": round(_share(t, p, p0), 3), "low": round(low, 3), "high": round(high, 3),
                    "fits": sum(d["family"] == f for d in good), "of": n, "picked": bool(got) and got["family"] == f})
    return out


def _record(family: str, seen: List[Dict]) -> str:
    t, p = _count(seen, family=family)
    return f"{p} of {t} ideas of this kind passed so far" if t else "no idea of this kind was tested yet"


def choose(who: str = "agent", mine: Optional[Dict] = None, brief: Optional[Dict] = None, records: Optional[Iterable[Dict]] = None,
           fit: Optional[Callable[[Dict, Dict], Dict]] = None, seed: Optional[int] = None, explore: float = EXPLORE) -> Dict:
    """The next direction: ``{"direction", "why", "seed", "from", "considered", "parked", "drawn"}``. ``direction`` is None
    when nothing fits, and ``why`` says so. ``explore`` is the part of the draws for the kind tried least, 0 to 1. ``fit`` is ``idea_brief.fit`` when it is left out."""
    if who not in WHO:
        raise ValueError(f"who must be one of: {', '.join(WHO)}")
    if seed is None:
        seed = random.SystemRandom().randrange(1, 10 ** 9)
    rng = random.Random(seed)
    brief = brief if isinstance(brief, dict) else {}
    mine = mine if isinstance(mine, dict) and who == "mine" else {}
    seen = _seen(records)
    every = [r for r in blocks.load("reason") if r["buildable"]]
    reasons = {r["id"]: r for r in every}
    out = {"direction": None, "why": "", "seed": seed, "from": who, "considered": [], "parked": [], "drawn": None}
    if not every:
        return {**out, "why": "The list of reasons could not be read, so nothing was picked. " + " ".join(blocks.problems())}

    notes: List[Dict] = []
    says: List[str] = []
    symbols: Dict[str, List[str]] = {}
    pool = _candidates(every)
    if who == "mine":
        pool, notes, symbols, says = _narrow(mine, brief, every)
    ask = _fitter(fit, brief, reasons, symbols)
    asked = [(d, ask(d)) for d in pool]
    good = [d for d, got in asked if got.get("ok")]
    no = [(d, got) for d, got in asked if not got.get("ok")]
    if who == "mine":           # a pick whose every direction is out is named, also when another pick goes on
        for r in dict.fromkeys(d["reason"] for d in pool):
            if r in _list(mine.get("reasons")) and not any(d["reason"] == r for d in good):
                g = next(got for d, got in no if d["reason"] == r)
                notes.append(_pick("reason", r, f"{reasons[r]['name']}: {g.get('why') or 'it does not fit this account.'}", g.get("change")))
    out["parked"] = (notes + _parked(no))[:MAX_PARKED]
    if not good:
        first = out["parked"][0] if out["parked"] else {}
        out["considered"] = _considered(pool, good, seen, None)
        head = "None of your picks can be used here." if who == "mine" else "Nothing fits this account now."
        return {**out, "why": " ".join(x for x in (head, *says, first.get("why"), first.get("change")) if x)}

    if who == "random":
        fam = rng.choice(sorted({d["family"] for d in good}))
        got = rng.choice([d for d in good if d["family"] == fam])
        out["drawn"] = "random"
    else:
        got, out["drawn"] = _draw(good, seen, brief, reasons, min(max(float(explore), 0.0), 1.0), rng)
    r = reasons[got["reason"]]
    how = {"random": "Drawn at random from everything that fits this account.",
           "least": "This kind was tried least, and a part of all ideas goes there.",
           "any": "Now and then any kind that fits gets a turn, whatever its record.",
           "share": "Drawn by chance from what fits; kinds that passed more often come up more often, and no kind is ruled out."}[out["drawn"]]
    rec = "" if who == "random" else f" On record: {_record(got['family'], seen)}."
    n = _running(brief, got["family"])
    also = f" {n} of this kind {'runs' if n == 1 else 'run'} already, which made it less likely." if n and out["drawn"] == "share" else ""
    left = f" {len(notes)} of your picks could not be used, see below." if notes else ""
    out["direction"] = {**got, **({"markets": symbols[got["kind"]]} if symbols.get(got["kind"]) else {})}
    out["why"] = (f"{r['name']}. {r['line']} {ideas.word(got['family']).capitalize()} on {got['kind']}, held for {HOLD_WORDS[got['hold']]}, "
                  f"on {got['timeframe']} candles.{rec} {' '.join([*says, how])}{also}{left}")
    out["considered"] = _considered(pool, good, seen, got)
    return out


# ------------------------------------------------------------------ the cards

def _usable(b: Dict, on: Iterable[str]) -> bool:
    return bool(b.get("buildable")) and all(n in on for n in b.get("needs") or [] if n != "candles")


def _alike(a: Dict, b: Dict) -> float:
    """How much two tools measure the same, 0 to 1: shared helpers that not every rule uses, and shared names."""
    ha, hb = set(a["helpers"]) - _PLAIN, set(b["helpers"]) - _PLAIN
    same = len(ha & hb) / len(ha | hb) if ha | hb else (1.0 if set(a["helpers"]) == set(b["helpers"]) else 0.5)
    na, nb = set(blocks.tokens(a["name"])), set(blocks.tokens(b["name"]))
    named = len(na & nb) / len(na | nb) if na | nb else 0.0
    kin = 0.2 if a.get("library_family") and a.get("library_family") == b.get("library_family") else 0.0
    return min(1.0, max(same, named) + kin)


def _six(tools: List[Dict], first: List[Dict], reason: Optional[Dict], hold: Optional[str], used: Dict[str, int], n: int, rng: random.Random) -> List[Dict]:
    """Tools one after the other, each as different as possible from those before it. The first ones measure the reason."""
    out = list(first)
    rest = [t for t in tools if t["id"] not in {f["id"] for f in first}]
    rng.shuffle(rest)
    want = set((reason or {}).get("helpers") or []) - _PLAIN
    base = {t["id"]: 0.3 * (hold in t["hold"]) - 0.1 * min(used.get(t["id"], 0), 5) for t in rest}
    while rest and len(out) < n:
        near = 0.5 if len(out) < len(first) + 2 else 0.0        # two that measure the reason, then the widest view
        best = max(rest, key=lambda t: base[t["id"]] + near * bool(want & set(t["helpers"])) - max([_alike(t, o) for o in out] or [0.0]))
        out.append(best)
        rest.remove(best)
    return out


def cards(direction: Optional[Dict], mine: Optional[Dict] = None, records: Optional[Iterable[Dict]] = None, seed: Optional[int] = None,
          brief: Optional[Dict] = None) -> List[Dict]:
    """About 12 blocks for one direction, each with ``why`` it is there and ``by`` (``"you"`` or ``"library"``): the reason
    with its record, two states, six tools, three exits, data that is on. Without ``brief`` only the data the reason
    needs counts as on, because ``choose`` has checked it."""
    if not isinstance(direction, dict):
        return []
    rng = random.Random(seed)
    mine = mine if isinstance(mine, dict) else {}
    fam, kind, hold, tf = (direction.get(k) for k in ("family", "kind", "hold", "timeframe"))
    seen = _seen(records)
    out: List[Dict] = []

    def add(b: Dict, why: str, by: str = "library", **more: Any) -> None:
        out.append({**b, "why": why, "by": by, **more})

    reason = blocks.get(direction["reason"], "reason") if direction.get("reason") else None
    if reason:
        t, p = _count(seen, reason=reason["id"])
        add(reason, "Why the price should move.", "you" if reason["id"] in _list(mine.get("reasons")) else "library",
            known={"tried": t, "passed": p, "says": f"{p} of {t} ideas with this reason passed." if t else "No idea with this reason was tested yet."})
    needs = [n for n in (reason or {}).get("needs", []) if n != "candles"]
    on = set(brief.get("data") or []) | set(inputs.COMPUTED) if isinstance(brief, dict) else set(needs) | set(inputs.COMPUTED)

    def suits(b: Dict) -> bool:
        return fam in b["families"] and (kind is None or kind in b["kinds"]) and (hold is None or hold in b["hold"]) and _usable(b, on)

    states = [b for b in blocks.load("state") if suits(b)]
    # a state its own data belongs to comes first; never two that contradict each other
    states.sort(key=lambda b: (not set(b["needs"]) & set(needs), rng.random()))
    against = {"trending": "ranging", "ranging": "trending", "calm": "wild", "wild": "calm"}
    taken: List[str] = []
    for b in states:
        if len(taken) < 2 and against.get(b["id"]) not in taken:
            taken.append(b["id"])
            add(b, "When to take it, and when to stay out.")

    every = blocks.load("tool")
    tools = [b for b in every if fam in b["families"] and (kind is None or kind in b["kinds"]) and _usable(b, on)]
    own = [b for i in _list(mine.get("tools")) for b in every if b["id"] == i and _usable(b, on)][:MAX_TOOLS]
    used: Dict[str, int] = {}
    for r in seen:
        for c in r["cards"]:
            used[c] = used.get(c, 0) + 1
    own_kind = {b["id"] for b in tools}
    six = _six(tools, own, reason, hold, used, MAX_TOOLS, rng)
    if len(six) < MAX_TOOLS:
        near = [b for b in every if set(b["families"]) & set(NEAR.get(fam, (fam,))) and (kind is None or kind in b["kinds"]) and _usable(b, on)]
        six = _six(near, six, reason, hold, used, MAX_TOOLS, rng)
    for b in six:
        yours = b in own
        add(b, "You picked it." if yours else "It helps to find the moment; the reason itself is measured elsewhere." if b["id"] not in own_kind else "It can measure this reason." if reason and set(b["helpers"]) & set(reason["helpers"]) - _PLAIN - {"atr_active"} else f"Measures something that suits {ideas.word(fam) if fam else 'this idea'}.", "you" if yours else "library")

    exits = [b for b in blocks.load("exit") if suits(b)]
    rng.shuffle(exits)
    chosen: List[Dict] = []
    for role, n in (("stop", 1), ("main", 1), ("second", 1), ("main", 2)):
        for b in exits:
            if b.get("role") == role and b not in chosen and sum(c.get("role") == role for c in chosen) < n and len(chosen) < 3:
                chosen.append(b)
    for b in chosen:
        s = b.get("setting")
        if isinstance(s, dict) and "time_limit" in s and (hold, tf) in HOLD_CANDLES:
            b["setting"] = {**s, "time_limit": HOLD_CANDLES[(hold, tf)]}
        add(b, {"stop": "Every trade needs a stop.", "main": "How the trade ends when it goes well."}.get(b.get("role"), "What ends it when nothing happens."))

    data = {b["id"]: b for b in blocks.load("data") if b["id"] not in inputs.COMPUTED and b["id"] in on and (kind is None or kind in b["kinds"])}
    want = _list(mine.get("data"))
    first = [i for i in dict.fromkeys(needs + want) if i in data]
    extra = [i for i in sorted(data) if i not in first and fam in data[i]["families"]]
    for i in first[:3] or ([rng.choice(extra)] if extra else []):
        add(data[i], "The reason is measured with it." if i in needs else "You picked it." if i in want else "Switched on, and it suits this kind of idea.",
            "you" if i in want else "library")
    return out


# ------------------------------------------------------------------ a family for strategies that carry none

#: Labels people and agents write that are not in ``ideas.FAMILIES``.
_LABELS = {"calendar": "seasonality", "seasonal": "seasonality", "reversal": "mean_reversion", "reversion": "mean_reversion",
           "fade": "mean_reversion", "contrarian": "mean_reversion", "range": "mean_reversion", "trend_following": "trend",
           "carry": "funding_positioning", "squeeze": "volatility", "retest": "pullback", "dip": "pullback"}
#: Words in a name or description -> family and weight. 3: says it plainly. 1: only a hint.
_WORDS: Tuple[Tuple[str, str, int], ...] = tuple((f, p, w) for f, w, pats in (
    ("funding_positioning", 3, (r"funding", r"open interest", r"\bcot\b", r"commitments? of traders", r"insiders?", r"crowded", r"positioning",
                                r"speculators", r"short interest", r"hedgers?")),
    ("funding_positioning", 1, (r"\bcarry\b", r"\bbasis\b", r"leverage")),
    ("seasonality", 3, (r"season\w*", r"day of (the )?week", r"weekdays?", r"turn of (the )?month", r"month (end|turn)", r"month of", r"calendar",
                        r"holidays?", r"monday", r"tuesday", r"wednesday", r"thursday", r"friday", r"weekends?", r"overnight", r"time of day", r"option\w* expir\w*",
                        r"asia\w* (session|range)", r"session", r"same month")),
    ("pullback", 3, (r"pull ?backs?", r"retest\w*", r"retrace\w*", r"fibonacci", r"buy the dip", r"dip in", r"reclaims?", r"first dip")),
    ("pullback", 1, (r"\bdips?\b", r"fair value gap", r"order blocks?", r"broken level")),
    ("mean_reversion", 3, (r"mean reversion", r"revers(al|ion|als|es|e)\b", r"fad(e|es|ing)\b", r"oversold", r"overbought", r"snap ?back", r"back to (the |its )?(average|mean|middle|midpoint)",
                           r"failed (break\w*|breakout)", r"exhaustion", r"divergence", r"overreact\w*", r"trapped", r"liquidity sweep", r"spring", r"capitulat\w*", r"double (top|bottom)s?", r"stretched")),
    ("mean_reversion", 1, (r"\brsi\b", r"stochastic", r"z ?score", r"bands?", r"star\b", r"pivots?", r"bounces?", r"undone", r"rotation", r"washout", r"panic", r"skew\w*")),
    ("breakout", 3, (r"break ?outs?", r"breaks? (above|below|out)", r"donchian", r"turtle", r"opening range", r"new highs?", r"channel break", r"inside bars?")),
    ("breakout", 1, (r"\bbreaks?\b", r"highest high", r"prior (day )?high", r"\bbox\b", r"range high")),
    ("volume", 3, (r"volume", r"\bvwap\b", r"\bobv\b", r"money flow", r"accumulation", r"order flow", r"absorption", r"chaikin", r"klinger")),
    ("volatility", 3, (r"volatility", r"squeeze", r"compress\w*", r"narrow(est)? (range|day)", r"quiet (then|before)", r"semivariance", r"variance", r"calm")),
    ("volatility", 1, (r"\batr\b", r"range expansion", r"quiet")),
    ("momentum", 3, (r"momentum", r"macd", r"rate of change", r"relative strength", r"leaders", r"\btsi\b", r"\bkst\b", r"accelerat\w*", r"drift")),
    ("momentum", 1, (r"follow through", r"follows? the move", r"impulse", r"strong(er)? (close|candle)s?", r"persist\w*")),
    ("trend", 3, (r"trend following", r"supertrend", r"moving average cross\w*", r"average cross\w*", r"ema cross\w*", r"golden cross", r"ichimoku", r"\badx\b", r"aroon", r"parabolic")),
    ("trend", 1, (r"trends?", r"moving averages?", r"\bemas?\b", r"\bsma\b", r"slope", r"regression"))) for p in pats)
_FOUND = [(f, re.compile(r"(?<![a-z])(?:%s)(?![a-z])" % p), w) for f, p, w in _WORDS]
#: What the code calls -> family, when words said nothing. Only helpers that belong to one kind of idea.
_CODE = {"vwap": "volume", "volume_profile": "volume", "rsi": "mean_reversion"}
_ENOUGH = 3.0


def _plain(text: Any) -> str:
    return re.sub(r"[\s_/-]+", " ", str(text or "")[:20_000].lower())


def _main_words(text: str) -> str:
    """What a strategy.md says it does: up to where it speaks of failures and doubts."""
    return re.split(r"(?im)^(?:#+\s*(?:the case against|when it fails|risks?|notes?|why not|evidence|results?)|\*\*when it fails)", text, maxsplit=1)[0][:1500]


def family_how(strategy: Any) -> Dict:
    """``{"family", "from": "family"|"tags"|"data"|"words"|"code"|"none", "how"}`` for a strategy's name, or for a dict with
    any of ``name, family, tags, inputs, text`` (or ``says``, ``description``) and ``code``."""
    s = {"name": strategy} if isinstance(strategy, str) else dict(strategy) if isinstance(strategy, dict) else {}
    front = s.get("front") if isinstance(s.get("front"), dict) else {}
    text = " ".join(str(s[k]) for k in ("text", "says", "description", "idea") if isinstance(s.get(k), str))
    name = s.get("name") if isinstance(s.get("name"), str) else s.get("strategy") if isinstance(s.get("strategy"), str) else ""
    code = s.get("code") if isinstance(s.get("code"), str) else ""
    if name and not text and not front:
        front, text, code = _on_disk(name, code)
    front = {**front, **{k: s[k] for k in ("family", "tags", "inputs") if s.get(k)}}
    front["tags"] = front.get("tags") if isinstance(front.get("tags"), list) else []
    lab = ideas.label(front)
    if lab["family"] != "other" or lab["from"] == "family":     # who wrote "other" meant it
        return lab
    said = _LABELS.get(re.sub(r"[\s-]+", "_", str(front.get("family") or "").strip().lower()))
    if said:
        return {"family": said, "from": "family", "how": f"family: {front['family']} in strategy.md means {ideas.word(said)}"}
    asks = [n for n in front.get("inputs") or [] if isinstance(n, str) and n in blocks._DATA and n not in inputs.COMPUTED]
    if asks:
        fam = blocks._DATA[asks[0]][1][0]
        return {"family": fam, "from": "data", "how": f"it reads {inputs.WORDS[asks[0]]}"}
    score: Dict[str, float] = {}
    why: Dict[str, List[str]] = {}
    tags = " ".join(str(t) for t in front["tags"])
    for part, weight in ((_plain(name), 1.5), (_plain(tags), 1.0), (_plain(_main_words(text)), 0.67)):
        for f, rx, w in _FOUND:
            hit = rx.search(part)
            if hit:
                score[f] = score.get(f, 0.0) + w * weight
                why.setdefault(f, []).append(hit.group(0))
    if score:
        order = sorted(score, key=lambda f: (-score[f], ideas.PRIORITY.index(f)))
        top, second = order[0], score[order[1]] if len(order) > 1 else 0.0
        if score[top] >= _ENOUGH and score[top] - second >= 1.0:
            return {"family": top, "from": "words", "how": "its name and description say " + ", ".join(dict.fromkeys(why[top]))}
        if score[top] >= _ENOUGH or len(order) > 1:
            return {"family": "other", "from": "none", "how": "its words point to more than one kind: " + ", ".join(ideas.word(f) for f in order[:3])}
    hits = {_CODE[h] for h in re.findall(r"\b([a-z_]+)\(", code) if h in _CODE and h in auto_gate.INDICATORS}
    if len(hits) == 1 and not score:
        fam = hits.pop()
        return {"family": fam, "from": "code", "how": f"its code measures {ideas.word(fam)}"}
    return {"family": "other", "from": "none", "how": "nothing in its tags, words or data names a kind"}


def _on_disk(name: str, code: str) -> Tuple[Dict, str, str]:
    """Front matter, words and code of a strategy in the strategy folders. The code is only read as text."""
    from . import spec
    try:
        folder = spec.discover().get(name)
        if folder is None:
            return {}, "", code
        raw, body = spec.read_front_matter(folder / "strategy.md")
        front = spec.yaml.safe_load(raw)
        path = folder / "signal.py"
        return front if isinstance(front, dict) else {}, str(body), path.read_text(encoding="utf-8")[:60_000] if path.exists() else code
    except Exception:  # noqa: BLE001 - a strategy that cannot be read is judged by its name
        return {}, "", code


def families_for(strategy: Any) -> str:
    """The kind of idea of a strategy that carries none: from its tags, the data it reads and its words. ``other`` when unsure."""
    return family_how(strategy)["family"]
