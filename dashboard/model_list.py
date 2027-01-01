"""The list of AI models the picker offers, never hardcoded.

This app runs no AI model itself (see ``agent_models.py``). The preferred-model fields are only
labels the person's own agent reads. To help the person pick one without us keeping a list that
goes stale, the list of real models comes from a public source and is derived, not written here:

  https://openrouter.ai/api/v1/models   (public, no key)

So a new model, or a new company, appears by itself the next time the list is fetched; nothing in
this file names a company or a model. The reply is **untrusted**: every field is type-, length- and
character-checked, the count is capped, and the page escapes what it shows.

What we keep from each entry: its ``id`` ("vendor/model"), its ``name`` ("Company: Readable Name"),
and when it was created. We keep only text-out models, drop the ":batch"/":free"/":tee" doubles and
expired or dated copies, and group by the company the name gives. Groups are ordered by how many of
the person's own journal models belong to each company, then by the newest model.

The id the agent really accepts is not always the list's id: the list writes ``claude-opus-5.6`` but
Claude's own id is ``claude-opus-5-6``. The rule is derived from the data, not a table: drop the
vendor prefix, and for Claude models the dots become dashes (``_agent_id``). ``_canon`` folds the two
spellings together so a model the journal saw is matched to the same model in the list.

Fetching is off the request thread: the route reads the saved copy at once and, when it is missing or
older than a day (or on a forced refresh), starts one background fetch. Offline, or a failed fetch,
keeps the saved copy and says its date; with no saved copy at all, the page says the list could not be
loaded and free typing still works.

The ``claude`` program (Auto ideas' program, see ``agent_program.py``) also takes the aliases
``opus``/``sonnet``/``haiku``/``fable`` for the newest of that family (``claude --help``, ``--model``).
Where such a family is present in the data we offer "Newest Sonnet, follows new versions"; we offer no
such choice for other vendors, where it would not work.
"""
import json
import re
import threading
import time
import urllib.request
from typing import Dict, List, Optional

from . import state
from .plain_words import hide

URL = "https://openrouter.ai/api/v1/models"
USER_AGENT = "opentradingagents"          # nothing about the person goes in the request
CACHE = "cache/model_list.json"
TIMEOUT = 6.0                             # seconds, the fetch is cut off after this
MAX_BYTES = 8 * 1024 * 1024               # size cap on the reply (about 1 MB today)
MAX_MODELS = 2000                         # cap the count before we trust anything
FRESH_SECONDS = 24 * 60 * 60             # a saved copy younger than a day is used without a fetch
FAIL_BACKOFF = 5 * 60                     # after a failed fetch, wait this long before trying again (unless forced)
FEW = 5                                   # how many newest models a group shows before "Show all"

#: Model ids and names are short public labels. These bound the untrusted reply.
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,99}")
_DATE_SUFFIX = re.compile(r"-20\d{6}$")   # a dated copy of a model, e.g. "-20261221"
MAX_NAME = 120

#: The newest-of-family aliases the ``claude`` program documents (``claude --help``, ``--model``).
#: Not a list of models: a capability of that one program, used only for the company whose models it
#: runs. Each appears only when the data actually carries that Claude family.
CLAUDE_ALIASES = ("opus", "sonnet", "haiku", "fable")

_LOCK = threading.Lock()
_REFRESH: Dict[str, object] = {"running": False, "error": None, "at": 0}


# ---------------------------------------------------------------- id rules (from the data)

def _bare(model_id: str) -> str:
    """The model part of ``vendor/model[:suffix]``: drop the vendor prefix and any ":suffix"."""
    after = model_id.split("/", 1)[1] if "/" in model_id else model_id
    return after.split(":", 1)[0]


def _vendor(model_id: str) -> str:
    return (model_id.split("/", 1)[0] if "/" in model_id else "").strip().lower().lstrip("~")


def _agent_id(model_id: str) -> str:
    """The id the agent really accepts, derived from the data. Drop the vendor prefix; for Claude
    models the dots become dashes (``claude-opus-5.6`` -> ``claude-opus-5-6``). Other vendors keep the
    bare id as the list writes it (we cannot verify those; see the report)."""
    bare = _bare(model_id)
    if bare.lower().startswith("claude"):
        return bare.replace(".", "-")
    return bare


def _canon(text: str) -> str:
    """A spelling-independent key, so the same model written two ways folds to one (for dedup and for
    matching a journal model to a list model). Lowercase, drop the vendor prefix and any suffix, dots
    to dashes, and drop a trailing date."""
    s = (text or "").strip().lower()
    if "/" in s:
        s = s.split("/", 1)[1]
    s = s.split(":", 1)[0].replace(".", "-")
    return _DATE_SUFFIX.sub("", s)


def _company(name: str, vendor: str) -> str:
    """The company people know, from the name's "Company: Model"; else a tidied vendor id."""
    if ": " in name:
        head = name.split(": ", 1)[0].strip()
        if head:
            return head
    return vendor.replace("-", " ").title() if vendor else "Other"


def _readable(name: str) -> str:
    """The product people know, from the name's "Company: Model"; else the whole name."""
    return name.split(": ", 1)[1].strip() if ": " in name else name.strip()


def _product(readables: List[str]) -> Optional[str]:
    """The product people know, worked out from the data: the first word most of a company's model
    names share (GPT, Claude, Gemini, Grok). None when there is no clear shared first word, so the
    group is named by its company alone. No product names are written here."""
    firsts: Dict[str, int] = {}
    total = 0
    for r in readables:
        w = r.split(" ", 1)[0].strip()
        m = re.match(r"[A-Za-z]+", w)     # the brand before the version glued to it ("GPT-6.2" -> "GPT")
        token = m.group(0) if m else ""
        if len(token) >= 2:
            firsts[token] = firsts.get(token, 0) + 1
            total += 1
    if not firsts or not total:
        return None
    word, n = max(firsts.items(), key=lambda kv: kv[1])
    return word if n * 2 >= total else None     # a majority share the word


def same_model(pref: str, used: str) -> bool:
    """Whether a preferred model and a journal "last used" model are the same model, folding the two
    spellings (dots/dashes, vendor prefix) and the newest-of-family aliases: a preference ``sonnet``
    matches any ``claude-sonnet-*`` the journal recorded, and ``claude-opus-5.6`` matches
    ``claude-opus-5-6``. Shared by the picker and ``agent_models`` so neither flags a false mismatch."""
    p = (pref or "").strip().lower()
    u = _canon(used)
    if p in CLAUDE_ALIASES:
        return u.startswith("claude-" + p)
    return _canon(p) == u


def _expired(exp) -> bool:
    """Whether an ``expiration_date`` is in the past. The source writes it as epoch seconds or as an
    ISO date string ("2027-01-10"); both are read, and anything unreadable is treated as not expired."""
    if isinstance(exp, (int, float)) and exp:
        return exp < time.time()
    if isinstance(exp, str) and exp.strip():
        s = exp.strip().replace("Z", "+00:00")
        try:
            from datetime import datetime, timezone
            d = datetime.fromisoformat(s[:19]) if "T" in s else datetime.fromisoformat(s[:10])
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.timestamp() < time.time()
        except ValueError:
            return False
    return False


# ---------------------------------------------------------------- fetch and validate (untrusted)

def _valid_item(m) -> Optional[Dict]:
    """Keep only what we trust: a text-out model with a safe id and name. None drops it."""
    if not isinstance(m, dict):
        return None
    mid = m.get("id")
    name = m.get("name")
    if not isinstance(mid, str) or not _ID.fullmatch(mid):
        return None
    if not isinstance(name, str):
        return None
    name = name.strip()
    if not name or len(name) > MAX_NAME or any(ord(c) < 32 or ord(c) == 127 for c in name):
        return None
    arch = m.get("architecture")
    out = arch.get("output_modalities") if isinstance(arch, dict) else None
    if out != ["text"]:                       # a model that only writes text
        return None
    created = m.get("created")
    created = int(created) if isinstance(created, (int, float)) else 0
    if _expired(m.get("expiration_date")):
        return None                           # expired (epoch or ISO date)
    return {"id": mid, "name": hide(name), "created": created}


def fetch(timeout: float = TIMEOUT) -> List[Dict]:
    """Read the source once and return the validated, trimmed items. Raises on any network or shape
    problem. No part of the person is in the request; the User-Agent is a plain client name."""
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - fixed https URL
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("the model list was larger than expected")
    doc = json.loads(raw.decode("utf-8", "replace"))
    data = doc.get("data") if isinstance(doc, dict) else None
    if not isinstance(data, list):
        raise ValueError("the model list was not in the expected shape")
    items: List[Dict] = []
    for m in data[:MAX_MODELS]:
        it = _valid_item(m)
        if it:
            items.append(it)
    if not items:
        raise ValueError("the model list held no usable models")
    return items


# ---------------------------------------------------------------- cache

def _recheck(m) -> Optional[Dict]:
    """A trimmed, already-validated item re-read from the cache: check the small shape again (a
    hand-edited cache is never trusted), but do not require the source's full architecture block."""
    if not isinstance(m, dict):
        return None
    mid, name, created = m.get("id"), m.get("name"), m.get("created")
    if not isinstance(mid, str) or not _ID.fullmatch(mid):
        return None
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        return None
    return {"id": mid, "name": hide(name.strip()),
            "created": int(created) if isinstance(created, (int, float)) else 0}


def _read_cache() -> Optional[Dict]:
    try:
        raw = state.read_json(CACHE, None)
    except Exception:  # noqa: BLE001 - a bad cache is treated as none
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("models"), list):
        return None
    at = raw.get("fetched_at")
    return {"fetched_at": int(at) if isinstance(at, (int, float)) else 0,
            "models": [m for m in (_recheck(x) for x in raw["models"]) if m]}


def _write_cache(items: List[Dict]) -> None:
    (state.home() / "cache").mkdir(parents=True, exist_ok=True)
    state.write_json(CACHE, {"fetched_at": int(time.time()), "models": items})


def _refresh_now() -> None:
    """One background fetch; never raises. Records the outcome in ``_REFRESH``."""
    try:
        items = fetch()
        _write_cache(items)
        with _LOCK:
            _REFRESH.update(running=False, error=None, at=int(time.time()))
    except Exception as e:  # noqa: BLE001 - a failed fetch keeps the saved copy
        with _LOCK:
            _REFRESH.update(running=False, error=hide(str(e)[:200]), at=int(time.time()))


def _maybe_refresh(force: bool, allow_fetch: bool, blocking: bool = False) -> bool:
    """Start one fetch when the saved copy is missing, older than a day, or forced. The outbound read
    happens only on this computer's own page or the CLI (``allow_fetch``), like the Data page; a remote
    link only reads the saved copy. After a failed fetch it waits ``FAIL_BACKOFF`` before trying again
    (unless ``force``), so a page that keeps polling never loops on the source. ``blocking`` runs the
    fetch in the foreground (the CLI), else in the background. Returns whether a fetch is now running."""
    if not allow_fetch and not force:
        return False
    cache = _read_cache()
    stale = force or not cache or (time.time() - cache["fetched_at"]) > FRESH_SECONDS
    if not stale:
        return False
    with _LOCK:
        if _REFRESH["running"]:
            return True
        # back off after a recent failure, so a missing or stale copy is not retried on every GET
        if not force and _REFRESH["error"] and (time.time() - (_REFRESH["at"] or 0)) < FAIL_BACKOFF:
            return False
        _REFRESH.update(running=True)
    if blocking:
        _refresh_now()
        return False
    threading.Thread(target=_refresh_now, daemon=True).start()
    return True


# ---------------------------------------------------------------- build the groups

def _dedup(items: List[Dict]) -> List[Dict]:
    """Fold doubles (``:batch``/``:free``/``:tee``, dated copies) to one per model, keeping the
    newest; on a tie the plain id without a ":suffix" wins."""
    best: Dict[str, Dict] = {}
    for m in items:
        k = _canon(m["id"])
        cur = best.get(k)
        if cur is None:
            best[k] = m
            continue
        newer = m["created"] > cur["created"]
        same = m["created"] == cur["created"]
        plainer = (":" not in m["id"]) and (":" in cur["id"])
        if newer or (same and plainer):
            best[k] = m
    return list(best.values())


def _journal_models(rows: List[dict]) -> List[str]:
    out: List[str] = []
    for r in rows:
        m = r.get("model")
        if isinstance(m, str) and m.strip():
            out.append(m.strip())
    return out


def _model_entry(m: Dict) -> Dict:
    return {"id": _agent_id(m["id"]), "name": _readable(m["name"]),
            "created": m["created"], "alias": False, "resolves": None}


def _alias_entries(company_models: List[Dict]) -> List[Dict]:
    """The "newest of family" choices for Claude, one per alias family present in the data. Each saves
    the alias word and shows which concrete model it resolves to now."""
    out = []
    for fam in CLAUDE_ALIASES:
        fam_models = [m for m in company_models if _bare(m["id"]).lower().startswith("claude-" + fam)]
        if not fam_models:
            continue
        newest = max(fam_models, key=lambda m: m["created"])
        out.append({"id": fam, "name": f"Newest {fam.title()}", "created": newest["created"],
                    "alias": True, "resolves": _readable(newest["name"])})
    return out


def _program_vendors(program_filter: Optional[str]) -> Optional[set]:
    """Which companies' models the given program can run, derived from the program, or None for no
    filter. ``claude`` runs Claude (Anthropic) models and the Claude aliases; nothing else is known to
    work, so for that program only that company is offered."""
    if not program_filter:
        return None
    from . import agent_program
    p = agent_program.PROGRAMS.get(program_filter) or {}
    if (p.get("program") or "").strip().lower() == "claude":
        return {"anthropic"}
    return set()   # a program we cannot map runs nothing we can verify


def build(items: List[Dict], journal: List[str], program_filter: Optional[str] = None) -> Dict:
    """Group the models by company and order them. ``journal`` are the model names this computer has
    seen (to order companies and to flag which models were used here). ``program_filter`` limits the
    list to the companies a program can run."""
    keep_vendors = _program_vendors(program_filter)
    seen = {_canon(j) for j in journal}
    by_company: Dict[str, Dict] = {}
    for m in _dedup(items):
        vendor = _vendor(m["id"])
        if keep_vendors is not None and vendor not in keep_vendors:
            continue
        company = _company(m["name"], vendor)
        g = by_company.setdefault(vendor or company, {"company": company, "vendor": vendor, "models": []})
        g["models"].append(m)

    groups = []
    for g in by_company.values():
        ms = sorted(g["models"], key=lambda m: m["created"], reverse=True)
        here = sum(1 for m in ms if _canon(m["id"]) in seen)
        entries = _alias_entries(ms) if g["vendor"] == "anthropic" else []
        entries += [_model_entry(m) for m in ms]
        for e in entries:
            e["used_here"] = (not e["alias"]) and (_canon(e["id"]) in seen)
        groups.append({"company": g["company"], "vendor": g["vendor"],
                       "product": _product([m["name"] for m in entries if not m["alias"]]),
                       "here": here, "size": len(ms), "newest": ms[0]["created"] if ms else 0,
                       "count": len(entries), "models": entries})
    # people look for the names they know: models used here first, then the companies with the most
    # models in the data (so OpenAI, Google, Anthropic lead a fresh list), then the newest model
    groups.sort(key=lambda g: (g["here"], g["size"], g["newest"]), reverse=True)
    return {"groups": groups, "filtered_empty": keep_vendors is not None and not groups}


# ---------------------------------------------------------------- the page / CLI payload

def catalog(force: bool = False, program_filter: Optional[str] = None,
            allow_fetch: bool = True, blocking: bool = False) -> Dict:
    """What the picker and the CLI show. Reads the saved copy at once. On this computer's own page or
    the CLI (``allow_fetch``) it fetches when the copy is missing, stale or forced, but after a failed
    fetch it waits ``FAIL_BACKOFF`` before trying again, so a polling page never loops on the source.
    ``blocking`` fetches in the foreground (the CLI) so the answer holds the new list. Never raises."""
    refreshing = _maybe_refresh(force, allow_fetch, blocking=blocking)
    cache = _read_cache()
    rows = state.read_journal()
    journal = _journal_models(rows)
    with _LOCK:
        err = _REFRESH["error"]
    if not cache:
        if refreshing:
            note = "Loading the model list for the first time."
        elif err:
            note = f"The model list could not be loaded ({err}), so type the model your agent uses."
        else:
            note = "The model list could not be loaded, so type the model your agent uses."
        return {"groups": [], "fetched_at": None, "stale": True, "refreshing": refreshing,
                "could_not_load": not refreshing, "note": note, "program_filter": program_filter,
                "filtered_empty": False}
    built = build(cache["models"], journal, program_filter)
    age = time.time() - cache["fetched_at"]
    stale = age > FRESH_SECONDS
    note = ""
    if refreshing:
        note = "Refreshing the model list."
    elif built["filtered_empty"]:
        note = "No model in the saved list can run through this program."
    elif err and stale:
        note = "Could not refresh the list; showing the saved copy."
    return {"groups": built["groups"], "fetched_at": cache["fetched_at"], "stale": stale,
            "refreshing": refreshing, "could_not_load": False, "note": note,
            "filtered_empty": built["filtered_empty"], "program_filter": program_filter}
