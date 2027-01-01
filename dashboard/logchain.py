"""Makes a change to the activity log visible. It cannot prevent one.

* **Link.** Each new line of the three logs carries ``chain``: the hash of every byte from the start
  of the last linked line up to it. Normally that is the line before. The first linked line covers the
  whole older file, which is never rewritten. A changed, added or removed line breaks the next link.
* **Note.** ``.<file>.head`` holds the hash of the newest line, which has nothing after it yet. It is
  written after the line, so a crash between the two leaves an older note that still fits.
* **Start.** The first linked line of the trade and backtest logs is announced in the journal, so a log
  that is removed or emptied and starts again shows.
* **Code.** The daily message carries a short code of a journal line that holds the size and hash of all
  three logs. Someone with full access to the files can rebuild everything here, this check included.
  Only that code, outside this computer, shows it.

Three answers, and they are never mixed up. **edited**: what is there is not what was written.
**not_checked**: a part cannot be judged, because an older version of this program wrote lines without a
link, a crash cut a line off, or a note is gone. **unchanged**: every link fits. A check that fails says so.

Nothing here may stop or hold up trading: a line is written whatever goes wrong with its link, and
another program that holds a log's lock is waited for once, for a moment. What was written like that
says so in ``chain_unsure``, so it is never read as an edit.

The check only reads, always the whole log, and keeps no answer from before: nothing clears an edit
but the log being again as it was written.
"""
import base64
import hashlib
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from . import kept

try:
    import fcntl   # one writer at a time across processes: the command line and the dashboard
except ImportError:  # Windows: only this process's own writers wait for each other
    fcntl = None  # type: ignore

FIELD, UNSURE = "chain", "chain_unsure"
LOCK_S, STUCK_S = 0.2, 60.0   # wait this long for a lock; after that not at all for a minute
LOOK_BACK = 50     # how many lines a line written without the lock may be out of order
MAX_LISTED = 50
WORDS = {"journal.jsonl": "agent log", "trades.jsonl": "trade log", "runs.jsonl": "backtest log"}
JOURNAL = "journal.jsonl"
OWN = frozenset({"log_code", "log_started"})   # its own lines, left out by the journal's readers
FAILED = "The activity log could not be checked."
HONEST = ("This shows that a log was edited; it cannot prevent it. Someone with full access to these files could "
          "rebuild everything, this check included. Only the code sent to you in the daily message, outside this "
          "computer, shows that. Compare it with the one shown here.")
EDITED = {"changed": "{line} does not match the entry after it. It was edited, or an entry next to it was added or removed.",
          "malformed": "{line} is not an entry this program wrote.",
          "newest": "the newest entries, at {line}, were edited or removed, or lost when the computer lost power.",
          "gone": "the {word} was emptied, removed or replaced.",
          "mark": "the {word} no longer holds what it held on {when}."}
UNKNOWN = {"no_link": "{line} {has} no code. An older version of this program wrote {it}, or somebody added {it} by hand.",
           "cut": "{line} was cut off, probably by a crash.",
           "lock": "{line} was written while another program held the log, and its code does not tell what came before it.",
           "crossed": "{line} and the one before it were written at the same moment by two programs, one of which did "
                      "not wait for the other. Their order cannot be checked.",
           "link": "the code of {line} could not be worked out when it was written.",
           "no_note": "the note that guards the newest entry was missing, at {line}. An edit there would not show."}
_HASH = re.compile(r"[0-9a-f]{32}")
_mutex = threading.RLock()   # re-entrant: the first line of a log is also announced in the journal
_stuck: Dict[str, float] = {}   # log -> until when its lock is not waited for: another program holds it


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:32]


def _row(line: bytes) -> Optional[Dict]:
    try:
        r = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return r if isinstance(r, dict) else None


def _when(row: Optional[Dict]) -> Optional[int]:
    v = (row or {}).get("at", (row or {}).get("started_at"))
    return int(v) if type(v) in (int, float) and 0 <= v < 1e11 else None


def _hash(v: Any) -> bool:
    return isinstance(v, str) and bool(_HASH.fullmatch(v))


def _linked(line: bytes) -> Optional[Dict]:
    row = _row(line) if b'"chain"' in line else None
    return row if row and _hash(row.get(FIELD)) and _when(row) is not None else None


def _split(data: bytes) -> List[bytes]:
    return re.findall(rb"[^\n]*\n|[^\n]+", data)


def plain(row: Dict) -> Dict:
    """An entry as its readers know it: without what this module added."""
    row.pop(FIELD, None)
    row.pop(UNSURE, None)
    return row


# ------------------------------------------------------------------ writing

def append(path: Path, entry: Dict, default: Any = None) -> None:
    """Write one entry at the end of ``path``, linked to what is before it. One write call on a file
    opened for appending, so entries never mix; after a line cut off by a crash a new line is
    started. All of it is written or nothing. It raises what a plain append (``kept.append``) would raise,
    and nothing else, so on a full disk the entry can be kept and written later."""
    with open(path, "a+b", buffering=0, opener=lambda p, flags: os.open(p, flags, 0o644)) as f, \
            _locked(path, f) as held, _mutex:
        size, gap = kept.end_of(f)
        note, first = _note(path), False
        try:
            link, unsure, first = _link(f, size, gap, note)
        except Exception:  # noqa: BLE001 - whatever is wrong with the log, the entry is written
            link, unsure = digest(b"the link could not be worked out"), "link"
        unsure = "+".join(x for x in (unsure, None if held else "lock") if x)
        line = (json.dumps({**entry, FIELD: link, **({UNSURE: unsure} if unsure else {})},
                           sort_keys=True, default=default) + "\n").encode()
        pending = (note or {}).get("pending")   # the first linked line of a log is still to be announced
        if first and path.name in WORDS and path.name != JOURNAL:
            pending = digest(line)
        if first and (note is None or pending):   # before the line: a crash right after it still fits
            _keep(path, {"start": 0, "end": size, "hash": _digest_of(f, size), "pending": pending})
        kept.whole(f, gap + line)
        try:
            end = f.tell()   # after an append this is the end of this very line, whoever else wrote
            now = {"start": end - len(line), "end": end, "hash": digest(line)}
            _keep(path, {**now, "pending": pending})
            if pending:   # if this is cut short, the note still says it is to be said: twice does no harm
                from . import state
                state.journal("log_started", file=path.name, first=pending)
                _keep(path, now)
        except Exception:  # noqa: BLE001 - the entry is on disk; an older note still fits
            pass


@contextmanager
def _locked(path: Path, f) -> Iterator[bool]:
    """The lock between programs, waited for before the one between threads, so a program that holds
    it for ever costs each log one short wait and no thread waits for another's. Then the line is
    written without it, and says so: a log never holds up a trade."""
    end = time.monotonic() + (LOCK_S if time.monotonic() >= _stuck.get(str(path), 0.0) else 0.0)
    held = False
    while fcntl:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _stuck.pop(str(path), None)
            held = True
            break
        except BlockingIOError:
            if time.monotonic() >= end:
                _stuck.setdefault(str(path), time.monotonic() + STUCK_S)
                break
            time.sleep(0.002)
        except OSError:   # no locks on this disk
            break
    yield held   # closing the file lets the lock go


def _digest_of(f, size: int) -> str:
    f.seek(0)
    return digest(f.read(size))


def _link(f, size: int, gap: bytes, note: Optional[Dict]) -> Tuple[str, Optional[str], bool]:
    """The link of the next line, why it may not tell everything, and is it the first linked one?"""
    window = 8192
    while True:   # back to the last linked line, usually the last one
        start = max(0, size - window)
        f.seek(start)
        data = f.read(size - start)
        lines = _split(data)[1 if start else 0:]
        at = next((i for i in range(len(lines) - 1, -1, -1) if _linked(lines[i])), None)
        if at is not None or not start:
            break
        window *= 8
    if at is None:
        return digest(data + gap), None, True
    link = digest(b"".join(lines[at:]) + gap)
    if note is None:
        return link, "note", False
    if digest(lines[at]) != note["hash"] and not _still_there(f, size, note):
        return note["hash"], None, False   # the line it noted is not there: this one links to the lost one
    return link, None, False


def _still_there(f, size: int, note: Dict) -> bool:
    f.seek(note["start"])
    return note["end"] <= size and digest(f.read(note["end"] - note["start"])) == note["hash"]


def _keep(path: Path, note: Dict) -> None:
    tmp = path.with_name(f".{path.name}.head.{os.getpid()}.{threading.get_ident()}.tmp")   # nobody else's
    try:
        tmp.write_text(json.dumps(note))
        tmp.replace(path.with_name(f".{path.name}.head"))
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def _note(path: Path) -> Optional[Dict]:
    try:
        n = json.loads(path.with_name(f".{path.name}.head").read_text())
        ok = type(n["start"]) is int and type(n["end"]) is int and 0 <= n["start"] <= n["end"] and _hash(n["hash"])
        return n if ok and (n.get("pending") is None or _hash(n["pending"])) else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


# ------------------------------------------------------------------ checking

def _follow(path: Path) -> Dict:
    """One log from its first byte: every line that does not fit or cannot be judged, and in the
    journal this module's own lines."""
    note = _note(path)   # before the log, which only grows after it
    try:
        with open(path, "rb") as f:
            for _ in range(100 if fcntl else 0):
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(0.002)
                except OSError:
                    break
            data = f.read()
    except FileNotFoundError:
        data = b""
    bad, own, last = [], [], {"line": 0, "at": None, "event": None}
    since, first, region, newest, pos = None, None, 0, b"", 0
    seen: List[Tuple[int, int, str]] = []   # (start, start of the last linked line before it, how it was written)
    past: List[Tuple[Dict, bytes]] = []     # the same lines, to name them
    for n, line in enumerate(_split(data), 1):
        start, pos = pos, pos + len(line)
        row = _linked(line)
        me = {"line": n, "at": _when(row or _row(line)) or last["at"], "event": str((row or {}).get("event") or "")[:40]}
        unsure = str((row or {}).get(UNSURE) or "")
        sure = bool(row) and "lock" not in unsure
        if row:
            if "note" in unsure:
                bad.append({**me, "why": "no_note"})
            if row[FIELD] == digest(data[region:start]):
                pass
            elif (between := _out_of_order(data, seen, row[FIELD], sure)) is not None:
                if any(theirs != "plain" for _, _, theirs in seen[between:]):
                    bad.append({**me, "why": "crossed"})   # these would look like nothing at all
                if not since:   # lines without a link are listed below, but only once there is a linked one
                    bad += [{**them, "why": _unlinked(x)} for them, x in past[between:] if x.strip()]
            else:
                bad.append({**me, "why": "link" if "link" in unsure else "lock"} if "link" in unsure or not sure else
                           {**last, "why": "changed" if last["line"] else "gone"})
            since, first = since or me["at"], first or digest(line)
            if str(row.get("event")) in OWN and path.name == JOURNAL:
                if _sound(row):
                    own.append({**row, "at": me["at"], "code": _code(line)})
                else:
                    bad.append({**me, "why": "malformed"})
        elif since and line.strip():
            bad.append({**me, "why": _unlinked(line)})
        seen.append((start, region, "plain" if not row else "locked" if sure else "unlocked"))
        past.append((me, line))
        if row:
            region, newest = start, line
        last = me
    if note is None and since:
        bad.append({**last, "why": "no_note"})
    elif note and note["hash"] not in (digest(newest), digest(data[note["start"]:note["end"]])):
        bad.append({**last, "why": "newest" if last["line"] else "gone"})
    return {"data": data, "bad": bad, "own": own, "since": since, "first": first,
            # its start may still have to be announced, or nobody can tell: the note that says so was lost
            "pending": bool(note and note.get("pending")) or any(m["why"] == "no_note" for m in bad)}


def _out_of_order(data: bytes, seen: List[Tuple[int, int, str]], link: str, sure: bool) -> Optional[int]:
    """Two programs wrote at once, one of them without the lock, or an older version did: does the link
    fit the log as it was just before the lines that came in between? None: it does not. Else: which of
    ``seen`` is the first of those. A line that had the lock can only be overtaken by lines without it.
    A program that is paused while it holds the lock can be overtaken by any number of those: each of them
    says itself that it did not wait, so only the others count for ``LOOK_BACK``."""
    left = LOOK_BACK
    for i in range(len(seen) - 1, -1, -1):
        start, region, theirs = seen[i]
        if sure and theirs == "locked":
            return None
        if not (sure and theirs == "unlocked"):
            left -= 1
            if left < 0:
                return None
        if link == digest(data[region:start]):
            return i
    return None


def _unlinked(line: bytes) -> str:
    """A line after the first linked one that has no link itself: whose is it?"""
    row = _row(line)
    if row is not None:
        return "malformed" if FIELD in row or _when(row) is None else "no_link"
    if not line.strip(b"\0\r\n"):
        return "cut"            # room the disk gave and never filled
    if not line.startswith(b"{"):
        return "malformed"
    if not line.rstrip().endswith(b"}"):
        return "cut"
    # an older version put its entry right behind a cut-off one, on the same line
    starts = [m.start() for m in re.finditer(rb'\{"', line)][1:LOOK_BACK]
    return "cut" if any(_when(_row(line[s:])) is not None for s in starts) else "malformed"


def _sound(row: Dict) -> bool:
    """Every field this module reads back from its own lines is of the kind it wrote."""
    return isinstance(row.get("logs"), dict) if row["event"] == "log_code" else str(row.get("file")) in WORDS


def _code(line: bytes) -> str:
    c = base64.b32encode(hashlib.sha256(b"log-code\0" + line).digest()).decode()
    return "-".join((c[:4], c[4:8], c[8:12]))


def _fits(log: Dict, held: Any) -> bool:
    """Does the log still begin with what it held then?"""
    return (isinstance(held, dict) and type(held.get("size")) is int and 0 <= held["size"] <= len(log["data"])
            and digest(log["data"][:held["size"]]) == held.get("hash"))


def _look() -> Tuple[Dict[str, Dict], List[Dict]]:
    from . import state
    logs = {n: _follow(state.home() / n) for n in WORDS}   # the journal first: the others only grow after it
    own = logs[JOURNAL]["own"]
    for n, log in logs.items():
        miss = next((c for c in own if c["event"] == "log_code" and not _fits(log, c["logs"].get(n))), None)
        if miss:
            log["bad"].append({"line": 0, "at": miss["at"], "event": "", "why": "mark"})
        if n == JOURNAL:
            continue
        # one start, said twice when a crash came in between; a second one is a log that began again
        starts = [c for c in own if c["event"] == "log_started" and c["file"] == n]
        again = len({str(c.get("first") or i) for i, c in enumerate(starts)}) > 1
        other = bool(starts and log["first"] and _hash(starts[0].get("first")) and starts[0]["first"] != log["first"])
        other = other and not any(m["why"] in EDITED for m in log["bad"])   # its first line was edited: said already
        if again or other or (starts and not log["since"]):
            log["bad"].append({"line": 0, "at": starts[-1]["at"], "event": "", "why": "gone"})
        elif log["since"] and not starts and not log["pending"]:
            logs[JOURNAL]["bad"].append({"line": 0, "at": None, "event": "", "why": "gone"})
    return logs, [{**b, "file": n} for n, log in logs.items() for b in log["bad"]]


def check() -> Dict:
    """Are the logs as they were written? Never raises, and never says so when it could not tell."""
    try:
        return _check()
    except Exception as e:  # noqa: BLE001 - a log that breaks the check is not a log that is fine
        return {"state": "failed", "ok": False, "failed": True, "says": f"{FAILED} ({type(e).__name__})", "since": None,
                "mismatches": [], "not_checked": [], "count": 0, "last_code": None, "honest": HONEST}


def _check() -> Dict:
    logs, bad = _look()
    if bad:   # looked at twice before it counts: another program may write between two reads
        time.sleep(0.05)
        logs, bad = _look()
    # the same place once: "newest" becomes "changed" after the next entry
    once = {(m["file"], m["line"], "changed" if m["why"] == "newest" else m["why"]): m for m in reversed(bad)}
    bad = sorted(once.values(), key=lambda m: (not m["line"], m["at"] or 0, m["line"]))   # a named line says more
    edited, unknown = [m for m in bad if m["why"] in EDITED], _runs([m for m in bad if m["why"] in UNKNOWN])
    for m in edited + unknown:
        m["says"] = _words(m)
    since = min((log["since"] for log in logs.values() if log["since"]), default=None)
    more = lambda xs: f" {len(xs) - 1} more in log-check." if len(xs) > 1 else ""   # noqa: E731
    if edited:
        found, says = "edited", f"Activity log changed: {edited[0]['says']}{more(edited)}"
    elif unknown:
        found, says = "not_checked", _not_checked(logs, unknown) + more(unknown)
    elif since:
        found, says = "unchanged", f"Activity log unchanged since {_moment(since, '%d %b %Y')}."
    else:
        found, says = "not_started", "The activity log is watched from its next entry on."
    codes = [c for c in logs[JOURNAL]["own"] if c["event"] == "log_code"]
    codes = [c for c in codes if c.get("by") == "daily_message"] or codes
    return {"state": found, "ok": {"unchanged": True, "edited": False}.get(found), "says": says, "since": since,
            "mismatches": edited[:MAX_LISTED], "not_checked": unknown[:MAX_LISTED], "count": len(edited),
            "last_code": {"at": codes[-1]["at"], "code": codes[-1]["code"]} if codes else None, "honest": HONEST}


def _runs(items: List[Dict]) -> List[Dict]:
    """Lines without a link one after the other are one thing to say: an older version was running."""
    out: List[Dict] = []
    for m in sorted(items, key=lambda m: (m["file"], m["line"])):
        p = out[-1] if out else {}
        if m["why"] == "no_link" and p.get("why") == "no_link" and p["file"] == m["file"] and p["to"] == m["line"] - 1:
            p["to"] = m["line"]
        else:
            out.append({**m, "to": m["line"]})
    return sorted(out, key=lambda m: m["at"] or 0)


def _words(m: Dict) -> str:
    many = m.get("to", m["line"]) > m["line"]
    about = ", ".join(x for x in (m["event"], _moment(m["at"])) if x)
    line = (f"lines {m['line']} to {m['to']} of the {WORDS[m['file']]} (from {_moment(m['at'])})" if many
            else f"line {m['line']} of the {WORDS[m['file']]} ({about})")
    return {**EDITED, **UNKNOWN}[m["why"]].format(line=line, word=WORDS[m["file"]], when=_moment(m["at"]),
                                                  it="them" if many else "it", has="have" if many else "has")


def _not_checked(logs: Dict[str, Dict], unknown: List[Dict]) -> str:
    """Never "edited", and never "unchanged" either. When the newest lines are the ones without a
    link, an older version is probably still running, so it says since when."""
    tail = next((m for m in unknown if m["why"] == "no_link" and m["to"] == len(_split(logs[m["file"]]["data"]))), None)
    m = tail or unknown[0]
    return f"Activity log not checked since {_moment(m['at'])}: {m['says']}" if tail else f"Activity log not fully checked: {m['says']}"


def _moment(ts: Optional[int], how: str = "%d %b %Y %H:%M") -> str:
    return time.strftime(how, time.localtime(ts)).lstrip("0") if ts else "an unknown time"


# ------------------------------------------------------------------ the code outside this computer

def new_code(by: str = "daily_message") -> Dict:
    from . import state
    held = {n: _follow(state.home() / n)["data"] for n in WORDS}
    state.journal("log_code", logs={n: {"size": len(d), "hash": digest(d)} for n, d in held.items()}, by=by)
    c = [c for c in _follow(state.home() / JOURNAL)["own"] if c["event"] == "log_code"][-1]
    return {"at": c["at"], "code": c["code"]}


def find_code(text: str) -> Dict:
    """Do the logs still begin with what they held when this code was made? Rests on the code alone."""
    want = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
    logs, _ = _look()
    hit = next((c for c in logs[JOURNAL]["own"] if c["event"] == "log_code" and c["code"].replace("-", "") == want), None)
    if hit is None:
        return {"ok": False, "says": "No state of this log gives that code. Check the typing. If it is right, the log "
                                     "was rewritten or replaced after that message was sent."}
    bad = [WORDS[n] for n, log in logs.items() if not _fits(log, hit["logs"].get(n))]
    return {"ok": not bad, "at": hit["at"], "code": hit["code"],
            "says": f"The code is from {_moment(hit['at'])}. " + (f"The {' and the '.join(bad)} changed since then." if bad
                    else "Everything written before that is as it was then.")}
