"""A stand-in for the person's agent program: writes what a test put beside it, never asks an AI.

``install(folder)`` puts an executable ``claude`` there. It keeps each call (its options, environment,
folder and prompt) in ``calls.jsonl`` and answers with ``answer-1.json``, ``answer-2.json`` ... or the
last one there is. ``mode.json`` changes how it behaves: ``signed_out`` is what ``claude auth status`` says."""
import json
import stat
import sys

PROGRAM = r'''#!@PY@
import json, os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
mode = json.load(open(here + "/mode.json"))
if sys.argv[1:3] == ["auth", "status"]:       # is it signed in: no question, so it is no call either
    open(here + "/asked-status", "a").write("x")
    if "--help" in sys.argv:
        print("Usage: claude [options] [prompt]" if mode.get("old") else "Usage: claude auth status [options]")
    else:
        print(json.dumps({"loggedIn": not mode.get("signed_out")}))
    sys.exit(0)
prompt = sys.stdin.read()
with open(here + "/calls.jsonl", "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd(), "files": os.listdir("."),
                        "prompt": prompt, "pid": os.getpid(), "pgid": os.getpgrp(), "nice": os.nice(0)}) + "\n")
n = sum(1 for _ in open(here + "/calls.jsonl"))
def say(**d):
    print(json.dumps(d), flush=True)
if mode.get("child"):
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    open(here + "/child.pid", "w").write(str(p.pid))
if mode.get("no_init") is None:
    say(type="system", subtype="init", tools=mode.get("tools", []), mcp_servers=mode.get("mcp", []), model="asked-model")
if mode.get("hang"):
    time.sleep(600)
if mode.get("flood"):
    while True:
        say(type="system", subtype="x", x="y" * 100000)
if mode.get("raw"):
    print(mode["raw"], flush=True)
if mode.get("tool_use"):
    say(type="assistant", message={"model": "real-model-1", "content": [{"type": "tool_use", "name": "Bash", "input": {}}]})
if mode.get("error"):
    say(type="assistant", error=mode["error"], message={"model": "<synthetic>", "content": [{"type": "text", "text": "x"}]})
    say(type="result", subtype="success", is_error=True, result=mode.get("text", "x"))
    sys.exit(1)
if mode.get("stderr"):
    sys.stderr.write(mode["stderr"]); sys.exit(1)
f = here + "/answer-%d.json" % n
while not os.path.exists(f):
    n -= 1
    f = here + "/answer-%d.json" % n
text = open(f).read()
say(type="assistant", message={"model": "real-model-1", "content": [{"type": "text", "text": text}]})
say(type="result", subtype="success", is_error=False, result=text, usage={"input_tokens": 900, "output_tokens": 700})
'''


class FakeAgent:
    def __init__(self, folder):
        self.folder = folder
        folder.mkdir(exist_ok=True)
        p = folder / "claude"
        p.write_text(PROGRAM.replace("@PY@", sys.executable))
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        self.mode()

    def mode(self, **m):
        (self.folder / "mode.json").write_text(json.dumps(m))

    def answer(self, *answers):
        for old in self.folder.glob("answer-*.json"):
            old.unlink()
        for i, a in enumerate(answers, 1):
            (self.folder / f"answer-{i}.json").write_text(a if isinstance(a, str) else json.dumps(a))

    def calls(self):
        p = self.folder / "calls.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
