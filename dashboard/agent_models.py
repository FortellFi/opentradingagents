"""Preferred model per kind of work, for the person's own agent.

Read this first, because the page says it in one line too: **this app runs no AI model itself. The
person's own agent does.** With Auto ideas on (``auto_ideas.py``, off by default) the app asks that
agent program for one idea at a time, on the person's own plan, and there it does pass on a model: the
one set for Auto ideas, else the "build" kind here. Otherwise these are only preferences the agent
reads and follows if its product can choose a model. When the agent reports the model it ran on
(``OPENTRADINGAGENTS_MODEL`` on each command, read through ``state.agent_model``), the app records
that model on the journalled action; it cannot check which model actually ran.

So this file holds, per kind of work, the model the person would like the agent to use, as free text
the person types, or nothing, which means "whatever my agent uses" (the default for every kind). The
kinds are few and in plain words. A value is only a label, treated as data wherever it is read back:
it is length- and character-checked, and scrubbed of anything key-like before it leaves (``hide``).

"Last used" per kind is read from journal events that exist today (``state.read_journal``): the most
recent one of that kind's events that carries a reported ``model``. Where nothing maps, or nothing
carried a model, the kind shows "not recorded" and nothing is invented. When the last used model
differs from the preferred one, the page says so plainly ("asked for A, last used B").

Stored in ``agent_models.json`` in the app home: a mapping of kind key to the typed label, with only
the kinds the person has set. No file, or a missing key, means the default for that kind. A file that
cannot be read falls back to every kind on the default, and says so.
"""
import json
import time
from typing import Dict, List, Optional

from . import state
from .plain_words import hide

FILE = "agent_models.json"
MAX_LEN = 80

#: The default for every kind: the app asks for no particular model, so the agent uses whatever it
#: already uses. Stored as an empty label (or a missing key).
DEFAULT_TEXT = "whatever my agent uses"

#: The one-line truth the page and the CLI both show.
TRUTH = ("This app runs no AI model itself. Your agent does. With Auto ideas on, the app asks your own "
         "agent program for one idea at a time, on your own plan. These are preferences your agent reads "
         "and follows if it can choose a model; the app records the model your agent says it used and "
         "cannot check it.")

#: One plain sentence for the agent on what to do when it cannot choose a model.
IF_CANNOT_CHOOSE = ("If you cannot start a helper on the preferred model, carry on with whatever your "
                    "agent uses and say so once; always report the model you really used through "
                    "OPENTRADINGAGENTS_MODEL, never the preferred one.")

#: The kinds of work, few and in plain words. Each: key, label, what it covers in a few words, and the
#: journal events that record it (used only to read "last used"; ``()`` means the app records nothing
#: for this kind). The split follows how people work: judging an idea is not the same as building it,
#: so the models can differ. ``built``/``backtest``/``deployment`` are building; the sceptic's review
#: and a version switch are judgement.
KINDS = [
    {"key": "design", "label": "Designing and judging strategies",
     "covers": "Choosing an idea, setting its rules, judging a result.",
     "events": ("sceptic_review", "version_lock")},
    {"key": "build", "label": "Building and testing ideas",
     "covers": "Writing the strategy's code, running backtests, starting paper.",
     "events": ("built", "backtest", "deployment")},
    {"key": "research", "label": "News and research reading",
     "covers": "The news check before a trade, and the data and sources it reads.",
     "events": ("news_check", "news_answer", "news_sources_set", "data_source")},
    {"key": "lookup", "label": "Quick lookups",
     "covers": "Small checks, such as the indicator library and a quick status read.",
     "events": ()},
]
KEYS = [k["key"] for k in KINDS]
_BY_KEY = {k["key"]: k for k in KINDS}


# ---------------------------------------------------------------- the label

def clean_label(value) -> str:
    """A clean preferred-model label, or "" for the default. Raises ``ValueError`` with a plain
    sentence that names the next step and never repeats the value. A label is data, never a command:
    HTML and plain words are kept as typed (shown escaped on the page). Refused: length, control
    characters, and anything key-like, so a pasted key is never stored, journalled or logged."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("a model preference is text you type, such as a model name")
    label = value.strip()
    if not label:
        return ""
    if len(label) > MAX_LEN:
        raise ValueError(f"keep the model name under {MAX_LEN} characters (it is only a label)")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in label):
        raise ValueError("a model name is one line of plain text, with no control characters")
    # A model name is short and public. If the value looks key-like (``hide`` would blank part of
    # it), refuse it without echoing it, so a mistaken paste is never written anywhere.
    if hide(label) != label:
        raise ValueError("that looks like a key or secret, not a model name. A model name is a short "
                         "public label such as the one your agent reports; nothing was saved")
    return label


def _display(label: str) -> str:
    """What a stored label reads as: the default sentence when empty, else the label scrubbed of
    anything key-like (a second layer: ``clean_label`` already refuses one, this never shows one)."""
    return DEFAULT_TEXT if not label else hide(label)


# ---------------------------------------------------------------- storage

def _entry(label: str, at) -> Optional[Dict]:
    """One stored kind: ``{"model", "at"}`` for a real label, or None (reset to the default)."""
    if not label:
        return None
    return {"model": label, "at": int(at) if isinstance(at, (int, float)) else None}


def load() -> Dict:
    """``{"prefs": {key: {"model", "at"}}, "problem": str or None}``. Never raises: a file that cannot
    be read gives every kind on the default and names the problem. Only known keys with a usable,
    non-key-like label are kept, so a hand-edited, stale or key-carrying file can never carry a bad
    value into the rest of the app. The old ``{key: "model"}`` shape is still read (no set time)."""
    p = state.home() / FILE
    if not p.exists():
        return {"prefs": {}, "problem": None}
    try:
        raw = json.loads(p.read_text())
        if not isinstance(raw, dict):
            raise ValueError("not a mapping")
    except Exception as e:  # noqa: BLE001 - any bad file falls back to the safe default
        return {"prefs": {}, "problem": hide(f"{FILE} could not be read ({e}), so every kind uses the "
                                             f"default (whatever your agent uses); set it again")}
    prefs: Dict[str, Dict] = {}
    for key in KEYS:
        v = raw.get(key)
        model_raw = v.get("model") if isinstance(v, dict) else v
        at = v.get("at") if isinstance(v, dict) else None
        try:
            label = clean_label(model_raw)
        except ValueError:
            label = ""   # a bad or key-like stored label is ignored, never trusted
        entry = _entry(label, at)
        if entry:
            prefs[key] = entry
    return {"prefs": prefs, "problem": None}


def set_kind(kind: str, value, source: str) -> Dict:
    """Set (or, with an empty value, reset to the default) the preferred model for one kind. Grants
    no right and changes no permission. A key-like value is refused before anything is written or
    journalled. Journalled as ``agent_model_set``. Returns the new status."""
    if kind not in _BY_KEY:
        raise ValueError(f"kind must be one of {', '.join(KEYS)} (got {kind!r})")
    label = clean_label(value)   # refuses a key before this writes or journals anything
    ld = load()
    prefs = dict(ld["prefs"])
    old = (prefs.get(kind) or {}).get("model", "")
    if label:
        prefs[kind] = _entry(label, time.time())
    else:
        prefs.pop(kind, None)
    state.write_json(FILE, prefs)
    state.journal("agent_model_set", kind=kind, old=_display(old), new=_display(label),
                  source=source, **({k: v for k, v in state.agent_tags().items() if k == "model"}))
    return status()


# ---------------------------------------------------------------- last used, from the journal

def _last_used(events: tuple, rows: List[dict]) -> Optional[Dict]:
    """The most recent journal row among ``events`` that carries a reported model, as
    ``{"model", "at"}``; None when nothing maps or nothing carried a model."""
    if not events:
        return None
    best = None
    for r in rows:
        if r.get("event") in events and isinstance(r.get("model"), str) and r.get("model").strip():
            at = r.get("at")
            at = int(at) if isinstance(at, (int, float)) else 0
            if best is None or at >= best["at"]:
                best = {"model": hide(r["model"].strip()), "at": at}
    return best


def _seen_models(rows: List[dict]) -> List[str]:
    """Distinct model names this computer's own journal has recorded, newest first. The only source
    of suggestions: no fixed list ships, and no company is favoured."""
    seen: List[str] = []
    for r in reversed(rows):
        m = r.get("model")
        if isinstance(m, str) and m.strip():
            m = hide(m.strip())
            if m not in seen:
                seen.append(m)
    return seen


# ---------------------------------------------------------------- status

def status(loaded: Optional[Dict] = None) -> Dict:
    """What the CLI and the page show: the truth line, the if-cannot-choose sentence, the models seen
    on this computer, and per kind its label, its last used, and a gentle note only when the last used
    differs from the preferred one AND was recorded since the preference was set."""
    ld = loaded or load()
    prefs = ld["prefs"]
    rows = state.read_journal()
    kinds = []
    for k in KINDS:
        entry = prefs.get(k["key"]) or {}
        label = entry.get("model", "")
        set_at = entry.get("at")
        last = _last_used(k["events"], rows)
        # gentle: name a difference only when the last used was recorded since the preference was set,
        # so a model used before the person chose their preference is never flagged as a mismatch
        recent = bool(last and set_at is not None and last["at"] >= set_at)
        # one shared comparison folds the two spellings and the newest-of-family aliases, so a
        # preference "sonnet" against a last used "claude-sonnet-5-6", or "claude-opus-5.6" against
        # "claude-opus-5-6", is never flagged as a mismatch
        from . import model_list
        mismatch = bool(label and recent and not model_list.same_model(label, last["model"]))
        kinds.append({
            "key": k["key"], "label": k["label"], "covers": k["covers"],
            "preferred": _display(label) if label else None,   # scrubbed: never a raw key
            "preferred_text": _display(label),
            "is_default": not label,
            "records_none": not k["events"],   # the app records nothing for this kind
            "set_at": set_at,
            "last_used": last,
            "mismatch": mismatch,
        })
    return {"truth": TRUTH, "if_cannot_choose": IF_CANNOT_CHOOSE, "default_text": DEFAULT_TEXT,
            "max_len": MAX_LEN, "seen_models": _seen_models(rows), "kinds": kinds,
            "problem": ld["problem"]}
