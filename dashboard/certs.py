"""One place that says, in plain words, why a secure connection was refused on this computer.

Before anything is sent over https, Python checks the certificate of the site that answered. When
that check fails, the venue or price source is mostly fine: the date on this computer is wrong, its
own certificates are missing or old, or a VPN, an antivirus or an office network reads the traffic.
The text Python gives ("CERTIFICATE_VERIFY_FAILED ... _ssl.c:1032") says none of that.

This module only words an error for a person. It never changes the exception, so what decides about
an order (``adapters/orders.ambiguous``, ``entry_retry.classify``) sees exactly what it saw before,
and the trade journal keeps the technical text. It offers no way around the check: an exchange key
must never go to a site that could not prove who it is.
"""
import re
import ssl
import sys
from typing import Any, Dict, Iterable, List, Optional

#: What an order came to is never reworded, whatever caused it: "it may be live, with no stop" stands.
OUTCOMES = ("UnknownOrderError", "ProtectionError", "NoFillError")

#: OpenSSL's verify codes, in the groups a person can act on.
CODES = {10: "expired", 9: "early", 62: "name", 63: "name", 64: "name",
         2: "issuer", 18: "issuer", 19: "issuer", 20: "issuer", 21: "issuer"}
#: The same from the text, for an error that carries no code.
TEXTS = (("has expired", "expired"), ("not yet valid", "early"), ("mismatch", "name"), ("doesn't match", "name"),
         ("issuer", "issuer"), ("self-signed", "issuer"), ("self signed", "issuer"),
         ("unable to verify the first", "issuer"))

SHORT = {
    "expired": "this computer reads the site's security certificate as expired",
    "early": "this computer reads the site's security certificate as not valid yet",
    "issuer": "this computer cannot confirm who issued the site's security certificate",
    "name": "the site that answered has a security certificate for another name",
    "other": "this computer could not verify the site's security certificate",
}
_DATE = ("Most likely the date on this computer is wrong, or its own security certificates are old.",
         "Set the date and time to automatic, update the system and Python, then try again.")
#: For each kind: the likely cause, and what to do.
LIKELY = {
    "expired": _DATE,
    "early": _DATE,
    "issuer": ("Most likely the certificates on this computer are missing or old, or a VPN, an antivirus or an office "
               "network is reading the connection.",
               "Update the system and Python, or use another network without the VPN, then try again."),
    "name": ("Most likely the connection reached another server.",
             "Check the network: sign in to the Wi-Fi if it asks, or use another network without the VPN, then try "
             "again."),
    "other": ("Most likely the date or the certificates on this computer are wrong or old, or something on the "
              "network is reading the connection.",
              "Set the date and time to automatic, update the system and Python, then try again."),
}
TELL = ("Open the site in a browser on another device to be sure: if it warns there too, the site's own certificate "
        "is the problem and only the site can fix it.")
#: True whenever this check fails: it is part of opening the connection, before the first request on it.
NOT_SENT = "Nothing was sent on this connection: the certificate is checked first."
KEY_NOT_SENT = "Your key was not sent on this connection: the certificate is checked first."


def _outcome(x: BaseException) -> bool:
    """Whether ``x`` says what an order came to. The adapters are asked only when they are loaded: without
    them no such error exists, and paper, the reviews and Auto ideas use this module and never load them."""
    mod = sys.modules.get(f"{__package__}.adapters")
    return isinstance(x, tuple(c for c in (getattr(mod, n, None) for n in OUTCOMES) if c is not None))


def _redact(text: str, hide: Iterable[str]) -> str:
    """``secrets.redact``. The key store is loaded only by a caller that has key values to hide."""
    hide = list(hide)
    if not hide:
        return text
    from . import secrets
    return secrets.redact(text, hide)


def _next(e: BaseException) -> List[BaseException]:
    """What ``e`` was raised from. An adapter's ``raise ... from None`` still keeps its cause in
    ``__context__``; ``requests`` (CCXT) wraps the real error in ``args`` and ``reason``."""
    said = getattr(e, "__dict__", {})   # not getattr: an old HTTPError raises KeyError for unknown names
    inner = [e.__cause__ or e.__context__, said.get("reason"), *e.args]
    return [x for x in inner if isinstance(x, BaseException)]


def _chain(e: BaseException) -> List[BaseException]:
    """From ``e`` down to the certificate error behind it, or empty when there is none."""
    paths, seen = [[e]], set()
    while paths and len(seen) < 60:
        path = paths.pop(0)
        x = path[-1]
        if id(x) in seen:
            continue
        seen.add(id(x))
        if _outcome(x):
            return []
        if isinstance(x, ssl.SSLCertVerificationError):
            return path
        paths += [path + [n] for n in _next(x)]
    return []


def problem(e: BaseException) -> Optional[ssl.SSLCertVerificationError]:
    """The certificate error behind ``e``, or None. None too for what an order came to."""
    path = _chain(e)
    return path[-1] if path else None


def kind(c: ssl.SSLCertVerificationError) -> str:
    k = CODES.get(getattr(c, "verify_code", None) or 0)
    text = str(c).lower()
    return k or next((v for t, v in TEXTS if t in text), "other")


def _python_step() -> str:
    """Python from python.org on a Mac has no certificates until its own install step was run."""
    if sys.platform != "darwin" or not sys.base_prefix.startswith("/Library/Frameworks/Python.framework"):
        return ""
    return (f"This Python is from python.org: open Applications, then the folder Python {sys.version_info[0]}."
            f"{sys.version_info[1]}, run Install Certificates.command there and try again.")


def steps(c: ssl.SSLCertVerificationError, key: bool = False) -> List[Dict[str, str]]:
    """The message in parts, for the page. ``key``: this connection would have carried the user's own key."""
    k = kind(c)
    cause, do = LIKELY[k]
    more = _python_step() if k in ("issuer", "other") else ""
    return [{"label": "Why", "text": f"{SHORT[k][0].upper()}{SHORT[k][1:]}. {cause}"},
            {"label": "Do this", "text": f"{do} {more}".strip()},
            {"label": "Check", "text": TELL},
            {"label": "Your key" if key else "Sent", "text": KEY_NOT_SENT if key else NOT_SENT}]


def words(c: ssl.SSLCertVerificationError, key: bool = False) -> str:
    """The whole message as one text: the same parts, one after the other."""
    return " ".join(x["text"] for x in steps(c, key))


def _reworded(e: BaseException, whole: str) -> Optional[str]:
    """``str(e)`` with the certificate error in it in plain words, or None when none is behind it.

    ``whole`` replaces the text when it only says that a request failed. When the text goes on after
    that, for example "... so nothing was changed. Try again", what it says is kept and only the
    technical part in it becomes one short phrase."""
    path = _chain(e)
    if not path:
        return None
    text = str(e)
    inside = sorted((s for s in (str(x) for x in path[1:]) if s and s in text), key=len, reverse=True)
    if inside:
        at = text.index(inside[0])
        after = text[at + len(inside[0]):]
        if after.strip(" .>") or re.search(r"[.;] ", text[:at]):
            return text[:at] + SHORT[kind(path[-1])] + after
    return whole


def say(e: BaseException, key: bool = False, limit: Optional[int] = None) -> str:
    """``str(e)`` for a person: in plain words when a certificate could not be verified. ``limit`` cuts
    any other text, as before."""
    c = problem(e)
    told = _reworded(e, words(c, key)) if c else None
    return told if told is not None else str(e)[:limit]


def brief(e: BaseException, limit: Optional[int] = None) -> str:
    """The same in a few words, for one row of a list."""
    c = problem(e)
    told = _reworded(e, SHORT[kind(c)]) if c else None
    return told if told is not None else str(e)[:limit]


def technical(e: BaseException, hide: Iterable[str] = ()) -> Optional[str]:
    """The text as Python gave it, for support, with no key in it. None when nothing was reworded."""
    c = problem(e)
    if c is None:
        return None
    text = str(e)
    if "CERTIFICATE_VERIFY_FAILED" not in text or str(c) not in text:   # CCXT names only the address
        text = f"{text.rstrip('. ')}: {c}"
    text = re.sub(r"\?[^\s'\")>]*", "?...", _redact(text, hide))   # a signed address: its query is not needed
    return text[:600]


def fields(e: BaseException, hide: Iterable[str] = (), key: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
    """``{"error": ...}`` for a JSON answer. When it was reworded, ``"technical"`` beside it is the text
    as Python gave it, and ``"steps"`` the same message in parts. ``hide``: key values that must not show."""
    hide = list(hide)
    out: Dict[str, Any] = {"error": _redact(say(e, key, limit), hide)}
    c = problem(e)
    if c is not None:
        out["technical"] = technical(e, hide)
        if out["error"] == words(c, key):
            out["steps"] = steps(c, key)
    return out
