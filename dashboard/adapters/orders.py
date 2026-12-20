"""Client order IDs, and what to do when an order's reply is lost.

A request that times out or loses its connection may still have reached the venue. Calling
it "not placed" can leave a position this app does not track, with no stop (the stop goes on
after the entry); sending it again can open twice. So an order carries an ID made here BEFORE
it is sent, and a lost reply is settled by asking the venue for that ID:

* found: the order was taken, carry on as if the call had answered (the stop goes on);
* the venue clearly has no such order: not placed, the original error stands;
* the venue cannot be asked either: ``UnknownOrderError``. No guess either way, and no retry.

Only an ambiguous failure is looked up. A clear refusal (not enough margin, a bad price) is
the venue's answer and stands as it is.
"""
import http.client
import json
import socket
import ssl
import time
import urllib.error
import uuid
from typing import Callable, Optional

from . import UnknownOrderError

#: Every client order ID this app makes starts with this, so its orders can be told apart.
PREFIX = "ota"
#: How often a lost order is looked up, and the pause between: "not there" must hold a moment,
#: since a request that timed out here may still be on its way through the venue.
LOOKUPS, LOOKUP_WAIT = 3, 1.0


def client_id(size: int = 24) -> str:
    """A fresh ID of letters and digits that starts with PREFIX. 24 characters fits every limit
    CCXT passes it through to (Gate 28, OKX 32 letters and digits only, Binance and Bybit 36)."""
    return PREFIX + uuid.uuid4().hex[: size - len(PREFIX)]


def hex_client_id() -> str:
    """A fresh 128-bit ID as 0x and 32 hex digits (Hyperliquid's cloid); PREFIX in hex leads."""
    tag = PREFIX.encode().hex()
    return "0x" + tag + uuid.uuid4().hex[: 32 - len(tag)]


def is_a(e: BaseException, name: str) -> bool:
    """Whether ``e`` is, or derives from, an exception class called ``name`` (CCXT's classes
    are matched by name, so this works without importing CCXT)."""
    return any(c.__name__ == name for c in type(e).__mro__)


def ambiguous(e: BaseException) -> bool:
    """Whether a failed send may still have reached the venue: a timeout, a dropped
    connection, a gateway error or a reply that could not be read. Not a clear refusal, and
    not a connection that was never made."""
    # Read the marker off the instance, not with getattr: getattr's default only swallows
    # AttributeError, and on Python 3.9 urllib.error.HTTPError still inherits
    # tempfile._TemporaryFileWrapper, whose __getattr__ raises KeyError('file') for any
    # unknown name. A 504 from a venue -- the very case this function exists for -- would
    # then raise KeyError instead of answering. mark() sets it as an instance attribute.
    marked = getattr(e, "__dict__", {}).get("ambiguous")
    if marked is not None:
        return bool(marked)
    if is_a(e, "NetworkError") or is_a(e, "BadResponse"):   # CCXT: timeout, 5xx, unreadable reply
        return True
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500
    if isinstance(e, urllib.error.URLError):
        return isinstance(e.reason, BaseException) and ambiguous(e.reason)
    if isinstance(e, (ConnectionRefusedError, socket.gaierror)):
        return False
    if isinstance(e, (TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException,
                      ssl.SSLError, json.JSONDecodeError)):
        return True
    return e.__cause__ is not None and ambiguous(e.__cause__)


def mark(err: Exception, cause: BaseException) -> Exception:
    """``err``, noting whether ``cause`` leaves the order's fate unknown (for a transport that
    raises its own error without chaining the cause)."""
    err.ambiguous = ambiguous(cause)
    return err


def unknown(what: str, sent: BaseException, why: BaseException) -> UnknownOrderError:
    return UnknownOrderError(f"{what}: the reply was lost ({sent}) and the venue could not be asked "
                             f"whether it took the order ({why}). It may be live, with no stop: check "
                             f"the venue. It was not sent again")


def settle(find: Callable[[], Optional[dict]], sent: Exception, what: str) -> dict:
    """After an ambiguous failure ``sent``: the order ``find()`` returns, or raise.

    ``find`` returns the order (it was taken), None (the venue says there is none) or raises
    (it cannot tell). Taken on any lookup wins. Not placed needs every lookup to say so, and
    then ``sent`` is raised as it would have been. Anything else is UnknownOrderError."""
    why = None
    for i in range(LOOKUPS):
        if i:
            time.sleep(LOOKUP_WAIT)
        try:
            found = find()
        except Exception as e:  # noqa: BLE001 - a failed lookup proves nothing either way
            why = e
            continue
        if found:
            return found
    if why is None:
        raise sent
    raise unknown(what, sent, why) from sent
