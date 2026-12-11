#!/usr/bin/env python3
"""Import a LuxAlgo library snapshot into ``library/``.

A maintainer task, not something a user runs: it takes the scraped snapshot and writes the
shape the dashboard reads. Committed so the import is reproducible and reviewable rather
than a folder someone once copied in by hand.

    python3 tools/import_library.py /path/to/luxalgo-library

What it writes, and why this shape rather than the raw snapshot:

* ``indicators.json`` / ``concepts.json`` -- a lean index, no article text. The snapshot's
  own JSON is 15MB because it carries every article inline (and, in the concepts, 5MB of
  LaTeX already present in those articles). The Library lists 1,657 items, so the index is
  read on every request and the articles only when one is opened.
* ``indicators/<slug>.md`` / ``concepts/<slug>.md`` -- the articles, one file each, read on
  demand. Nothing is lost; it is the same words in a shape that can be served.
* ``code/<slug>.pine`` -- the Pine source, copied as is with its licence header intact.
* ``LICENSE`` / ``NOTICE`` -- see the licence note below. This directory is NOT under the
  repository's Apache licence and must not be moved out of it.

Images are deliberately NOT imported. They are 50MB of chart screenshots that Claude never
reads -- they decorate a card for a human -- so the index keeps the remote URL and the
dashboard fetches one on first view into a local cache, outside the repository.
"""
import json
import shutil
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "library"

#: The index keeps what the Library lists, searches and links by. Everything else is in the
#: per-item file.
INDICATOR_FIELDS = ("slug", "name", "family", "description", "url", "imageUrl", "author",
                    "date", "chartAdds", "concepts", "related", "plans")
CONCEPT_FIELDS = ("slug", "name", "family", "cluster", "tier", "definition", "aliases",
                  "url", "indicators", "related")

LICENSE_NOTE = """The contents of this directory are NOT covered by the repository's Apache
License 2.0.

The indicator and concept listings, the article text and the Pine Script sources in this
directory are the work of LuxAlgo (https://www.luxalgo.com/library/), reproduced here with
attribution. Each Pine file carries its own licence header:

  * {ncsa} files are licensed CC BY-NC-SA 4.0
    (https://creativecommons.org/licenses/by-nc-sa/4.0/) -- attribution, non-commercial,
    share-alike. Anything derived from them carries the same terms.
  * {mpl} files are licensed MPL-2.0 (https://www.mozilla.org/MPL/2.0/).
  * {unknown} files carry no licence header that could be recognised. Treat them as all
    rights reserved: do not copy from them.

The indicator descriptions, the concept articles and the card images on luxalgo.com carry
no licence statement of their own. They are reproduced, and linked back to, on the same
attribution basis.

opentradingagents is free and open source with no paid tier. Every item links back to its
page on luxalgo.com. Anything here is removed on request: open an issue.

Snapshot taken {date} from {source}.
"""


def main(src: str) -> None:
    src_path = Path(src)
    if not (src_path / "indicators.json").exists():
        sys.exit(f"{src} does not look like a library snapshot (no indicators.json)")
    OUT.mkdir(exist_ok=True)

    counts = {}
    for name, fields in (("indicators", INDICATOR_FIELDS), ("concepts", CONCEPT_FIELDS)):
        records = json.loads((src_path / f"{name}.json").read_text())
        index, folder = [], OUT / name
        folder.mkdir(exist_ok=True)
        for r in records:
            row = {k: r[k] for k in fields if r.get(k) not in (None, "", [], {})}
            article = _article(src_path, name, r)
            if article:
                (folder / f"{r['slug']}.md").write_text(article)
                row["article"] = True
            index.append(row)
        (OUT / f"{name}.json").write_text(json.dumps(index, sort_keys=True) + "\n")
        counts[name] = len(index)

    code_out = OUT / "code"
    code_out.mkdir(exist_ok=True)
    ncsa = mpl = unknown = 0
    for pine in sorted((src_path / "code").glob("*.pine")):
        head = pine.read_text(errors="replace")[:400]
        if "CC BY-NC-SA" in head:
            ncsa += 1
        elif "MPL" in head or "Mozilla Public License" in head:
            mpl += 1
        else:
            # Counted and declared rather than rounded into one of the other two: a file
            # whose terms nobody can read is the one to be careful with.
            unknown += 1
        shutil.copy2(pine, code_out / pine.name)
    counts["code"] = ncsa + mpl + unknown

    readme = (src_path / "README.md").read_text()[:200]
    date = next((w for w in readme.replace("(", " ").replace(")", " ").split()
                 if w.count("-") == 2 and len(w) == 10), "unknown")
    note = LICENSE_NOTE.format(ncsa=ncsa, mpl=mpl, unknown=unknown, date=date,
                               source="https://www.luxalgo.com/library/")
    (OUT / "LICENSE").write_text(note)
    (OUT / "NOTICE").write_text(
        "The library/ directory contains work by LuxAlgo, reproduced with attribution "
        "under the terms in library/LICENSE. It is not covered by this repository's "
        "Apache License 2.0.\n")
    print(json.dumps({"written": str(OUT), **counts, "pine_cc_by_nc_sa": ncsa,
                      "pine_mpl": mpl, "pine_no_licence_header": unknown}, indent=2))


def _article(src_path: Path, name: str, r: dict) -> str:
    """The item's own write-up: a concept's article file, an indicator's inline body."""
    if name == "concepts":
        p = src_path / (r.get("markdown") or "")
        return p.read_text() if r.get("markdown") and p.exists() else ""
    return r.get("body") or ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__.strip().splitlines()[2].strip())
    main(sys.argv[1])
