"""Writes that may not stop anything.

On a full disk (or a folder that lost its write right) every write raises. An entry is right to stop
there: without a record nothing is sent. Everything that gets OUT of a trade must go on: the kill
switch, an exit, a reversal's close, the loss floor, reconcile. For those a write that fails is kept
in memory instead:

* ``write`` a small JSON file. ``read`` gives this process the kept content, so a closed position is not
  closed twice and a kill switch that is on stays on. When another program changed the file meanwhile,
  only what was changed here is put on top, and never over what that program closed or opened itself.
* ``line`` an entry of a log. ``lines`` gives the kept ones, so a loss still counts for the limits.
  The log goes first: no file is written while an entry is only here, or a stop of the program in
  between would leave a position that is gone and no word of its close.

``flush`` writes them all, in order, once there is room; the trader calls it on every reconcile round
and before an entry, and an entry waits while something is still only here. ``status`` says what is not
saved, for the page, the alert and the command. What is only in memory is lost if the program ends
before there is room. Positions are asked for at the venue again at the next start, as after any crash;
a kill switch or a stop of new trades set meanwhile has to be set again.

``room`` is asked before an entry is sent: whether the record of the new position would fit.
"""
import copy
import errno
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

lock = threading.RLock()   # taken before a log's own locks (logchain.py), by everyone who holds both
_files: Dict[str, Dict] = {}                          # path -> {"data", "was", "stamp"}
_lines: Dict[str, List[Tuple[Dict, Callable]]] = {}   # path -> [(entry, how it is appended)]
_since: Dict[str, Any] = {}
#: Not written while a log line is only in memory: a trade taken off the positions before its "closed"
#: line is saved would be forgotten with its loss. A switch (kill, stop new trades, the floor) never waits.
LOG_FIRST = frozenset({"positions.json"})


def _stamp(p: Path):
    try:
        st = p.stat()
        return st.st_mtime_ns, st.st_size, st.st_ino
    except OSError:
        return None


def _on_disk(p: Path) -> Any:
    """The file's content, or None when it is missing or cannot be read: that is no sign that another
    program took anything out of it."""
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _failed(e: OSError) -> None:
    if not _since:
        _since.update(at=int(time.time()), error=e.strerror or type(e).__name__)
        say(f"could not save to disk ({_since['error']}): kept in memory. Exits go on, no new trades open.")


def say(text: str) -> None:
    """A line on the error output, which may be a file on the same full disk."""
    try:
        print(text, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass


def write(p: Path, data: Any, store: Callable[[Path, Any], None], hold: bool = False) -> bool:
    """``store(p, data)``, or keep ``data`` here when the disk refuses it (or with ``hold``, until the
    next ``flush``). Never raises OSError."""
    with lock:
        try:
            if hold or p.name in LOG_FIRST and not all([_flush_lines(Path(x)) for x in list(_lines)]):
                raise OSError(errno.ENOSPC, _since.get("error") or os.strerror(errno.ENOSPC))
            store(p, data)
            _files.pop(str(p), None)
            return True
        except OSError as e:
            _files[str(p)] = {"data": copy.deepcopy(data), "was": _on_disk(p), "stamp": _stamp(p), "store": store}
            _failed(e)
            return False


def stored(p: Path) -> None:
    """The file was written as a whole by a normal write: nothing older is kept beside it."""
    if _files:
        with lock:
            _files.pop(str(p), None)


def has(p: Path) -> bool:
    return bool(_files) and str(p) in _files


def read(p: Path) -> Any:
    """The content as this process last meant it, with what another program changed since."""
    with lock:
        k = _files.get(str(p))
        if k is None:
            return _on_disk(p) or {}
        data = copy.deepcopy(k["data"])
        if _stamp(p) == k["stamp"] or not isinstance(data, dict):
            return data
        now, was = _on_disk(p), k["was"] if isinstance(k["was"], dict) else {}
        if not isinstance(now, dict):
            return data
        if isinstance(data.get("at"), (int, float)) and isinstance(now.get("at"), (int, float)):
            if now["at"] == data["at"]:   # both in one second: a switch that is on wins
                return now if now.get("on") else data
            return now if now["at"] > data["at"] else data
        out = {}
        for n in {**now, **data}:
            mine = data.get(n)
            if n in now and (mine == was.get(n) or _which(now[n]) != _which(was.get(n, mine))):
                mine = now[n]   # not changed here, or another position than the one changed here
            elif n in was and n not in now:
                mine = None     # closed by the other program
            if mine is not None:
                out[n] = mine
        return out


def _which(position: Any) -> Any:
    """Which position a record is of (as ``Trader._same_position``)."""
    return (position.get("order_id"), position.get("opened_at")) if isinstance(position, dict) else None


def end_of(f) -> Tuple[int, bytes]:
    """The size of an open log, and the newline it needs first when its last line was cut off. On Linux
    a line that another program is writing right now can be seen half: it gets a moment to be whole, so
    it is not taken for one that a crash cut off."""
    for wait in (0.001, 0.002, 0.005, 0.012, 0.03, 0):
        size = f.seek(0, os.SEEK_END)
        if not size or (f.seek(size - 1), f.read(1))[1] == b"\n":
            return size, b""
        time.sleep(wait)
    return size, b"\n"


def whole(f, data: bytes) -> None:
    """Write ``data`` at the end of a log opened ``a+b`` without a buffer: all of it or nothing. A full
    disk can take a part of a line; the part is cut off again and the write counts as failed."""
    size = f.seek(0, os.SEEK_END)   # it is appended anyway; a system limit is counted from here
    n = f.write(data)
    if n != len(data):
        if f.seek(0, os.SEEK_END) == size + n:   # nobody wrote after it
            f.truncate(size)
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))


def append(p: Path, entry: Dict) -> None:
    """One line at the end of a log. One write call on a file opened for appending, so entries from
    two processes never interleave; and if the last entry was cut off (a crash mid-write), a new
    line is started first, so this one is never glued onto the torn one."""
    with open(p, "a+b", buffering=0) as f:
        whole(f, end_of(f)[1] + (json.dumps(entry, sort_keys=True, default=str) + "\n").encode())


def line(p: Path, entry: Dict, append: Callable[[Path, Dict], None] = append) -> bool:
    """``append(p, entry)`` after any earlier ones, or keep it here. Never raises."""
    try:
        json.dumps(entry, sort_keys=True, default=str)
    except Exception as e:  # noqa: BLE001 - it could never be written, and would hold up all after it
        say(f"an entry of {p.name} cannot be written and is left out ({type(e).__name__})")
        return False
    with lock:
        rows = _lines.setdefault(str(p), [])
        rows.append((entry, append))
        return _flush_lines(p)


def _flush_lines(p: Path) -> bool:
    rows = _lines.get(str(p)) or []
    while rows:
        try:
            rows[0][1](p, rows[0][0])
        except OSError as e:
            _failed(e)
            return False
        except Exception as e:  # noqa: BLE001 - see ``line``
            say(f"an entry of {p.name} cannot be written and is left out ({type(e).__name__})")
        rows.pop(0)
    _lines.pop(str(p), None)
    return True


def lines(p: Path) -> List[Dict]:
    """The entries of a log that are only here, oldest first, as they would read back."""
    if not _lines:
        return []
    with lock:
        return [json.loads(json.dumps(e, default=str)) for e, _ in _lines.get(str(p)) or []]


def room(p: Path, spare: int = 8192) -> bool:
    """Whether ``p`` could be saved again with ``spare`` bytes more, tried on a file beside it."""
    probe = p.with_suffix(".room")
    try:
        probe.write_bytes(b" " * ((p.stat().st_size if p.exists() else 0) + spare))
        return True
    except OSError:
        return False
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


def flush() -> bool:
    """Write everything that is only here. True when nothing is left."""
    if not _since:
        return True
    with lock:
        for path in list(_files):
            write(Path(path), read(Path(path)), _files[path]["store"])
        if not all([_flush_lines(Path(x)) for x in list(_lines)]) or _files:
            return False
        _since.clear()
        say("the disk takes writes again: everything kept in memory is saved.")
        return True


def status() -> Optional[Dict]:
    with lock:
        if not _since:
            return None
        n = sum(len(v) for v in _lines.values())
        files = sorted({Path(x).name for x in [*_files, *_lines]})
        return {"since": _since["at"], "error": _since["error"], "files": files, "entries": n,
                "says": f"The disk takes no writes ({_since['error']}). Exits, stops and the kill switch go on. No new "
                        f"trade opens. What changed since is only in memory: free some space before you stop the app."}


def forget() -> None:
    with lock:
        _files.clear()
        _lines.clear()
        _since.clear()


class Guarded:
    """An output stream that never raises because its file cannot be written: a loop that reports a
    problem on it must not end over the report."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        try:
            return self._stream.write(text)
        except (OSError, ValueError):
            return len(text)

    def flush(self):
        try:
            self._stream.flush()
        except (OSError, ValueError):
            pass

    def __getattr__(self, name):
        return getattr(self._stream, name)
