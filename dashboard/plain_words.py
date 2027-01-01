"""Plain words for errors and refusals: one short sentence a person can read.

The engine and the adapters keep their own exact text (the journal, the logs and every check
that matches on it use that). Only what is shown is turned into plain words, at the edge: the
API answers (``payload``), the event stream and the command line. The original text, with
anything key-like hidden, goes beside it as ``detail``. Nothing on disk is rewritten, so old
journal rows read for the page get plain words too.

Rules:

* The meaning and every number that matters are kept. A sentence never says an order was or
  was not placed unless the text it came from says so (an adapter may say so for a refusal of
  the order itself, from the venue's own answer to that request).
* Our own sentences are left as they are: only raw venue text is rewritten (an HTTP envelope,
  a JSON body, a rate limit, a network failure, a traceback) and a few long refusals of our
  own that have a short form (not enough room, too small).
* An error nobody knows gets a safe general sentence, never raw JSON.
* Codes a venue uses map through the adapter's optional ``plain_error`` (classmethod), never
  here: the core knows only HTTP statuses and common shapes.
"""
import functools
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple  # noqa: F401

from . import certs

#: Fields shown to people that may carry an error or a reason. Each keeps its name and holds the
#: plain sentence; ``detail`` beside it holds the original when it differs.
FIELDS = ("error", "reason", "account_loss_error")
LIST_FIELDS = ("reasons",)
DETAIL = "detail"
#: The technical text of a certificate this computer could not verify (certs.py), folded on the page:
#: shown as it is, with anything key-like hidden like every other text.
HIDE_ONLY = ("technical", "account_technical")
#: The general sentence for an error no rule knows.
UNKNOWN = "Something went wrong. The details have the full text."

_METHOD = r"(?:GET|POST|PUT|DELETE|PATCH)"
#: "<Venue> <METHOD> <path> failed (<status>): <body>"
_HTTP = re.compile(r"(?P<venue>[A-Z][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*){0,2}) (?P<method>" + _METHOD +
                   r") (?P<path>\S+) failed \((?P<status>\d{3})\):? ?(?P<body>.*)", re.S)
#: "<Venue> <METHOD> <path> failed: <reason>" (no answer: the network)
_NET = re.compile(r"(?P<venue>[A-Z][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*){0,2}) (?P<method>" + _METHOD +
                  r") (?P<path>\S+) failed: (?P<body>.*)", re.S)
#: "<Venue> has rate-limited this key until HH:MM"
_RATE = re.compile(r"(?P<venue>[A-Z][A-Za-z0-9.]*(?: [A-Z][A-Za-z0-9.]*){0,2}) has rate-limited this key "
                   r"until (?P<until>\d{1,2}:\d{2})")
_NET_WORDS = ("timed out", "timeout", "urlopen error", "connection refused", "connection reset",
              "remote end closed", "name or service not known", "nodename nor servname",
              "temporary failure in name resolution", "network is unreachable", "ssl:", "eof occurred")
_RAW_JSON = re.compile(r"[\[{]\s*\"[A-Za-z_]+\"\s*:")
_TRACE = re.compile(r"Traceback \(most recent call last\)|\b[A-Z][A-Za-z]+(?:Error|Exception): |"
                    r"<[a-z_.]+ object at 0x[0-9a-f]+>")
_MONEY = r"\$(-?[\d,]+(?:\.\d+)?)"
_SMALL = re.compile(r"this trade would be " + _MONEY + r", under (?P<who>.+?)'s minimum of " + _MONEY)
_ROOM = re.compile(r"(?:this trade could lose " + _MONEY + r" at its stop|open trades could lose " + _MONEY +
                   r" at their stops and this one " + _MONEY + r" more)"
                   r"(?:; with a [\d.]+% allowance for stops filling late that is " + _MONEY + r"|, " + _MONEY +
                   r" in all)?, but (?:only " + _MONEY + r" is left|(?P<none>nothing) is left)")


#: "the stop 40.918237638 is on the wrong side of the price 40.9"
_SIDE = re.compile(r"\bthe stop ([\d.eE+-]+) is on the wrong side of the price ([\d.eE+-]+)")


def per_dollar(r: float) -> str:
    """An average in R as a beginner reads it: what comes back for each dollar risked."""
    return f"{'-' if r < -0.004 else '+'}${abs(r):.2f} for each $1 risked"


def times_risk(r: float) -> str:
    """A total in R, for texts that do not know the size of a trade."""
    return f"{abs(r):.1f} times what one trade risks"


def _short(s: str) -> str:
    """A price with at most six figures; a number that cannot be read stays as it is."""
    try:
        v = float(s)
    except ValueError:
        return s
    return f"{v:.0f}" if abs(v) >= 1e5 else f"{v:.6g}"


def _usd(s: str) -> str:
    return "$" + s


def _sentence(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").strip())
    if not s:
        return s
    s = s[0].upper() + s[1:]
    return s if s[-1] in ".!?" else s + "."


def _body(raw: str) -> Tuple[Optional[Dict], Optional[str], Optional[str]]:
    """(the JSON body if it reads as an object, its code, its own human message)."""
    raw = (raw or "").strip()
    body = None
    try:
        v = json.loads(raw)
        body = v if isinstance(v, dict) else None
    except ValueError:
        pass
    code = msg = None
    if body is not None:
        c = body.get("code")
        code = str(c) if isinstance(c, (str, int)) and not isinstance(c, bool) else None
        for k in ("error", "message", "msg", "detail"):
            if isinstance(body.get(k), str) and body[k].strip():
                msg = body[k]
                break
            if isinstance(body.get(k), dict) and isinstance(body[k].get("message"), str):
                msg = body[k]["message"]
                break
    else:   # cut off: still lift a code and a message out of what is there
        m = re.search(r"\"code\"\s*:\s*\"?([A-Za-z0-9_\-]+)", raw)
        code = m.group(1) if m else None
        m = re.search(r"\"(?:error|message|msg)\"\s*:\s*\"([^\"]{3,})", raw)
        msg = m.group(1) if m else None
    return body, code, msg


def _first_sentence(msg: str, limit: int = 80) -> Optional[str]:
    """The venue's own message, first sentence, when it reads as words (no JSON, not too long)."""
    s = re.sub(r"\s+", " ", (msg or "").strip())
    if not s or _RAW_JSON.search(s) or "{" in s or "}" in s:
        return None
    s = re.split(r"(?<=[.!?])\s|;\s", s)[0].strip()
    if len(s) > limit:
        cut = s[:limit].rsplit(" ", 1)[0].rstrip(",;:")
        s = cut + "..."
    return s


def _adapters() -> Iterable[type]:
    """Every adapter class loaded in this process, and the built-in ones (their classes only: no
    keys, no network), for their optional ``plain_error``."""
    from . import adapters as ad
    for e in getattr(ad, "NATIVE_EXCHANGES", []) or []:
        kind = e.get("kind") if isinstance(e, dict) else None
        if kind and kind not in ("ccxt", "local") and kind not in _LOADED:
            _LOADED.add(kind)
            try:
                ad.adapter_class({"kind": kind})
            except Exception:  # noqa: BLE001 - one that cannot load keeps the general rules
                pass
    seen, todo = [], list(ad.BaseAdapter.__subclasses__())
    while todo:
        c = todo.pop()
        if c not in seen:
            seen.append(c)
            todo.extend(c.__subclasses__())
    return seen


_LOADED: set = set()


def _venue_says(venue: str, status: Optional[int], code: Optional[str], body: Optional[Dict],
                method: Optional[str], path: Optional[str]) -> Optional[str]:
    for cls in _adapters():
        fn = getattr(cls, "plain_error", None)
        label = str(getattr(cls, "label", "") or "")
        if fn is None or not label or label.lower() != venue.lower():
            continue
        try:
            out = fn(status, code, body, method, path)
        except Exception:  # noqa: BLE001 - a mapper that fails falls back to the general rules
            out = None
        if isinstance(out, str) and out.strip():
            return _sentence(out)
    return None


def _http(venue: str, method: str, path: str, status: int, raw: str, status_view: bool) -> str:
    body, code, msg = _body(raw)
    own = _venue_says(venue, status, code, body, method, path)
    if own:
        return own
    again = " Trying again." if status_view else ""
    if status == 429:
        return f"{venue} asked us to slow down.{again}"
    if status >= 500:
        return f"{venue} had a problem on its side ({status}).{again}"
    if status in (401, 403):
        return f"{venue} did not accept the key ({status}). Check the connection."
    said = _first_sentence(msg) if msg else None
    if said:
        return _sentence(f"{venue} said: {said}")
    if status == 404:
        return f"{venue} could not find what was asked ({status})."
    return f"{venue} refused the request ({status})."


def _network(venue: str, status_view: bool) -> str:
    return f"Could not reach {venue}." + (" Trying again." if status_view else "")


def _own(text: str) -> Optional[str]:
    """Our own long refusals that have a short form, numbers kept."""
    m = _SMALL.search(text)
    if m:
        return f"Too small: {_usd(m.group(1))} is under the {_usd(m.group(3))} minimum."
    m = _SIDE.search(text)
    if m:
        return f"The stop ({_short(m.group(1))}) is on the wrong side of the price ({_short(m.group(2))})."
    m = _ROOM.search(text)
    if m:
        one, open_, new, need_a, need_b, left = (m.group(i) for i in range(1, 7))
        need = need_a or need_b or one or new
        if not need:
            return None
        rest = "nothing is left" if m.group("none") else f"only {_usd(left)} is left"
        return f"Not enough room: this trade needs {_usd(need)}, {rest}."
    return None


@functools.lru_cache(maxsize=4096)
def _plain(text: str, status_view: bool) -> str:
    s = text.strip()
    if any(said in s for said in certs.SHORT.values()):
        return text   # certs.py already said it plainly: the cause must not become "could not reach"
    own = _own(s)
    if own:
        return own
    m = _RATE.search(s)
    if m:
        tail = f" Trying again at {m.group('until')}." if status_view else f" No calls until {m.group('until')}."
        return f"{m.group('venue')} asked us to slow down.{tail}"
    m = _HTTP.search(s)
    if m:
        out = _http(m.group("venue"), m.group("method"), m.group("path"), int(m.group("status")),
                    m.group("body"), status_view)
        return _with_lead(s, m.start(), out)
    m = _NET.search(s)
    if m:
        venue, low = m.group("venue"), m.group("body").lower()
        if any(w in low for w in _NET_WORDS) or not ("expecting" in low or "json" in low or "decode" in low):
            return _with_lead(s, m.start(), _network(venue, status_view))
        return _with_lead(s, m.start(), f"{venue} sent an answer that could not be read.")
    low = s.lower()
    j = _RAW_JSON.search(s)
    if j:
        _, code, msg = _body(s[j.start():])
        said = _first_sentence(msg) if msg else None
        lead = s[:j.start()].strip(" :({[")
        if said and re.fullmatch(r"[A-Za-z][A-Za-z0-9.]{1,20}", lead or ""):   # "binance {...}"
            return _sentence(f"{lead[0].upper() + lead[1:]} said: {said}")
        return _with_lead(s, j.start(), _sentence(said) if said else UNKNOWN)
    if _TRACE.search(s):
        if any(w in low for w in _NET_WORDS):
            return "Could not reach the venue." + (" Trying again." if status_view else "")
        return UNKNOWN
    if any(w in low for w in ("timed out", "urlopen error", "connection refused", "connection reset")):
        return "Could not reach the venue." + (" Trying again." if status_view else "")
    return text


def _with_lead(s: str, start: int, out: str) -> str:
    """Keep a short lead of our own before the raw part ("the balance could not be read"), as
    its own sentence; a long lead is left to the detail."""
    lead = s[:start].rstrip(" (:-").strip()
    lead = re.sub(r"\b[A-Z][A-Za-z]+(?:Error|Exception)$", "", lead).rstrip(" (:-").strip()
    if lead and len(lead) <= 60 and not _RAW_JSON.search(lead):
        return _sentence(lead) + " " + out
    return out


def plain(text: Any, status_view: bool = False) -> Any:
    """One plain sentence for an error or a refusal. ``status_view``: the text describes a read
    that is tried again on its own (an account or position check), so "Trying again" may be
    said; for a row of something that happened it is not. Anything that is not a string, or is
    already plain, comes back as it is, except that anything key-like is always hidden: in the
    text before it is cut to a sentence (a venue that echoes a key), and in the sentence made."""
    if not isinstance(text, str) or not text.strip():
        return text
    return _hide(_plain(_hide(text), bool(status_view)))


#: What a text becomes when it cannot be checked for keys: it is held back, never shown raw.
HELD_BACK = "This text was held back because it could not be checked for keys."


def _hide(text: str) -> str:
    """``text`` with every key, address, token or private key block in it blanked (the same
    judge the chat uses, ``secret_scan.scrub_secrets``), and every exact key value this process
    holds. Order ids, symbols, prices, dates and words stay. If the check itself fails, the text
    is held back (``HELD_BACK``), never returned as it was."""
    from . import secret_scan
    return _hide_cached(text, secret_scan.exact_version())


@functools.lru_cache(maxsize=4096)
def _hide_cached(text: str, _version: int) -> str:
    try:
        from .secret_scan import scrub_secrets
        return scrub_secrets(text)
    except Exception:  # noqa: BLE001 - fail closed: a text that could not be checked is not shown
        return HELD_BACK


def hide(value: Any) -> Any:
    """``_hide`` for any value: strings are hidden, lists and dicts are walked, the rest kept."""
    if isinstance(value, str):
        return _hide(value) if value else value
    if isinstance(value, list):
        return [hide(v) for v in value]
    if isinstance(value, dict):
        return {k: hide(v) for k, v in value.items()}
    return value


def hide_text_fields(obj: Any, keys: Iterable[str], _depth: int = 0) -> Any:
    """A copy of ``obj`` with the value of every key in ``keys`` hidden (``hide``), at any depth
    of nested dicts and lists. Every other value (ids, prices, sizes, stops, states) is kept as it
    is; a container with nothing to hide comes back as the same object."""
    if _depth > 40:
        return obj
    if isinstance(obj, dict):
        new = None
        for k, v in obj.items():
            nv = hide(v) if k in keys else hide_text_fields(v, keys, _depth + 1)
            if nv is not v and nv != v:
                new = new if new is not None else dict(obj)
                new[k] = nv
        return new if new is not None else obj
    if isinstance(obj, list):
        new_list = None
        for i, v in enumerate(obj):
            nv = hide_text_fields(v, keys, _depth + 1)
            if nv is not v:
                new_list = new_list if new_list is not None else list(obj)
                new_list[i] = nv
        return new_list if new_list is not None else obj
    return obj


def _differs(a: str, b: str) -> bool:
    norm = lambda x: re.sub(r"[\s.]+$", "", re.sub(r"\s+", " ", x.strip())).lower()  # noqa: E731
    return norm(a) != norm(b)


def fields(d: Dict[str, Any], status_view: Optional[bool] = None) -> Dict[str, Any]:
    """A copy of ``d`` with each shown field (``FIELDS``, ``LIST_FIELDS``) in plain words and the
    originals in ``detail`` when they differ. A row of something that happened (it has an
    ``event``) never says "Trying again"."""
    sv = ("event" not in d) if status_view is None else status_view
    out, details = None, []
    for k in FIELDS:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            p = plain(v, sv)            # key-like text already hidden, in and out
            hid = _hide(v)
            if p != v and (_differs(p, v) or hid != v):   # stored even when hiding was the only change
                out = out if out is not None else dict(d)
                out[k] = p
                if _differs(p, hid):
                    details.append(hid)
    for k in LIST_FIELDS:
        v = d.get(k)
        if isinstance(v, list) and any(isinstance(x, str) for x in v):
            new = [plain(x, sv) if isinstance(x, str) else x for x in v]
            changed = [x for x, y in zip(v, new) if isinstance(x, str) and y != x
                       and (_differs(y, x) or _hide(x) != x)]
            if changed:
                out = out if out is not None else dict(d)
                out[k] = new
                details.extend(_hide(x) for x, y in zip(v, new) if x in changed and _differs(y, _hide(x)))
    for k in HIDE_ONLY:
        if isinstance(d.get(k), str) and _hide(d[k]) != d[k]:
            out = out if out is not None else dict(d)
            out[k] = _hide(d[k])
    if isinstance(d.get(DETAIL), str) and _hide(d[DETAIL]) != d[DETAIL]:   # a detail of its own
        out = out if out is not None else dict(d)
        out[DETAIL] = _hide(d[DETAIL])
    if out is None:
        return d
    if not isinstance(d.get(DETAIL), str) and details:
        seen: List[str] = []
        for x in details:
            if x not in seen:
                seen.append(x)
        out[DETAIL] = "\n".join(seen)
    return out


def payload(obj: Any, _depth: int = 0) -> Any:
    """``obj`` with every dict in it passed through ``fields``: new containers only where
    something changed, so a payload with nothing raw in it comes back as the same object."""
    if _depth > 40:
        return obj
    if isinstance(obj, dict):
        new = None
        for k, v in obj.items():
            nv = payload(v, _depth + 1)
            if nv is not v:
                new = new if new is not None else dict(obj)
                new[k] = nv
        base = new if new is not None else obj
        return fields(base)
    if isinstance(obj, list):
        new_list = None
        for i, v in enumerate(obj):
            nv = payload(v, _depth + 1)
            if nv is not v:
                new_list = new_list if new_list is not None else list(obj)
                new_list[i] = nv
        return new_list if new_list is not None else obj
    return obj
