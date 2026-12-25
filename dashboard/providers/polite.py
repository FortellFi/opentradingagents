"""One careful HTTP GET for the outside data sources (SEC EDGAR, US Treasury).

These sources are public and free, but they are other people's servers, so every call here is
held to the same manners:

* **HTTPS only, to a named host.** The caller passes the exact hosts it is allowed to reach;
  anything else, or a plain ``http`` address, is refused before a socket is opened.
* **No redirects.** A redirect to another host is how a polite client is walked somewhere it
  never meant to go, so a redirect is an error, not something to follow.
* **A shared token bucket.** One :class:`~dashboard.reqbudget.TokenBucket` per source paces
  every call, so a page that refreshes or a backtest that loops cannot burst past the source's
  limit. It never drops a call, it only delays one.
* **A recorded back-off.** A 403 or 429 records a block in :mod:`~dashboard.ratelimit`, keyed by
  the source name, and every later call fails fast without touching the network until it lifts.
* **A timeout and a size cap.** A slow or huge answer is cut off rather than waited on or read
  whole into memory.

Nothing here happens on its own: a source makes a call only after the user switches it on, and
only from a command the user or their agent ran, never from a page poll or the trading loop.
"""
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Iterable, Optional

from .. import ratelimit

#: When a 403/429 carries no Retry-After, sit out a minute before trying the source again.
_DEFAULT_BACKOFF = 60.0

#: A failed call is a plain error for the caller to word; it never carries a key, because these
#: sources use none.
class SourceError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Treat every redirect as an error. A polite client that is bounced to another host would
    leave the allow-list behind, so it stops instead."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise SourceError(f"the server tried to redirect to {str(newurl)[:120]!r}; not following it")


_opener = urllib.request.build_opener(_NoRedirect())


def blocked_text(source: str) -> Optional[str]:
    """A plain "backed off until HH:MM" line when this source is in a recorded back-off, else None."""
    until = ratelimit.blocked_until(source)
    if until:
        return f"backed off until {ratelimit.until_text(until)} after the source asked us to slow down"
    return None


def get(url: str, *, source: str, allow_hosts: Iterable[str], headers: Dict[str, str], bucket,
        timeout: float = 20.0, max_bytes: int = 8_000_000) -> bytes:
    """Fetch ``url`` under the manners above, returning the body bytes.

    ``source`` names the back-off key; ``allow_hosts`` is the set of hostnames this call may
    reach; ``bucket`` is the shared token bucket to pace through. Raises :class:`SourceError`
    with a plain message on any refusal, back-off, or server fault."""
    until = ratelimit.blocked_until(source)
    if until:
        raise SourceError(f"{source} is {blocked_text(source)}; not calling it until then")
    split = urllib.parse.urlsplit(url)
    if split.scheme != "https":
        raise SourceError("only https addresses are allowed")
    if split.hostname not in set(allow_hosts):
        raise SourceError(f"{split.hostname!r} is not an allowed host for {source}")
    bucket.acquire()
    req = urllib.request.Request(url, headers=dict(headers))
    try:
        with _opener.open(req, timeout=timeout) as r:
            body = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (403, 429):
            secs = ratelimit.retry_after_seconds(e.read() or b"", getattr(e, "headers", None))
            until = ratelimit.record(source, secs or _DEFAULT_BACKOFF)
            raise SourceError(f"{source} answered {code} and asked us to slow down; backed off until "
                              f"{ratelimit.until_text(until)}") from None
        raise SourceError(f"{source} answered {code}") from None
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"{source} could not be reached: {e}") from None
    if len(body) > max_bytes:
        raise SourceError(f"{source} sent more than {max_bytes} bytes; stopped reading it")
    return body
