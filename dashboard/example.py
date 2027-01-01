"""The one example strategy that comes with the app (``example_strategy``): a moving average cross on paper, so a new Desk shows what
a strategy on paper looks like while the first ideas are being tried.

It is real: a strategy in the person's own folder, put on paper by the same door as any other and followed on live prices. After the
yes to the first run it is added **once** (``wanted``, then ``add``, by the engine of Auto ideas), only for somebody without a
strategy. When it cannot be put on paper the first run goes on without it, and it is not tried again. It is removed like any other
strategy, and never comes back by itself.

**It is no find.** It is no idea of Auto ideas and in no tally, new ideas do not know it, nothing is learned from it, and neither
``next`` nor the paper step says that it is ready for real money. ``names`` is the one answer to "is this the example". A person who
takes it live anyway made it a strategy of their own, and it is treated as one from then on.
"""
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from . import auto_draft, data, deployments, spec, state

NAME, MARKET, TIMEFRAME, LOOKBACK = "example-ma-cross", "BTCUSDT", "4h", 120    # as its strategy.md, which a test holds this to
FILES = Path(__file__).resolve().parent / "example_strategy"
MARK = "\nexample: true\n"          # in its strategy.md: without this line it is somebody's own
BARS = 400
SAYS = "This is the example that came with the app, not a find and not a recommendation: it is there to watch."


def _folder() -> Path:
    return state.home() / "strategies" / NAME


def names(rows: Optional[List[Dict]] = None) -> Set[str]:
    """The name of the example while it is one, else nothing. ``rows``: the deployments, read already."""
    try:
        if MARK not in (_folder() / "strategy.md").read_text(encoding="utf-8"):
            return set()
    except (OSError, UnicodeDecodeError):
        pass                        # its files are gone: what still runs under the name is it
    try:
        rows = deployments.load() if rows is None else rows
    except Exception:  # noqa: BLE001 - an unreadable file says nothing about it
        rows = []
    live = any(r.get("strategy") == NAME and r.get("mode") == "live" and r.get("approval") != "off" for r in rows)
    return set() if live else {NAME}


def shown(first_active: bool) -> Optional[Dict]:
    """``{"name", "market", "state"}`` while the example runs on paper, from the deployments. None once it was removed, or once a
    strategy of the person's own is on paper and the first run has ended."""
    try:
        rows = deployments.load()
    except Exception:  # noqa: BLE001
        return None
    is_it = names(rows)
    paper = [r for r in rows if r.get("mode") == "paper"]
    mine = next((r for r in paper if r.get("strategy") in is_it), None)
    if not mine or not first_active and any(r.get("strategy") not in is_it for r in paper):
        return None
    return {"name": mine["strategy"], "market": mine["symbol"], "state": "paper"}


def none_yet() -> bool:
    """Whether the person has no strategy at all: only then the example is added."""
    try:
        return not spec.discover() and not deployments.load()
    except Exception:  # noqa: BLE001 - unreadable: nothing is added on a guess
        return False


def wanted(st: Dict) -> bool:
    return (st.get("example") or {}).get("state") == "wanted"


def _source(stop: threading.Event) -> Optional[str]:
    """The price source it runs on: the person's own, else one that is open to all. None when none has the market now."""
    need = max(LOOKBACK, data.MIN_BARS)
    for src in dict.fromkeys([state.load_config()["data"]["source"], "binance", "phoenix", "hyperliquid"]):
        if stop.is_set():
            return None
        if auto_draft.bars_of(src, MARKET, TIMEFRAME, BARS, stop) >= need:
            return src
    return None


def _place(source: str) -> bool:
    """Write its two files into the person's own strategies. False when something has the name already."""
    folder = _folder()
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        folder.mkdir()
    except FileExistsError:
        return False
    md = (FILES / "strategy.md").read_text(encoding="utf-8")
    if source != state.load_config()["data"]["source"]:
        md = md.replace(f"\ntimeframe: {TIMEFRAME}\n", f"\ntimeframe: {TIMEFRAME}\ndata: {source}\n", 1)
    # strategy.md last and in one move: a folder without it is no strategy, so a half-written one is never seen
    for n, text in (("signal.py", (FILES / "signal.py").read_text(encoding="utf-8")), ("strategy.md", md)):
        tmp = folder / (n + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, folder / n)
    return True


def _take_back() -> None:
    for n in ("strategy.md", "strategy.md.tmp", "signal.py", "signal.py.tmp"):
        try:
            (_folder() / n).unlink()
        except OSError:
            pass
    try:
        _folder().rmdir()
    except OSError:
        pass


def add(update: Any, stop: threading.Event) -> bool:
    """Put it on paper, once. ``update``: the one writer of the state of Auto ideas. Prices are read in a child, and no lock is held
    meanwhile. True when it is on paper."""
    def end(word: str) -> bool:
        """Its one try is used up, on record. False when it was no longer wanted."""
        def fn(d: Dict) -> bool:
            if not wanted(d["state"]):
                return False
            d["state"]["example"] = {"state": word}
            return True
        return update(fn)
    try:
        source = _source(stop)
    except Exception:  # noqa: BLE001 - no prices: the first run goes on without it
        source = None
    if stop.is_set():
        return False                # the app ends: tried again when it is back
    # on record before it runs: whatever happens after this, it never comes a second time
    if not end("added" if source else "none") or not source:
        return False
    placed = False
    try:
        placed = _place(source)
        if not placed:
            return False
        deployments.send_to_paper(NAME, MARKET, tags={"source": "auto-ideas"})
        return True
    except Exception as e:  # noqa: BLE001 - a full disk, or a check the person wants before paper: without it then
        if placed:
            _take_back()
        print(f"The example strategy was not put on paper: {auto_draft.plain(e, 160)}", flush=True)
        return False
