"""One shared judge of whether a single token looks like a secret.

Both the journal review (:mod:`dashboard.review`, which redacts the desk's own logs) and the
dashboard chat (:mod:`dashboard.chat`, which refuses a pasted key from the user and blanks one
in an agent reply) call :func:`looks_like_secret_token`, so the two never drift apart. It
judges one whitespace-free token, not a sentence. :func:`scrub_secrets` and
:func:`looks_like_secret` below tokenize a text for it (whole run, middle pieces, smallest
pieces) and add the structured shapes (PEM blocks, JWTs, known key prefixes). They live here,
with no imports of the app, so the chat, the page, the alerts, the journal and a shared report
all hide with one judge, and a reader that must never load the chat can still use it.

It is deliberately porous for ordinary text: a strategy name like ``mass-index-bulge-reversal-4h``
is words joined by hyphens, a URL is a URL, and a short run id is short, so none of them trip
it. It catches a long opaque blob: a hex or base58 id, a ``0x`` address, an ``sk-`` style key
(with the hyphens and underscores real ones carry, such as ``sk-ant-`` and ``sk-proj-``), and a
base64 token. The 25+ mixed-alnum rule catches a 64-character exchange secret even when its only
digits are ``0`` and its only odd letters are ``O``, ``I`` or ``l``, which neither a pure-hex nor
a base58 rule would.
"""
import re
from typing import List

_HEXCHARS = set("0123456789abcdefABCDEF")
_B64 = re.compile(r"[A-Za-z0-9+/=_-]+")
#: an ``sk-`` key, allowing the hyphens and underscores in ``sk-ant-...`` / ``sk-proj-...``
_SK = re.compile(r"sk-[0-9A-Za-z][0-9A-Za-z_-]{17,}")
#: This app's own client order ids (adapters/orders.py): "ota" and hex, or 0x, "ota" in hex
#: (6f7461) and hex. An order id is something a person needs to read, never a secret.
_OWN_ORDER_ID = re.compile(r"ota-?[0-9a-f]{18,29}|0x6f7461[0-9a-f]{26}")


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
    if _OWN_ORDER_ID.fullmatch(s):
        return False                       # one of this app's own order ids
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


class KeyRefused(ValueError):
    """A message that looks like a secret. Its text never contains the secret."""


REFUSAL = ("That looks like a key, secret or seed phrase, so it was not saved or sent. Keys go "
           "only in the dashboard's connect form, never in the chat. If a real key was shown "
           "here, treat it as exposed and replace it at the venue.")

#: Patterns that are a secret wherever they appear, with no label needed.
_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                       # AWS access key id
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),                 # Google API key
    re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),           # Slack token
    re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}\b"),             # GitHub token
    re.compile(r"\bsk-[0-9A-Za-z][0-9A-Za-z_-]{18,}\b"),       # sk- / sk-ant- / sk-proj- key
    re.compile(r"\bsk_live_[0-9A-Za-z]{16,}\b"),               # Stripe live key
    re.compile(r"\[(?:\s*\d{1,3}\s*,){47,}\s*\d{1,3}\s*\]"),   # Solana keypair byte array
    re.compile(r"\b0x[0-9a-fA-F]{64}\b"),                      # 32-byte hex (eth private key)
    re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64,}(?![0-9a-fA-F])"),  # bare long hex blob
    re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{44,88}(?![1-9A-HJ-NP-Za-km-z])"),  # base58 key
    # JWT: header.payload.signature, each base64url; the header always starts {" (eyJ). The
    # signature may be short or empty (an unsigned "alg": "none" token is still a credential).
    re.compile(r"\beyJ[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]*"),
)
_SEED_LABEL = re.compile(r"(?i)\b(mnemonic|seed[ _-]?phrase|recovery[ _-]?phrase|seed words)\b")
_WORDS = re.compile(r"[A-Za-z']+")
#: strip surrounding quotes, brackets and punctuation so "(sk-abc...)," is judged as the token
_EDGES = " \t\r\n\"'`.,;:!?()[]{}<>"
#: one short lowercase word, optionally with a "1." or "1)" ordinal, a whole line on its own
_SEED_LINE = re.compile(r"(?:\d{1,2}[.)]?\s+)?[a-z]{3,8}$")
_SEED_WORD = re.compile(r"[a-z]{3,8}$")
#: everyday words. A run of short lowercase words that holds two or more of these reads as a
#: sentence, not a recovery phrase, so it is never refused.
_COMMON = frozenset((
    "the and for you your this that with from have will are was can get set run out not but use "
    "using please then them they what when then test again show does did how why all any per one "
    "two day daily week gold cost costs data more less new add buy sell long short stop loss gain "
    "win rate trade trades strategy signal market price make made keep take give try want need over "
    "under into just like also about into here there back down now today ready done each same").split())


def _is_seed_phrase(text: str) -> bool:
    """A recovery phrase, only on real evidence: a seed label by a dozen or more words, a list
    with one (optionally numbered) short word per line, or an inline run of 12/15/18/21/24 short
    lowercase words that holds almost no everyday words. A normal sentence has everyday words and
    is not refused."""
    if _SEED_LABEL.search(text) and len(_WORDS.findall(text)) >= 11:
        return True
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if 12 <= len(lines) <= 24 and all(_SEED_LINE.fullmatch(ln) for ln in lines):
        return True
    toks = text.split()
    if len(toks) in (12, 15, 18, 21, 24) and all(_SEED_WORD.fullmatch(t) for t in toks):
        if sum(1 for t in toks if t in _COMMON) < 2:   # too few everyday words to be a sentence
            return True
    return False


#: A private-key block spans from BEGIN to END (or to the end of the text when END is missing),
#: so the whole key body is blanked, not just its first line.
_PEM_BLOCK = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)")
#: structured secrets whose exact span is blanked. Same shapes as _SECRET_PATTERNS, but the PEM
#: header is replaced by the whole block.
_SPAN_PATTERNS = (_PEM_BLOCK,) + tuple(p for p in _SECRET_PATTERNS if "PRIVATE KEY" not in p.pattern)
#: one opaque run, so a secret is found even glued to punctuation: key=SECRET, "apiKey":"SECRET",
#: a URL's ?token=SECRET&x=1, a path /keys/SECRET/status, user:SECRET@host, "... is SECRET.".
#: The run takes the separators . / = : & ? , in, and the judge reads the whole run and then
#: every piece between them (``_PIECE``), so whatever the run joins, each part is still judged
#: on its own. A JWT, whose parts are joined by dots, also has its own pattern above.
_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9+/=_\-.:&?,]{6,}")
#: one piece of a run, split on . / = : & ? , and keeping any trailing "=" padding with it (so
#: base64's "==" is not lost). A whole base64 run with "/" or "+" in it is judged as a run first.
_PIECE = re.compile(r"[A-Za-z0-9+_\-]+=*")
#: a middle piece: split on . : & ? , only, keeping "/", "+" and "=" in (the base64 alphabet, and
#: exactly the run this judge used before . : & ? , joined runs, so nothing hidden then is shown now)
_MID_PIECE = re.compile(r"[A-Za-z0-9+/=_\-]+")


# ---------------------------------------------------------------- exact values held in memory

#: The exact credential values this process already holds for a call (an adapter built from a
#: connection's keys, a connect test, a stored secret read for a send), with their JSON-escaped,
#: URL-encoded and base64 forms. A heuristic cannot tell a 20-character key or a UUID-shaped key
#: from an order id, but an exact value needs no guess. In memory only: never written, logged,
#: hashed to disk or sent, and never loaded just to fill this.
_EXACT: set = set()
_EXACT_VERSION = [0]
#: Shorter values are not remembered: a short password could match ordinary text.
EXACT_MIN = 8


def _forms(v: str) -> List[str]:
    import base64
    import json as _json
    import urllib.parse
    raw = v.encode("utf-8", "surrogatepass")
    out = {v, _json.dumps(v)[1:-1], urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v)}
    for enc in (base64.b64encode(raw).decode(), base64.urlsafe_b64encode(raw).decode()):
        out.update({enc, enc.rstrip("=")})
    return [f for f in out if len(f) >= EXACT_MIN]


def remember_exact(values) -> None:
    """Remember the exact credential values this process holds, for hiding only."""
    added = False
    for v in (values or ()):
        if isinstance(v, str) and len(v.strip()) >= EXACT_MIN:
            for f in _forms(v.strip()):
                if f not in _EXACT:
                    _EXACT.add(f)
                    added = True
    if added:
        _EXACT_VERSION[0] += 1


def exact_version() -> int:
    """Changes whenever a new exact value is remembered, so a cache of hidden text is renewed."""
    return _EXACT_VERSION[0]


def _exact_spans(text: str) -> List[List[int]]:
    spans = []
    for f in sorted(_EXACT, key=len, reverse=True):
        i = text.find(f)
        while i >= 0:
            spans.append([i, i + len(f)])
            i = text.find(f, i + 1)
    return spans


#: A value straight after a key-like label is hidden whatever its shape: api_key=X, "apiKey":"X",
#: secret: X, token=X, passphrase=X, Authorization: Bearer X, Bearer X.
_LABELLED = re.compile(
    r"""(?ix)(?:\b|(?<=_))(?:api[\s_-]?key|api[\s_-]?secret|secret[\s_-]?key|secret|access[\s_-]?token|token|passphrase|
        password|private[\s_-]?key|x-api-key|authorization)\b\\?["']?\s*[:=]\s*
        (?:\\?"(?P<dq>(?:[^"\\]|\\[^"])*)\\?"           # "value", also inside escaped JSON
          |'(?P<sq>[^']*)'                                     # 'value'
          |(?:bearer\s+|basic\s+)?(?P<v>[^\s"'&,;)}\]\\]+))  # value""")
_BEARER = re.compile(r"(?i)\b(?:bearer|basic)\s+(?P<v>[A-Za-z0-9._~+/=-]{8,})")

#: Encoded separators a run can be broken by, decoded on a copy so the judge sees the run whole.
_ENCODED = (("\\u002f", "/"), ("\\u002b", "+"), ("\\u003d", "="), ("\\/", "/"),
            ("%2f", "/"), ("%2b", "+"), ("%3d", "="))


def _decoded(text: str):
    """``text`` with encoded separators decoded, and for every decoded character the span of the
    text it came from. None when nothing was encoded."""
    low = text.lower()
    out, src, i, hit = [], [], 0, False
    while i < len(text):
        for enc, ch in _ENCODED:
            if low.startswith(enc, i):
                out.append(ch)
                src.append((i, i + len(enc)))
                i += len(enc)
                hit = True
                break
        else:
            out.append(text[i])
            src.append((i, i + 1))
            i += 1
    return ("".join(out), src) if hit else None


def _secret_spans(text: str) -> List[List[int]]:
    """Every (start, end) span of ``text`` that looks like a key, address, signature or block, or
    is an exact credential value held in memory, or follows a key-like label, merged. Encoded
    separators (\\/, \\u002f, %2F, %2B, %3D) are read through on a decoded copy and the spans
    mapped back. Used for both refusing a user message and blanking an agent reply."""
    spans = _shape_spans(text) + _exact_spans(text)
    dec = _decoded(text)
    if dec is not None:
        d, src = dec
        for a, b in _shape_spans(d) + _exact_spans(d):
            spans.append([src[a][0], src[b - 1][1]])
    return _merge(spans)


def _merge(spans: List[List[int]]) -> List[List[int]]:
    if not spans:
        return []
    spans = sorted(spans)
    merged = [list(spans[0])]
    for a, b in spans[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def _shape_spans(text: str) -> List[List[int]]:
    """The spans the shapes alone find (patterns, labels and the three-level run judge)."""
    spans: List[List[int]] = []
    for m in _LABELLED.finditer(text):
        g = next(k for k in ("dq", "sq", "v") if m.group(k) is not None)
        if m.end(g) > m.start(g):
            spans.append([m.start(g), m.end(g)])
    for m in _BEARER.finditer(text):
        spans.append([m.start("v"), m.end("v")])
    for pat in _SPAN_PATTERNS:
        for m in pat.finditer(text):
            spans.append([m.start(), m.end()])
    for m in _RUN.finditer(text):
        run, base = m.group(), m.start()
        # three levels, and any span flagged at any level is hidden (overlaps merge below):
        # 1. the whole run (a bare base64 with its "==", a 0x key);
        # 2. pieces that keep "/", "+" and "=" (a base64 secret after "secret:" or "?secret=", or
        #    before a comma or a full stop, is whole here although the run is not);
        # 3. the smallest pieces, split on . / = : & ? , (a key inside a URL path or a query).
        if looks_like_secret_token(run):
            spans.append([base, base + len(run)])
        for pat in (_MID_PIECE, _PIECE):
            for pm in pat.finditer(run):
                piece = pm.group()
                if piece != run and looks_like_secret_token(piece):
                    off = base + pm.start()
                    spans.append([off, off + len(piece)])
    return spans


def looks_like_secret(text: str) -> bool:
    """True when the message plausibly carries an API key, private key or seed phrase. Written
    to let ordinary text through -- strategy names, run ids, URLs, symbols, numbers, plain
    sentences -- while catching a pasted key or recovery phrase."""
    if not text:
        return False
    return _is_seed_phrase(text) or bool(_secret_spans(text))


#: what a blanked secret becomes inside an agent reply
HIDDEN = "[hidden]"


def scrub_secrets(text: str) -> str:
    """Blank any key-like span or structured secret (and a recovery phrase) in an agent reply,
    keeping the rest and the text's own form (line breaks and indentation), so a real answer that
    quotes a long id is never thrown away. User messages are refused, not scrubbed."""
    if _is_seed_phrase(text):
        return HIDDEN
    spans = _secret_spans(text)
    for a, b in sorted(spans, reverse=True):   # right to left so earlier offsets stay valid
        text = text[:a] + HIDDEN + text[b:]
    return text


