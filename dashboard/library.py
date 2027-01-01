"""The Library: indicators and concepts Claude composes a strategy from.

**An indicator is not a strategy.** You cannot trade "VWAP" -- you trade rules built on it.
Nothing here can be backtested until Claude has written entry, exit and risk rules around
it; the strategies those become live in the user's own folder. Never label this
"strategies" to a user, or the Backtest step fills with rows that cannot be tested.

Everything is listed, and almost nothing is shown. 1,657 items would be noise to a human and
coverage to an agent, so the whole set ships and ``chartAdds`` -- how many people put the
indicator on a chart -- orders it. The top 50 hold just over half of all adds and 106 items
have none at all, so searching and sorting is the curation; there is no hand-picked list to
maintain and go stale.

Article text is read per item rather than held in the index, so listing 1,657 things does not
mean parsing 15MB. Card images are not in the repository at all: the index keeps the remote
URL and ``image_path`` caches one on first view, outside the repository.

See ``library/LICENSE`` -- that directory is LuxAlgo's work under different terms from the
rest of this repository.
"""
import copy
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from types import MappingProxyType
from typing import Dict, List, Optional, Set

from . import state

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - only without PyYAML (macOS system python)
    from . import miniyaml as yaml  # type: ignore

DIR = Path(__file__).resolve().parents[1] / "library"
#: Community-contributed indicators, concepts and repos live here, separate from LuxAlgo's
#: bundled set and under the contributors' own licence (never LuxAlgo's). Indicators and
#: concepts are markdown-with-frontmatter under ``indicators/`` and ``concepts/``; repos are
#: rows in ``repos.json``. They load tagged ``source: community``. See ``community/README``.
#: The repository ships this folder empty of items (only READMEs and the schema); real
#: submissions arrive by PR. The example of each type that CI validates lives under
#: ``tests/fixtures/community`` instead, so nothing example-shaped reaches a user's Library.
COMMUNITY_DIR = Path(__file__).resolve().parents[1] / "community" / "library"
KINDS = ("indicators", "concepts", "repos")
#: Malformed community files are not silently skipped: each parse failure is recorded here
#: (and warned to stderr) so ``summary`` and ``check_community.py`` see the same problems.
_community_errors: List[str] = []
#: What a listed repository is for. Four groups, because "useful" on its own is not a
#: reason to click: a user is looking for an engine, or data, or a method, or an agent.
REPO_TAGS = MappingProxyType({"agents": "Agents", "engines": "Engines", "data": "Data", "research": "Research"})
#: The families, as people read them. The snapshot stores slugs; nobody reads
#: "volume-orderflow", and the order here is the order they are offered in.
FAMILY_NAMES = MappingProxyType({
    "trend": "Trend", "momentum": "Momentum", "volatility": "Volatility",
    "volume-orderflow": "Volume & Flow", "market-structure": "Structure",
    "smc-ict": "SMC / ICT", "wyckoff": "Wyckoff", "elliott-harmonics": "Elliott & Harmonics",
    "patterns": "Patterns", "levels": "Levels", "statistics": "Statistics",
    "machine-learning": "Machine Learning", "time-seasonality": "Time & Sessions",
    "sentiment-breadth": "Sentiment & Breadth", "risk-exits": "Risk & Exits",
    "meta-composition": "Meta",
})
_cache: Dict[str, List[Dict]] = {}
#: slug -> row, built once per kind, so resolving a page's relationships (a concept's
#: implementing indicators, an indicator's related list) is a dict lookup rather than a
#: linear scan of 856 rows per neighbour.
_index: Dict[str, Dict[str, Dict]] = {}


def available() -> bool:
    return (DIR / "indicators.json").exists()


def load(kind: str) -> List[Dict]:
    """Every row of one kind, as the caller's own copy. A strategy may import this module, so nothing
    it gives out is the data the Library page itself reads (``_rows``)."""
    return copy.deepcopy(_rows(kind))


def slugs(kind: str) -> Set[str]:
    return set(_by_slug(kind))


def _rows(kind: str) -> List[Dict]:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    if kind not in _cache:
        p = DIR / f"{kind}.json"
        if not p.exists():
            raise ValueError(f"the library is not installed: {p} is missing")
        rows = json.loads(p.read_text())
        if kind == "repos":
            # Written by hand here, not scraped: a slug, a name and a URL so the rest of
            # the Library can treat a repository like anything else you can open.
            # ``stars`` is a snapshot taken when a repo is added, not a live count. The
            # bundled rows are LuxAlgo's curated list (``source: luxalgo``); community repos
            # come from their own file (``community/library/repos.json``) so nobody else's
            # content is written into LuxAlgo-licensed ``library/repos.json``.
            for r in rows:
                r.setdefault("source", "luxalgo")
            rows = rows + _load_community_repos()
            for r in rows:
                r.setdefault("slug", f"{r['owner']}/{r['name']}".lower().replace("/", "--"))
                r.setdefault("url", f"https://github.com/{r['owner']}/{r['name']}")
                r.setdefault("family", r.get("tag"))
        else:
            for r in rows:
                r.setdefault("source", "luxalgo")
            rows = rows + _load_community(kind)
        _cache[kind] = rows
    return _cache[kind]


def _record_community_error(msg: str) -> None:
    if msg not in _community_errors:
        _community_errors.append(msg)
        print(f"opentradingagents: community library: {msg}", file=sys.stderr)


def community_errors() -> List[str]:
    """Parse failures seen while loading community content. ``load`` fills it lazily, so read
    it after the kinds you care about have been loaded (``summary`` loads all three)."""
    return list(_community_errors)


def _load_community(kind: str) -> List[Dict]:
    """Community indicators/concepts: a markdown file per item with YAML frontmatter
    (name, author, family, description, licence; optional ``verified``). The body is the
    article, read on demand by ``get`` like a bundled item's. Each is tagged
    ``source: community`` so the Source filter and the card badge can mark it.

    A malformed file is not silently dropped: the parse failure is recorded (and warned to
    stderr) so the loader and ``check_community.py`` agree on what is broken."""
    folder = COMMUNITY_DIR / kind
    if not folder.exists():
        return []
    out: List[Dict] = []
    for md in sorted(folder.glob("*.md")):
        text = md.read_text()
        if not text.startswith("---") or len(text.split("---", 2)) < 3:
            _record_community_error(f"{md}: missing or unclosed --- frontmatter block")
            continue
        try:
            meta = yaml.safe_load(text.split("---", 2)[1]) or {}
        except Exception as e:  # noqa: BLE001 - a malformed submission must not break the Library
            _record_community_error(f"{md}: invalid frontmatter: {e}")
            continue
        out.append({
            "slug": md.stem,
            "name": meta.get("name") or md.stem,
            "family": meta.get("family"),
            "description": meta.get("description", ""),
            "author": meta.get("author"),
            "licence": meta.get("licence"),
            "verified": bool(meta.get("verified")),
            "source": "community",
            "article": True,
        })
    return out


def _load_community_repos() -> List[Dict]:
    """Community-contributed repos, from ``community/library/repos.json`` -- their own file,
    under the contributors' licence, never mixed into LuxAlgo's ``library/repos.json``. Each
    row uses the same fields as a bundled repo (owner, name, tag, says, why, language,
    licence, stars) plus ``author``; all are tagged ``source: community``."""
    p = COMMUNITY_DIR / "repos.json"
    if not p.exists():
        return []
    try:
        rows = json.loads(p.read_text())
    except Exception as e:  # noqa: BLE001
        _record_community_error(f"{p}: invalid JSON: {e}")
        return []
    if not isinstance(rows, list):
        _record_community_error(f"{p}: must be a JSON array of repo rows")
        return []
    for r in rows:
        r["source"] = "community"
    return rows


def repo_tags() -> List[Dict]:
    counts: Dict[str, int] = {}
    for r in _rows("repos"):
        counts[r.get("tag")] = counts.get(r.get("tag"), 0) + 1
    return [{"family": k, "name": v, "count": counts.get(k, 0)} for k, v in REPO_TAGS.items()]


def families(kind: str = "indicators") -> List[Dict]:
    """Every family, in the order they are offered, with how many are in it.

    Families with nothing in them are still listed: a user looking for Wyckoff should see
    that it exists and is empty, rather than wonder whether they searched wrong."""
    counts: Dict[str, int] = {}
    for r in _rows(kind):
        counts[r.get("family") or "other"] = counts.get(r.get("family") or "other", 0) + 1
    out = [{"family": k, "name": v, "count": counts.pop(k, 0)} for k, v in FAMILY_NAMES.items()]
    out += [{"family": k, "name": k.replace("-", " ").title(), "count": v}
            for k, v in sorted(counts.items())]
    return out


def search(kind: str = "indicators", q: str = "", family: Optional[str] = None,
           sort: str = "popular", limit: int = 50, offset: int = 0,
           min_implementations: int = 0, source: Optional[str] = None) -> Dict:
    """Find items. Default order is by how many people actually use the indicator.

    ``source`` filters by origin -- ``luxalgo`` (the bundled set) or ``community`` (contributed
    content) -- so the Library UI's Source filter is one query parameter."""
    rows = _rows(kind)
    if source:
        rows = [r for r in rows if r.get("source", "luxalgo") == source]
    if family:
        rows = [r for r in rows if r.get("family") == family]
    if min_implementations:
        # a concept nothing implements is a definition; one with five is a working idea
        rows = [r for r in rows if len(r.get("indicators") or []) >= min_implementations]
    if q:
        needle = q.lower().strip()
        rows = [r for r in rows if _matches(r, needle)]
    if kind == "repos":
        # Stars are the repos' chartAdds: the tag chips already group them, so inside a
        # group the best-known project goes first rather than the alphabetically luckiest.
        rows = sorted(rows, key=lambda r: (-(r.get("stars") or 0), r["name"].lower()))
        return {"kind": kind, "total": len(rows), "offset": offset,
                "items": [_card(r) for r in rows[offset:offset + limit]]}
    if sort == "popular":
        rows = sorted(rows, key=lambda r: -(r.get("chartAdds") or 0))
    elif sort == "newest":
        rows = sorted(rows, key=lambda r: r.get("date") or "", reverse=True)
    elif sort == "name":
        rows = sorted(rows, key=lambda r: r.get("name", "").lower())
    elif sort == "used":
        rows = sorted(rows, key=lambda r: (-len(r.get("indicators") or []), r.get("name", "")))
    else:
        raise ValueError("sort must be popular, newest or name")
    return {"kind": kind, "total": len(rows), "offset": offset,
            "items": [_card(r) for r in rows[offset:offset + limit]]}


def _matches(r: Dict, needle: str) -> bool:
    if needle in r.get("name", "").lower() or needle in (r.get("slug") or ""):
        return True
    if needle in (r.get("description") or r.get("definition") or "").lower():
        return True
    if any(needle in a.lower() for a in (r.get("aliases") or [])):
        return True
    if needle in f"{r.get('owner', '')} {r.get('why', '')} {r.get('language', '')}".lower():
        return True
    return any(needle in (c.get("name", "") if isinstance(c, dict) else str(c)).lower()
               for c in (r.get("concepts") or r.get("indicators") or []))


def _card(r: Dict) -> Dict:
    """What a listed row carries. The credit and the link are not decoration: every item is
    somebody else's work, shown here on that basis."""
    src = r.get("source", "luxalgo")
    if "owner" in r:
        return {"slug": r["slug"], "name": r["name"], "owner": r["owner"],
                "family": r.get("tag"), "family_name": REPO_TAGS.get(r.get("tag"), ""),
                "says": r.get("says", ""), "why": r.get("why", ""),
                "stars": r.get("stars"),
                "language": r.get("language"), "licence": r.get("licence"),
                "by": r.get("author") or r["owner"], "url": r["url"], "image": None,
                "has_article": False, "source": src, "author": r.get("author"),
                "status": _status(r)}
    return {
        "slug": r["slug"], "name": r["name"], "family": r.get("family"),
        "says": r.get("description") or r.get("definition") or "",
        "uses": [c["name"] for c in (r.get("concepts") or []) if isinstance(c, dict)],
        "used_by": len(r.get("indicators") or []) or None,
        "chart_adds": r.get("chartAdds"),
        "family_name": FAMILY_NAMES.get(r.get("family"), (r.get("family") or "").replace("-", " ").title()),
        "date": r.get("date"),
        "by": r.get("author") or "LuxAlgo", "url": r.get("url"),
        "image": f"/api/library/image?kind={_kind_of(r)}&slug={r['slug']}" if r.get("imageUrl") else None,
        "has_article": bool(r.get("article")),
        "source": src, "author": r.get("author"),
        "licence": r.get("licence"), "status": _status(r),
    }


def _status(r: Dict) -> Optional[str]:
    """A community item is ``experimental`` until a maintainer sets ``verified: true`` in its
    frontmatter, then ``verified``. Bundled LuxAlgo items carry no status badge."""
    if r.get("source") != "community":
        return None
    return "verified" if r.get("verified") else "experimental"


def _kind_of(r: Dict) -> str:
    if "owner" in r:
        return "repos"
    return "concepts" if "definition" in r or "cluster" in r else "indicators"


def _by_slug(kind: str) -> Dict[str, Dict]:
    if kind not in _index:
        _index[kind] = {r["slug"]: r for r in _rows(kind)}
    return _index[kind]


def _node(kind: str, slug: str) -> Dict:
    """A light reference to another item: enough for the detail page to draw a clickable
    node and, for an indicator, a thumbnail -- a name, its popularity and its image path, no
    article text. A slug that no longer resolves keeps its slug as the name, so a stale
    cross-link still renders rather than vanishing."""
    r = _by_slug(kind).get(slug)
    if r is None:
        return {"slug": slug, "name": slug.replace("-", " "), "kind": kind,
                "chart_adds": None, "family": None, "image": None}
    return {"slug": slug, "name": r.get("name") or slug, "kind": kind,
            "chart_adds": r.get("chartAdds"), "family": r.get("family"),
            "image": f"/api/library/image?kind={kind}&slug={slug}" if r.get("imageUrl") else None}


def get(kind: str, slug: str) -> Dict:
    """One item in full: its card, its article, and its code if there is any.

    ``code`` is the Pine source as LuxAlgo published it, licence header included. Claude
    writes a strategy from the *technique* an article describes, which is public method; it
    does not copy from here, and the header on each file says why.

    The detail page is drawn from the data, so ``get`` also resolves an item's relationships
    into light nodes the page can turn into a clickable map: for an indicator, the concepts
    it implements and its related indicators; for a concept, the indicators that implement it
    (with their popularity, so the page can order or size them) and its related concepts."""
    r = next((x for x in _rows(kind) if x["slug"] == slug), None)
    if r is None:
        raise ValueError(f"no {kind[:-1]} called {slug!r} in the library")
    r = copy.deepcopy(r)   # its lists go out with the item
    if kind == "repos":
        return {**_card(r), "related": []}
    out = {**_card(r), "related": r.get("related") or []}
    if kind == "indicators":
        # the concepts carry a ``primary`` flag and their own slug, so a node can open them
        out["concepts"] = [c for c in (r.get("concepts") or []) if isinstance(c, dict)]
        out["related_items"] = [_node("indicators", s) for s in out["related"]]
    elif kind == "concepts":
        out["cluster"] = r.get("cluster")
        out["tier"] = r.get("tier")
        out["implemented_by"] = [_node("indicators", s) for s in (r.get("indicators") or [])]
        out["related_items"] = [_node("concepts", s) for s in out["related"]]
    if r.get("source") == "community":
        # A community item's article is the body of its markdown file, below the frontmatter.
        md = COMMUNITY_DIR / kind / f"{slug}.md"
        if md.exists():
            text = md.read_text()
            out["article"] = text.split("---", 2)[2].strip() if text.startswith("---") else text
        return out
    article = DIR / kind / f"{slug}.md"
    if article.exists():
        out["article"] = article.read_text()
    pine = DIR / "code" / f"{slug}.pine"
    if pine.exists():
        out["code"] = pine.read_text()
        out["code_licence"] = _licence_of(out["code"])
    return out


def _licence_of(code: str) -> str:
    head = code[:400]
    if "CC BY-NC-SA" in head:
        return "CC BY-NC-SA 4.0"
    if "MPL" in head or "Mozilla Public License" in head:
        return "MPL-2.0"
    return "unknown - treat as all rights reserved"


def image_path(kind: str, slug: str) -> Path:
    """A card image, fetched on first view and cached outside the repository.

    The 856 images are 50MB of chart screenshots that no strategy is ever written from, so
    they are not committed. A card without one is still a card."""
    r = next((x for x in load(kind) if x["slug"] == slug), None)
    if r is None or not r.get("imageUrl"):
        raise ValueError(f"no image for {slug!r}")
    cache = state.home() / "cache" / "library"
    cache.mkdir(parents=True, exist_ok=True)
    local = cache / f"{kind}-{slug}.png"
    if not local.exists():
        url = image_url_ok(r["imageUrl"])
        with urllib.request.urlopen(url, timeout=20) as resp:
            if urllib.parse.urlsplit(resp.geturl()).hostname not in IMAGE_HOSTS:   # a redirect elsewhere
                raise ValueError(f"the image for {slug!r} moved off the library's image host")
            body = resp.read()
        if not body:
            raise ValueError(f"empty image for {slug!r}")
        tmp = local.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(local)          # never leave a half-written file that reads as cached
    return local


#: The only hosts a library card's picture is fetched from: those the library's own data uses
#: (Lux Algo's S3 buckets). Over https only; anything else is refused before a request is made.
IMAGE_HOSTS = ("luxalgo-production.s3.amazonaws.com", "luxalgo-images-production.s3.amazonaws.com",
               "luxalgo-images-production.s3.us-east-1.amazonaws.com")


def image_url_ok(url: str) -> str:
    """``url`` made safe to fetch (``safe_url``), or ValueError when it is not https on one of
    ``IMAGE_HOSTS``: never a file, another scheme, an address on this network, or a host the
    library does not use. Also refused: a user name or password, or a port, in the address."""
    u = urllib.parse.urlsplit(str(url or ""))
    if u.scheme != "https" or u.hostname not in IMAGE_HOSTS or u.username or u.password or u.port:
        raise ValueError("this picture is not on the library's image host, so it is not fetched")
    return safe_url(url)


def safe_url(url: str) -> str:
    """The same address with its path percent-encoded. 84 of the library's image URLs are
    S3 keys with spaces ("Screenshot 2026-07-03 at 10.31.03 AM.png"); sent raw they fail
    and the card shows a broken image. Already-encoded sequences are left alone."""
    u = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((u.scheme, u.netloc, urllib.parse.quote(u.path, safe="/%"),
                                    u.query, u.fragment))


def summary() -> Dict:
    """Both kinds, each with its own family counts: a family full of indicators can be
    empty of concepts, and the chips have to say which."""
    return {"indicators": len(_rows("indicators")), "concepts": len(_rows("concepts")),
            "repos": len(_rows("repos")),
            "families": families("indicators"), "concept_families": families("concepts"),
            "repo_tags": repo_tags(),
            "sources": source_counts(),
            "community_errors": community_errors(),
            "by": "LuxAlgo", "source": "https://www.luxalgo.com/library/",
            "licence": "see library/LICENSE - not this repository's Apache licence"}


def source_counts() -> Dict[str, Dict[str, int]]:
    """How many items each kind has from each source, so the UI's Source filter can show a
    count and hide itself when nothing community has been contributed yet."""
    out: Dict[str, Dict[str, int]] = {}
    for kind in KINDS:
        counts = {"luxalgo": 0, "community": 0}
        for r in _rows(kind):
            s = r.get("source", "luxalgo")
            counts[s] = counts.get(s, 0) + 1
        out[kind] = counts
    return out
