"""The other side of ``locked_code.py``: runs one strategy's code in a locked process of its own.

Started as a plain file with ``python -I -S`` inside the system's sandbox. It imports nothing of the app,
holds no keys and is given the strategy's code as bytes. Everything here may be turned against the parent
by the strategy it runs, so the parent trusts no answer: it checks the size, the shape and every value again.

One message is a 4 byte length and a body. In: ``marshal`` (or ``pickle``), written by the parent.
Out: JSON, never anything that could run code in the parent.
"""
import importlib.abc
import importlib.util
import json
import marshal
import os
import sys
import threading
import time
import types

ACTIONS = ("long", "short", "flat", "hold")
CPU_S = 1800   # one that outlives its parent ends by itself; the parent simply starts a fresh one


def recv(fd):
    def exactly(n):
        out = b""
        while len(out) < n:
            b = os.read(fd, min(n - len(out), 1 << 20))
            if not b:
                os._exit(0)   # the parent is gone
            out += b
        return out
    body = exactly(int.from_bytes(exactly(4), "big"))
    if body[:1] == b"p":
        import pickle
        return pickle.loads(body[1:])
    return marshal.loads(body[1:])


def send(fd, obj):
    body = json.dumps(obj).encode()
    data = len(body).to_bytes(4, "big") + body
    while data:
        data = data[os.write(fd, data):]


def end_with(parent):
    """A strategy that loops for ever does not notice that the app ended: this does."""
    def look():
        while os.getppid() == parent:
            time.sleep(1)
        os._exit(0)
    threading.Thread(target=look, daemon=True).start()


def limit(memory):
    """What the system can hold a process to, set for good before any strategy code runs."""
    try:
        import resource
    except ImportError:
        return
    for name, value in (("RLIMIT_CORE", 0), ("RLIMIT_CPU", CPU_S), ("RLIMIT_FSIZE", 0), ("RLIMIT_NPROC", 0), ("RLIMIT_AS", memory)):
        try:
            resource.setrlimit(getattr(resource, name), (value, value))
        except (AttributeError, ValueError, OSError):
            pass


class Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """The strategy's own helper files (from memory) and the two toolkit modules it may use."""

    def __init__(self, folder, helpers, app):
        self.folder, self.helpers, self.app = folder, helpers, app

    def find_spec(self, name, path=None, target=None):
        if name in self.helpers:
            return importlib.util.spec_from_loader(name, self, origin=os.path.join(self.folder, name + ".py"))
        if name in self.app:
            return importlib.util.spec_from_file_location(
                name, self.app[name], submodule_search_locations=[] if name == "dashboard" else None)
        if name.split(".")[0] == "dashboard":
            raise ImportError(f"{name} is not available to a strategy")
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        path = module.__spec__.origin
        module.__file__ = path
        exec(compile(self.helpers[module.__name__], path, "exec"), module.__dict__)


def load(init):
    sys.path += init["site"]
    stdlib = set(getattr(sys, "stdlib_module_names", ())) | set(sys.builtin_module_names) | {"dashboard", "yaml"}
    helpers = {n[:-3]: src for n, src in init["files"].items() if n != "signal.py" and n[:-3] not in stdlib}
    sys.meta_path.insert(0, Finder(init["folder"], helpers, init["app"]))
    path = os.path.join(init["folder"], "signal.py")
    module = types.ModuleType(init["module"])
    module.__file__ = path
    # as text: a coding line must not make it other code than the person was shown
    exec(compile(init["files"]["signal.py"].decode("utf-8-sig"), path, "exec"), module.__dict__)
    fn = getattr(module, init["fn"], None)
    if not callable(fn):
        raise TypeError(f"signal.py must define {init['fn']}")
    return fn


def number(v):
    return None if v is None else float(v)


def signal(sig):
    """The four fields of a signal, as ``spec.normalize_signal`` reads them (the parent does so again)."""
    if not isinstance(sig, dict):
        raise TypeError(f"generate() must return a dict, got {type(sig).__name__}")
    action = str(sig.get("action", "")).lower()
    if action not in ACTIONS:
        raise ValueError(f"signal action must be one of {ACTIONS}, got {sig.get('action')!r:.60}")
    return {"action": action, "stop": number(sig.get("stop")), "target": number(sig.get("target")),
            "reason": str(sig.get("reason", ""))}


def weights(w):
    if not isinstance(w, dict):
        raise TypeError(f"generate_universe() must return a dict of symbol -> weight, got {type(w).__name__}")
    out = []
    for k, v in w.items():
        try:
            out.append([str(k), float(v)])
        except (TypeError, ValueError):
            raise ValueError(f"weight for {k!s:.40} must be a number, got {v!r:.60}") from None
    return out


def probe(ask):
    """The parent's own test of the walls: try what a hostile strategy would. True = it got through."""
    import socket

    def tried(fn):
        try:
            fn()
            return True
        except Exception:  # noqa: BLE001 - whatever stopped it, it was stopped
            return False

    def network():
        with socket.create_connection(("127.0.0.1", ask["port"]), 2):
            pass

    def read():
        with open(ask["file"]) as f:
            if ask["word"] not in f.read():
                raise OSError
    return {"read_files": tried(read), "write_files": tried(lambda: open(ask["file"] + ".w", "w").close()),
            "network": tried(network), "start_programs": tried(lambda: os.waitpid(os.posix_spawn(
                ask["program"], [ask["program"]], {}), 0)),
            "signal_app": tried(lambda: os.kill(ask["pid"], 0))}


def main():
    rfd, wfd = os.dup(0), os.dup(1)
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):   # a print in a strategy goes nowhere, never into an answer
        os.dup2(null, fd)
    send(wfd, {"ready": list(sys.version_info[:3])})
    end_with(os.getppid())
    init = recv(rfd)
    limit(init["memory"])
    if "probe" in init:
        send(wfd, {"probe": probe(init["probe"])})
        return
    try:
        fn = load(init)
        send(wfd, {"loaded": True})
    except BaseException as e:  # noqa: BLE001 - told to the parent, which decides
        send(wfd, {"error": f"{type(e).__name__}: {e}"[:500]})
        return
    while True:
        seq, candles, params, side = recv(rfd)
        out = {"seq": seq}
        try:
            got = fn(candles, params, side)
            out["ok"] = signal(got) if init["fn"] == "generate" else weights(got)
        except Exception as e:  # noqa: BLE001 - the strategy's own mistake, as it would raise in the app
            out["error"] = f"{type(e).__name__}: {e}"[:500]
        send(wfd, out)


if __name__ == "__main__":
    main()
