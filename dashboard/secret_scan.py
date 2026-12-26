"""One shared judge of whether a single token looks like a secret.

Both the journal review (:mod:`dashboard.review`, which redacts the desk's own logs) and the
dashboard chat (:mod:`dashboard.chat`, which refuses a pasted key from the user and blanks one
in an agent reply) call :func:`looks_like_secret_token`, so the two never drift apart. It
judges one whitespace-free token, not a sentence; the callers tokenize.

It is deliberately porous for ordinary text: a strategy name like ``mass-index-bulge-reversal-4h``
is words joined by hyphens, a URL is a URL, and a short run id is short, so none of them trip
it. It catches a long opaque blob: a hex or base58 id, a ``0x`` address, an ``sk-`` style key
(with the hyphens and underscores real ones carry, such as ``sk-ant-`` and ``sk-proj-``), and a
base64 token. The 25+ mixed-alnum rule catches a 64-character exchange secret even when its only
digits are ``0`` and its only odd letters are ``O``, ``I`` or ``l``, which neither a pure-hex nor
a base58 rule would.
"""
import re

_HEXCHARS = set("0123456789abcdefABCDEF")
_B64 = re.compile(r"[A-Za-z0-9+/=_-]+")
#: an ``sk-`` key, allowing the hyphens and underscores in ``sk-ant-...`` / ``sk-proj-...``
_SK = re.compile(r"sk-[0-9A-Za-z][0-9A-Za-z_-]{17,}")


def _longest_alnum_run(s: str) -> int:
    best = cur = 0
    for c in s:
        if c.isalnum():
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def looks_like_secret_token(token: str) -> bool:
    """True when a single token looks like a key, address, signature or long opaque id."""
    s = token.strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(("http://", "https://")):
        return False                       # a long URL is not a secret
    if len(s) >= 18 and low[:2] == "0x":
        return True                        # 0x address or 32-byte hex key
    if len(s) >= 25 and s.isalnum() and any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
        return True                        # long continuous mixed-alnum blob: hex/base58 id or key
    if len(s) >= 32 and all(c in _HEXCHARS for c in s):
        return True                        # long pure-hex blob
    if _SK.fullmatch(s):
        return True                        # sk- / sk-ant- / sk-proj- style key
    if (len(s) >= 32 and _B64.fullmatch(s) and any(c.isdigit() for c in s)
            and any(c.isalpha() for c in s) and _longest_alnum_run(s) >= 18):
        # a base64 / url-safe base64 token. The long unbroken run tells it apart from a
        # hyphen-separated name, whose runs are short words.
        return True
    return False
