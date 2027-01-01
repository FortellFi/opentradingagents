"""Guard: no escaped middle dot (\\u00b7 / \\xb7) in the shipped JS.

A middle-dot separator written as a unicode escape renders as the real character on the page but a
plain character search for " · " slips right past it (that is how a top-strip " · " survived a first
sweep). This test scans every dashboard module for the escape forms so a reintroduced one fails
loudly. The visible-character form is held by the render test (test_desk_v3_render) and the server
sentences by test_no_middle_dot_server."""
import pathlib
import re

STATIC = pathlib.Path(__file__).resolve().parents[1] / "dashboard" / "static"
ESCAPES = re.compile(r"\\u00b7|\\x[bB]7|\\u\{0*[bB]7\}")


def test_no_escaped_middle_dot_in_shipped_js():
    bad = []
    for f in sorted(STATIC.glob("*.js")):
        src = f.read_text()
        for m in ESCAPES.finditer(src):
            line = src.count("\n", 0, m.start()) + 1
            bad.append(f"{f.name}:{line}  {src[max(0, m.start() - 30):m.start() + 12]!r}")
    assert not bad, ("escaped middle dot in shipped JS; join parts with a comma, a full stop or "
                     "PART_SEP instead:\n  " + "\n  ".join(bad))
