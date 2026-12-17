#!/usr/bin/env python3
"""Validate community content.

Standard library only (it reuses the repo's own yaml fallback). It:

* checks the folder layout and the frontmatter/schema of every submission;
* validates each ``pipeline.yaml`` against the minimal proposed schema;
* validates each community library indicator/concept's frontmatter and ``repos.json``;
* scans every file for anything key-like (private keys, API keys, seed phrases) and fails;
* and -- only when code execution is enabled (see below) -- runs ``opentradingagents
  validate`` on each strategy and a costed backtest on the bundled fixture, to prove the
  signal executes end to end.

**Running a submitter's ``signal.py`` executes their code.** That is safe for our own
example under ``tests/fixtures/community`` and runs there in the test suite. For real
submissions under ``community/`` it is opt-in: pass ``--run-code`` or set
``OTA_RUN_COMMUNITY=1`` (CI sets it, on ``pull_request``). Without it, every structural and
secret check still runs; only the execution step is skipped.

Run it::

    python tools/check_community.py                     # checks ./community (no code run)
    OTA_RUN_COMMUNITY=1 python tools/check_community.py  # also runs strategy code
    python tools/check_community.py --root tests/fixtures/community --run-code

Exit code 0 means everything passed; 1 means at least one problem (each is printed).
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / "community"

sys.path.insert(0, str(ROOT))
try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - exercised only without PyYAML
    from dashboard import miniyaml as yaml  # type: ignore

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LIBRARY_FIELDS = ("name", "author", "family", "description", "licence")
REPO_TAGS = {"agents", "engines", "data", "research"}
REPO_FIELDS = ("owner", "name", "author", "tag", "says", "why", "language", "licence")

# High-confidence secret shapes: a match on its own is almost certainly a real credential.
HIGH_CONFIDENCE = [
    ("PEM private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}\b")),
    ("OpenAI/Stripe secret key", re.compile(r"\bsk-[0-9A-Za-z]{20,}\b|\bsk_live_[0-9A-Za-z]{16,}\b")),
    # A Solana-style secret keypair: a JSON array of 48+ small ints (real ones are 64 bytes).
    ("Solana keypair byte array", re.compile(r"\[(?:\s*\d{1,3}\s*,){47,}\s*\d{1,3}\s*\]")),
]
# A long high-entropy value is only a finding when a key-like NAME is on the same line. This
# is what lets a bare sha256 digest or a public key through while a labelled secret fails.
# Substring match (not \b) so "api_secret" and "SECRET_KEY" are caught even next to an
# underscore; deliberately excludes a bare "key" so "public_key"/"pubkey" is not a secret.
CONTEXT_LABEL = re.compile(
    r"(?i)(secret|private|mnemonic|passphrase|keypair|api[_-]?key|apikey"
    r"|access[_-]?key|auth[_-]?token|seed[_-]?phrase|seedphrase|\bseed\b)")
CONTEXT_VALUE = [
    ("labelled hex secret (32+)", re.compile(r"[0-9a-fA-F]{32,}")),
    ("labelled base58 secret (32+)", re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,}")),
]
# A 12+ word run on a line that also names a mnemonic/seed: a BIP39-style recovery phrase.
MNEMONIC = re.compile(r"(?:\b[a-z]{2,}\b[ \t]+){11,}\b[a-z]{2,}\b")
MNEMONIC_LABEL = re.compile(r"(?i)\b(mnemonic|seed[_-]?phrase|recovery[_-]?phrase)\b")
SCAN_SUFFIXES = {".py", ".md", ".yaml", ".yml", ".json", ".csv", ".txt", ".toml", ".cfg", ".ini"}


def scan_line(line):
    """Secret labels found on one line; empty when it is clean. Public to make it testable."""
    s = line.strip()
    hits = [label for label, pat in HIGH_CONFIDENCE if pat.search(s)]
    if CONTEXT_LABEL.search(s):
        hits += [label for label, pat in CONTEXT_VALUE if pat.search(s)]
    if MNEMONIC_LABEL.search(s) and MNEMONIC.search(s):
        hits.append("labelled seed phrase (12+ words)")
    return hits


def read_front_matter(path):
    text = path.read_text()
    if not text.startswith("---"):
        return None, f"{path}: must start with a --- frontmatter block"
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, f"{path}: frontmatter is not closed with ---"
    try:
        return (yaml.safe_load(parts[1]) or {}), None
    except Exception as e:  # noqa: BLE001
        return None, f"{path}: invalid frontmatter: {e}"


def check_strategies(errors, root, run_code):
    base = root / "strategies"
    if not base.exists():
        return
    env = dict(os.environ)
    temp_home = None
    if run_code:
        temp_home = tempfile.mkdtemp(prefix="community-check-home-")
        env["OPENTRADINGAGENTS_HOME"] = temp_home
        env["OPENTRADINGAGENTS_PATH"] = str(base)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    fixture = root / "fixtures" / "sample-1h.csv"
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        name = folder.name
        if "-" not in name:
            errors.append(f"{name}: folder must be named <author>-<name>")
        for required in ("strategy.md", "signal.py", "RESULTS.md"):
            if not (folder / required).exists():
                errors.append(f"{name}: missing {required}")
        md = folder / "strategy.md"
        if not md.exists():
            continue
        meta, err = read_front_matter(md)
        if err:
            errors.append(err)
            continue
        author = meta.get("author")
        if not author or author == "unknown":
            errors.append(f"{name}: strategy.md frontmatter needs author: <github-handle>")
        elif not name.startswith(str(author) + "-"):
            errors.append(f"{name}: folder must start with the author handle, i.e. {author}-...")
        if meta.get("name") != name:
            errors.append(f"{name}: frontmatter name must match the folder name")
        if (folder / "RESULTS.md").exists() and not (folder / "RESULTS.md").read_text().strip():
            errors.append(f"{name}: RESULTS.md is empty")

        if not run_code:
            continue
        if not fixture.exists():
            errors.append(f"{name}: cannot run backtest, missing fixture {fixture}")
            continue
        # runs `opentradingagents validate` (executes the submitter's signal.py)
        r = subprocess.run([sys.executable, "-m", "dashboard.cli", "validate", name],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        if r.returncode != 0:
            errors.append(f"{name}: validate failed: {r.stdout.strip() or r.stderr.strip()}")
            continue
        # runs the backtest WITH costs on the bundled fixture, to prove it executes
        markets = meta.get("markets") or []
        symbol = markets[0] if markets else "BTCUSDT"
        cmd = [sys.executable, "-m", "dashboard.cli", "backtest", name,
               "--symbol", str(symbol), "--data", f"csv:{fixture}",
               "--fee-bps", "10", "--slippage-bps", "5", "--no-record"]
        r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
        if r.returncode != 0:
            errors.append(f"{name}: costed backtest failed to execute: "
                          f"{r.stdout.strip() or r.stderr.strip()}")


def check_pipelines(errors, root):
    base = root / "pipelines"
    if not base.exists():
        return
    required_keys = ("name", "author", "description", "strategies", "markets", "timeframe")
    allowed_keys = set(required_keys) | {"engine", "requires"}
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        name = folder.name
        for required in ("pipeline.yaml", "README.md", "RESULTS.md"):
            if not (folder / required).exists():
                errors.append(f"{name}: missing {required}")
        y = folder / "pipeline.yaml"
        if not y.exists():
            continue
        try:
            spec = yaml.safe_load(y.read_text()) or {}
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: invalid pipeline.yaml: {e}")
            continue
        if not isinstance(spec, dict):
            errors.append(f"{name}: pipeline.yaml must be a mapping")
            continue
        for key in required_keys:
            if key not in spec:
                errors.append(f"{name}: pipeline.yaml missing required key {key!r}")
        unknown = set(spec) - allowed_keys
        if unknown:
            errors.append(f"{name}: pipeline.yaml has unknown keys: {sorted(unknown)}")
        if spec.get("name") != name:
            errors.append(f"{name}: pipeline.yaml name must match the folder name")
        if not NAME_RE.match(str(spec.get("name", ""))):
            errors.append(f"{name}: pipeline name must be lowercase letters, digits and dashes")
        if not str(spec.get("author") or "").strip():
            errors.append(f"{name}: pipeline.yaml needs author: <github-handle>")
        for listkey in ("strategies", "markets"):
            if listkey in spec and not (isinstance(spec[listkey], list) and spec[listkey]):
                errors.append(f"{name}: pipeline.yaml {listkey} must be a non-empty list")
        if "requires" in spec and not isinstance(spec["requires"], list):
            errors.append(f"{name}: pipeline.yaml requires must be a list of issue/PR links")


def check_library(errors, root):
    base = root / "library"
    if not base.exists():
        return
    for kind in ("indicators", "concepts"):
        d = base / kind
        if not d.exists():
            continue
        for md in sorted(d.glob("*.md")):
            meta, err = read_front_matter(md)
            if err:
                errors.append(err)
                continue
            for field in LIBRARY_FIELDS:
                if not str(meta.get(field) or "").strip():
                    errors.append(f"{md.name}: library frontmatter missing {field!r}")
            if "verified" in meta and not isinstance(meta["verified"], bool):
                errors.append(f"{md.name}: verified must be true or false")
    check_repos(errors, base / "repos.json")


def check_repos(errors, path):
    if not path.exists():
        return
    import json
    try:
        rows = json.loads(path.read_text())
    except Exception as e:  # noqa: BLE001
        errors.append(f"{path.name}: invalid JSON: {e}")
        return
    if not isinstance(rows, list):
        errors.append(f"{path.name}: must be a JSON array of repo rows")
        return
    for r in rows:
        if not isinstance(r, dict):
            errors.append(f"{path.name}: each repo must be an object")
            continue
        label = r.get("name", "?")
        for field in REPO_FIELDS:
            if not str(r.get(field) or "").strip():
                errors.append(f"{path.name} [{label}]: missing {field!r}")
        if r.get("tag") not in REPO_TAGS:
            errors.append(f"{path.name} [{label}]: tag must be one of {sorted(REPO_TAGS)}")


def scan_secrets(errors, root):
    if not root.exists():
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        try:
            text = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        try:
            rel = path.relative_to(root)
        except ValueError:
            rel = path
        for lineno, line in enumerate(text.splitlines(), 1):
            for label in scan_line(line):
                errors.append(f"{rel}:{lineno}: possible secret ({label}) -- remove it")


def run_checks(root, run_code):
    errors = []
    check_strategies(errors, root, run_code)
    check_pipelines(errors, root)
    check_library(errors, root)
    scan_secrets(errors, root)
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate community content.")
    parser.add_argument("--root", default=str(DEFAULT_ROOT),
                        help="the community directory to check (default: ./community)")
    parser.add_argument("--run-code", action="store_true",
                        help="execute strategy signal.py (validate + costed backtest). Also "
                             "enabled by OTA_RUN_COMMUNITY=1. Off by default: untrusted code.")
    args = parser.parse_args(argv)
    root = Path(args.root)
    run_code = args.run_code or bool(os.environ.get("OTA_RUN_COMMUNITY"))
    if not root.exists():
        print(f"no community directory at {root}; nothing to check")
        return 0
    errors = run_checks(root, run_code)
    if errors:
        print("community checks FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"community checks passed ({'code executed' if run_code else 'structural only'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
