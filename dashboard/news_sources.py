"""Two sources for news: with the rule on, a finding that would hold or change a decision needs two
independent sources, or one official first-hand one. Off until somebody sets it.

Why: a 2026 study (arXiv 2610.26438) fooled AI traders with invented news in about 62% of attempts,
mostly by plain false claims. One made-up story on one site should not be enough to move money,
and it should not be enough to stop trading for ever either.

What counts, from the addresses and publishers given only (no network call; the app cannot judge
what an article says, only where it says it was):

* **Independent sources** are on different registered sites (``news.example.com`` and
  ``www.example.com`` are one site) and do not name the same publisher (two sites carrying one wire
  story are one source).
* **Official sources** are first-hand: the company's own filing at the SEC, an exchange's own
  notice, a government site. The list is small, shown in full, and the person changes it; one of
  them is enough on its own.
* **Not counted at all:** a link shortener, a repost (a social post, a news reader, an archive or
  cached copy), an address by number, and an address that only looks like an official one
  (``sec.gov.example.com``, ``sec-gov.net``, letters from another alphabet). The list of such places can
  never be complete, so this rule is a help, not proof of two independent sources.

The setting (``news_sources.json``): ``min_sources`` is 1 (the default: one source is enough, nothing
is counted and nothing refused) or 2, and the ``official`` list. Your agent may make it stricter (2, or
a site off the list); adding a site or going back to 1 is the person's, on the dashboard page.

Registered sites are worked out without a public suffix download: the last two labels, or three
under a known two-part ending (``co.uk``, ``com.au`` and others in ``TWO_PART``). An ending that is
not listed can make two sites under one shared ending look like one, which only ever counts too few
sources, never too many.
"""
import ipaddress
import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from . import state

FILE = "news_sources.json"
DEFAULT_OFFICIAL = ("sec.gov", "cftc.gov", "federalreserve.gov", "treasury.gov", "bls.gov", "bea.gov")
DEFAULT = {"min_sources": 1, "official": list(DEFAULT_OFFICIAL)}
MAX_OFFICIAL = 20
PAGE_ONLY = "that is the person's own choice: they make it on the dashboard page"
#: With one source, a wait is at most this long: a real story is picked up by a second outlet or an
#: official notice within a day, and a made-up one must not hold a step for longer on its own.
UNCONFIRMED_WAIT_HOURS = 24
CANNOT_JUDGE = ("The app checks only where each source is, never what it says: it makes no network call "
                "and cannot tell a true story from a made-up one.")

#: Places that hide, carry or copy other people's stories, each with every address it is known to go by. One
#: of them is never a source of its own, on any subdomain. Such a list can never be complete.
SHORTENER = "link shorteners"
NOT_A_SOURCE: Dict[str, Tuple[str, ...]] = {
    SHORTENER: ("bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "buff.ly", "is.gd", "lnkd.in", "dlvr.it",
                "trib.al", "rebrand.ly", "cutt.ly", "shorturl.at", "rb.gy", "t.ly", "tiny.cc", "bl.ink", "s.id",
                "g.co", "v.gd", "flip.it"),
    "X": ("x.com", "twitter.com"),
    "Telegram": ("t.me", "telegram.me", "telegram.dog"),
    "Reddit": ("reddit.com", "redd.it", "redditmedia.com"),
    "Facebook": ("facebook.com", "fb.com", "fb.me", "fb.watch"),
    "Instagram": ("instagram.com", "instagr.am", "ig.me"),
    "Threads": ("threads.net", "threads.com"),
    "LinkedIn": ("linkedin.com",),
    "Bluesky": ("bsky.app", "bsky.social"),
    "YouTube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "TikTok": ("tiktok.com",),
    "Discord": ("discord.com", "discord.gg", "discordapp.com"),
    "Google": ("google.com", "translate.goog", "googleusercontent.com", "ampproject.org"),
    "news readers": ("flipboard.com", "feedly.com"),
    "the Internet Archive": ("archive.org",),
    "archive.today": ("archive.today", "archive.ph", "archive.is", "archive.li", "archive.md", "archive.vn",
                      "archive.fo"),
    "blog hosts": ("medium.com", "substack.com"),
}
TWO_PART = frozenset({
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "gov.au", "co.jp", "or.jp",
    "co.nz", "com.br", "com.cn", "com.hk", "com.sg", "co.in", "co.kr", "com.mx", "co.za", "com.tr",
})
_DOMAIN_RE = re.compile(r"^(?=.{4,80}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
#: A host name as a browser reads it: plain letters, digits and dashes in dotted labels, a letter
#: ending (so no address by number). Anything else counts as nothing.
_HOST_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


# ------------------------------------------------------------------ addresses

def site_of(host: str) -> str:
    """The registered site of a host name, e.g. ``www.news.example.co.uk`` -> ``example.co.uk``."""
    labels = [x for x in host.lower().rstrip(".").split(".") if x]
    if len(labels) >= 3 and ".".join(labels[-2:]) in TWO_PART:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _under(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def not_a_source(host: str) -> Optional[str]:
    """The group in ``NOT_A_SOURCE`` this host belongs to, on any of its subdomains, or None."""
    return next((g for g, domains in NOT_A_SOURCE.items() if any(_under(host, d) for d in domains)), None)


def looks_official(host: str, official: List[str]) -> Optional[str]:
    """The official domain ``host`` imitates without being under it, or None."""
    squeezed = re.sub(r"[^a-z0-9]", "", host)
    for d in official:
        if _under(host, d):
            return None
    for d in official:
        if d in host or d.replace(".", "-") in host or d.replace(".", "") in squeezed:
            return d
    return None


def strict_host(url: str) -> Tuple[Optional[str], Optional[str]]:
    """``(host, None)`` for an address whose site is plain to read, else ``(None, why)``. Refused:
    a backslash, a login before an ``@``, a port other than the usual ones, control characters,
    percent signs or letters from another alphabet in the host, and an address by number. A browser
    may read such an address as another site than it seems to name, so it counts as nothing."""
    if not url or any(c.isspace() or not c.isprintable() for c in url):
        return None, "the address holds spaces or control characters"
    if "\\" in url:
        return None, "the address holds a backslash, which a browser can read as another site"
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return None, "not a web address"
    if u.scheme.lower() not in ("http", "https") or not u.netloc:
        return None, "not a web address"
    if "@" in u.netloc:
        return None, "the address carries a login before an @, so the site is not the one it seems to name"
    if port not in (None, 80, 443):
        return None, "the address uses an unusual port"
    raw = u.netloc.rsplit(":", 1)[0] if port is not None else u.netloc
    host = raw.lower().rstrip(".")
    if not host.isascii() or "%" in host or "xn--" in host:
        return None, "the address uses letters from another alphabet or encoded letters, which can imitate a known name"
    try:
        ipaddress.ip_address(host.strip("[]"))
        return None, "an address by number is not a registered site"
    except ValueError:
        pass
    if not _HOST_RE.match(host):
        return None, "not a registered site name"
    return host, None


def judge(src: Dict, official: List[str], guard: Optional[List[str]] = None) -> Dict:
    """One source, judged by its address: ``{"url", "counted", "site", "official", "publisher", "why"}``.
    ``guard`` are the sites whose look-alikes never count (by default ``official``)."""
    url = str(src.get("url") or "")
    out = {"url": url, "counted": False, "site": None, "official": False,
           "publisher": src.get("publisher") or None, "why": None}
    host, why = strict_host(url)
    if host is None:
        return {**out, "why": why}
    fake = looks_official(host, guard if guard is not None else official)
    if fake:
        return {**out, "why": f"it only looks like {fake}; it is on {site_of(host)}"}
    site = site_of(host)
    group = not_a_source(host)
    if group == SHORTENER:
        return {**out, "site": site, "why": "a link shortener hides where the story is; give the address it leads to"}
    if group:
        return {**out, "site": site, "why": "a repost or a copy; give the original it carries"}
    off = next((d for d in official if _under(host, d)), None)
    return {**out, "counted": True, "site": site, "official": bool(off), "official_domain": off}


def _key(text: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def confirm(sources: List[Dict], rule: Optional[Dict] = None) -> Dict:
    """Would these sources confirm a finding under the two-source rule? Groups the counted sources into
    independent ones (one site, or one named publisher, is one source) and says what is missing."""
    rule = rule or load()["rule"]
    need, official = 2, rule["official"]
    guard = guarded(rule)
    judged = [judge(s, official, guard) for s in sources or []]
    counted = [j for j in judged if j["counted"]]
    # one group per story: the same site, the same publisher, or a publisher that names the other's site
    group: List[int] = list(range(len(counted)))

    def root(i: int) -> int:
        while group[i] != i:
            i = group[i]
        return i
    for i, a in enumerate(counted):
        for j in range(i):
            b = counted[j]
            pa, pb = _key(a["publisher"]), _key(b["publisher"])
            la, lb = _key(a["site"].split(".")[0]), _key(b["site"].split(".")[0])
            if a["site"] == b["site"] or (pa and pa in (pb, lb)) or (pb and pb == la):
                group[root(i)] = root(j)
    groups = len({root(i) for i in range(len(counted))})
    offs = sorted({j["site"] for j in counted if j["official"]})
    ok = bool(offs) or groups >= need
    missing = None
    if not ok:
        missing = (f"{'a second independent source on a different registered site' if groups == 1 else 'two independent sources on different registered sites'} "
                   f"(not a copy of the same story), or one official source ({', '.join(official[:6])}"
                   f"{' and others on your list' if len(official) > 6 else ''})")
    says = (f"Confirmed by an official source ({offs[0]})." if offs else
            f"Confirmed by {groups} independent sources." if ok else
            f"Not confirmed: {groups} independent source{'s' if groups != 1 else ''} counted, {need} needed. "
            f"Missing: {missing}.")
    return {"confirmed": ok, "needed": need, "independent": groups, "official": offs,
            "sites": sorted({j["site"] for j in counted}),
            "not_counted": [{"url": j["url"], "why": j["why"]} for j in judged if not j["counted"]],
            "missing": missing, "says": says, "cannot_judge": CANNOT_JUDGE}


# ------------------------------------------------------------------ the setting

def guarded(rule: Dict) -> List[str]:
    """The sites whose look-alikes never count: the shipped list, everything on the list now, and
    everything the person ever listed. Taking a site off the official list only means one source from
    it no longer counts alone; it never lets an imitation of it through."""
    out: List[str] = []
    for d in list(DEFAULT_OFFICIAL) + list(rule.get("official") or []) + list(rule.get("ever_listed") or []):
        if d not in out:
            out.append(d)
    return out


def clean_site(d: Any) -> str:
    d = str(d or "").strip().lower().rstrip(".")
    d = re.sub(r"^https?://", "", d).split("/")[0]
    if d.startswith("www."):
        d = d[4:]
    if not _DOMAIN_RE.match(d):
        raise ValueError(f"{d!r} is not a plain site name such as sec.gov")
    return d


def validate(rule: Any) -> Dict:
    if not isinstance(rule, dict):
        raise ValueError("the news source rule must be a mapping, e.g. {\"min_sources\": 2}")
    unknown = set(rule) - {"min_sources", "official"}
    if unknown:
        raise ValueError(f"unknown keys: {sorted(map(str, unknown))} (known: min_sources, official)")
    n = rule.get("min_sources", DEFAULT["min_sources"])
    if n not in (1, 2) or isinstance(n, bool):
        raise ValueError("min_sources must be 1 or 2")
    off = rule.get("official", DEFAULT["official"])
    if not isinstance(off, list) or len(off) > MAX_OFFICIAL:
        raise ValueError(f"official must be a list of at most {MAX_OFFICIAL} site names")
    clean = []
    for d in off:
        d = clean_site(d)
        if not_a_source(d):
            raise ValueError(f"{d} is a shortener or a repost site, never an official source")
        if d not in clean:
            clean.append(d)
    return {"min_sources": n, "official": clean}


def load() -> Dict:
    """The rule in force. A file that cannot be read asks for two sources (the strict side), and says so."""
    p = state.home() / FILE
    base = {"rule": validate(DEFAULT), "is_default": True, "set_by": None, "set_at": None, "problem": None}
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text())
        rule = validate({k: raw[k] for k in ("min_sources", "official")})   # one missing is a broken file
        ever = raw.get("ever_listed") if isinstance(raw.get("ever_listed"), list) else []
        rule["ever_listed"] = [x for x in ever[:200] if isinstance(x, str) and _DOMAIN_RE.match(x)]
    except Exception as e:  # noqa: BLE001 - a bad file falls back to the strict side
        return {**base, "rule": validate({"min_sources": 2}), "is_default": False, "problem": f"{FILE} could not be read ({str(e)[:120]}), so two sources are needed; "
                                   f"set it again on the dashboard page"}
    return {"rule": rule, "is_default": False, "set_by": raw.get("set_by"), "set_at": raw.get("set_at"),
            "problem": None}


def loosening_reason(old: Dict, new: Dict) -> Optional[str]:
    if new["min_sources"] < old["min_sources"]:
        return "accepting one source for a news finding loosens the news check"
    added = [d for d in new["official"] if d not in old["official"]]
    if added:
        return f"adding {', '.join(added)} to the official list lets one source from it count alone"
    return None


def describe(rule: Dict) -> str:
    lead = ("Two sources: a news finding that would hold or change a decision needs two independent sources, "
            "or one official one." if rule["min_sources"] == 2 else
            "One source is enough for a news finding; sources are not counted.")
    return f"{lead} Official: {', '.join(rule['official']) or 'none'}."


def status(loaded: Optional[Dict] = None) -> Dict:
    ld = loaded or load()
    rule = ld["rule"]
    return {**{k: v for k, v in rule.items() if k != "ever_listed"}, "guarded": guarded(rule),
            "is_default": ld["is_default"], "set_by": ld.get("set_by"), "set_at": ld.get("set_at"),
            "problem": ld.get("problem"), "says": describe(rule), "cannot_judge": CANNOT_JUDGE,
            "not_counted": {g: list(domains) for g, domains in NOT_A_SOURCE.items()},
            "unconfirmed_wait_hours": UNCONFIRMED_WAIT_HOURS, "default": DEFAULT}


def _changed(old: Dict, change: Optional[Dict]) -> Dict:
    return validate({k: v for k, v in {**old["rule"], **(change or {})}.items() if k != "ever_listed"})


def needs_the_page(change: Dict, old: Optional[Dict] = None) -> Optional[str]:
    """Why only the person may make this change, or None when it is as strict as now or stricter.
    Raises ValueError for a change that is not a setting. ``old``: the rule it is compared with
    (``load``), read now when not given."""
    old = old or load()
    rule = _changed(old, change)
    if old["problem"]:
        return f"the news source rule in force cannot be read; {PAGE_ONLY}"
    why = loosening_reason(old["rule"], rule)
    return f"{why}; {PAGE_ONLY}" if why else None


def set_rule(change: Dict, source: str, page: bool = False) -> Dict:
    """Write the rule. Only the page may loosen it. Read, judged and written as one step, so a
    stricter rule saved at the same moment is never put back; ``load`` takes no lock."""
    with state.exclusive(FILE):
        old = load()
        rule = _changed(old, change)
        why = None if page else needs_the_page(change, old)
        if why:
            raise ValueError(why)
        ever = [d for d in guarded({**old["rule"], "official": old["rule"]["official"] + rule["official"]})
                if d not in DEFAULT_OFFICIAL]
        state.write_json(FILE, {**rule, "ever_listed": ever, "set_by": source, "set_at": int(time.time())})
        state.journal("news_sources_set", old=old["rule"], new=rule, says=describe(rule), source=source)
    return status()
