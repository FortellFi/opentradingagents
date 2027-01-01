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
import math
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Iterable, Optional

from .. import ratelimit

#: When a 403/429 carries no Retry-After, sit out a minute before trying the source again.
_DEFAULT_BACKOFF = 60.0
#: The longest a single back-off hint is honoured. A server that asks us to wait a year is
#: capped here, so one odd header can never wedge a source for an absurd length of time.
_MAX_BACKOFF = 3600.0


def _sane_backoff(secs) -> float:
    """A back-off duration bounded to something sensible: a positive, finite number of seconds, at
    most :data:`_MAX_BACKOFF`. Anything missing, negative, NaN or infinite falls back to the
    default, so a hostile or broken Retry-After cannot set a negative or enormous wait."""
    try:
        secs = float(secs)
    except (TypeError, ValueError):
        return _DEFAULT_BACKOFF
    if not math.isfinite(secs) or secs <= 0:
        return _DEFAULT_BACKOFF
    return min(secs, _MAX_BACKOFF)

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
        # Record the back-off from the response headers first, then be done with the error
        # answer. The body is not needed (we read no field from it), so it is never read into
        # memory: a huge or broken error body can neither blow up memory nor raise here, and it
        # can never slip past the size cap or the back-off. Always close the error answer.
        headers = getattr(e, "headers", None)
        try:
            e.close()
        except Exception:  # noqa: BLE001 - closing a spent error answer must never mask the error
            pass
        if code in (403, 429):
            secs = _sane_backoff(ratelimit.retry_after_seconds(b"", headers))
            until = ratelimit.record(source, secs)
            if until:
                raise SourceError(f"{source} answered {code} and asked us to slow down; backed off "
                                  f"until {ratelimit.until_text(until)}") from None
            raise SourceError(f"{source} answered {code} and asked us to slow down") from None
        raise SourceError(f"{source} answered {code}") from None
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"{source} could not be reached: {e}") from None
    if len(body) > max_bytes:
        raise SourceError(f"{source} sent more than {max_bytes} bytes; stopped reading it")
    return body


#: The free disk space a download always leaves behind, on top of the file itself.
MIN_FREE_AFTER = 2 * 1024 ** 3


def free_bytes(path) -> int:
    """Free bytes on the disk that holds ``path`` (or its nearest existing parent)."""
    import os
    import shutil
    p = os.path.abspath(str(path))
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return int(shutil.disk_usage(p or "/").free)


def check_space(path, need_bytes: int) -> None:
    """Raise :class:`SourceError` with a plain reason when the disk that holds ``path`` would keep
    less than :data:`MIN_FREE_AFTER` free once ``need_bytes`` more were written."""
    free = free_bytes(path)
    if free - int(need_bytes) < MIN_FREE_AFTER:
        raise SourceError(f"not enough free disk space: {free / 1e9:.1f} GB free, this needs about "
                          f"{need_bytes / 1e9:.2f} GB and leaves at least "
                          f"{MIN_FREE_AFTER / 1e9:.0f} GB free; free some space and try again")


def download(url: str, dest, *, source: str, allow_hosts: Iterable[str], headers: Dict[str, str],
             bucket, timeout: float = 60.0, max_bytes: int = 250_000_000,
             expect_bytes: Optional[int] = None, chunk: int = 1 << 20) -> int:
    """Stream ``url`` to the file ``dest`` under the same manners as :func:`get` (HTTPS to a named
    host, no redirects, the shared bucket, the recorded back-off), never holding the whole body in
    memory. The free space is checked first (``expect_bytes`` or the answer's Content-Length), the
    size is capped, and a partial file is removed on any failure. Returns the bytes written."""
    import os
    until = ratelimit.blocked_until(source)
    if until:
        raise SourceError(f"{source} is {blocked_text(source)}; not calling it until then")
    split = urllib.parse.urlsplit(url)
    if split.scheme != "https":
        raise SourceError("only https addresses are allowed")
    if split.hostname not in set(allow_hosts):
        raise SourceError(f"{split.hostname!r} is not an allowed host for {source}")
    dest = str(dest)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    check_space(dest, expect_bytes or max_bytes // 2)
    bucket.acquire()
    req = urllib.request.Request(url, headers=dict(headers))
    written = 0
    tmp = dest + ".part"
    try:
        try:
            r = _opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            code, hdrs = e.code, getattr(e, "headers", None)
            try:
                e.close()
            except Exception:  # noqa: BLE001
                pass
            if code in (403, 429):
                secs = _sane_backoff(ratelimit.retry_after_seconds(b"", hdrs))
                until = ratelimit.record(source, secs)
                raise SourceError(f"{source} answered {code} and asked us to slow down"
                                  + (f"; backed off until {ratelimit.until_text(until)}" if until else "")
                                  ) from None
            raise SourceError(f"{source} answered {code}") from None
        except (urllib.error.URLError, OSError) as e:
            raise SourceError(f"{source} could not be reached: {e}") from None
        with r:
            length = r.headers.get("Content-Length") if getattr(r, "headers", None) else None
            try:
                length = int(length) if length is not None else None
            except ValueError:
                length = None
            if length is not None:
                if length > max_bytes:
                    raise SourceError(f"{source} offered {length} bytes, more than the {max_bytes} cap")
                check_space(dest, length)
            with open(tmp, "wb") as f:
                while True:
                    part = r.read(chunk)
                    if not part:
                        break
                    written += len(part)
                    if written > max_bytes:
                        raise SourceError(f"{source} sent more than {max_bytes} bytes; stopped reading it")
                    f.write(part)
        os.replace(tmp, dest)
        return written
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"{source} could not be read: {e}") from None
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
