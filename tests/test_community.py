"""Community checks run under pytest too.

The example of each type lives under ``tests/fixtures/community`` (our own code), so the
suite can validate and backtest it without running anybody else's ``signal.py``. Executing a
real submission under ``community/`` is opt-in (``OTA_RUN_COMMUNITY=1``), matching the
checker and the CI workflow.
"""
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "tools" / "check_community.py"
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "community"
COMMUNITY = ROOT / "community"
RUN_COMMUNITY = bool(os.environ.get("OTA_RUN_COMMUNITY"))


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_community", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ----------------------------------------------------------------- the checker on fixtures

def test_fixture_examples_pass_all_checks():
    """Our own example of each type passes layout, frontmatter, schema, the secret scan, and
    -- because it is our code -- validate and a costed backtest."""
    cc = _load_checker()
    errors = cc.run_checks(FIXTURE_ROOT, run_code=True)
    assert errors == [], errors


def test_shipped_community_passes_structurally():
    """Whatever community/ holds (READMEs and the schema at first, real submissions once they
    are merged) passes the structural checks with no code run. Examples live in
    tests/fixtures/community, and the Library reads only community/library, so a strategy
    folder here never reaches a user's Library by itself."""
    cc = _load_checker()
    errors = cc.run_checks(COMMUNITY, run_code=False)
    assert errors == [], errors


@pytest.mark.skipif(not RUN_COMMUNITY, reason="set OTA_RUN_COMMUNITY=1 to run submitters' code")
def test_real_community_submissions_execute():
    """Opt-in: runs real submitters' signal.py. CI sets OTA_RUN_COMMUNITY on pull_request."""
    cc = _load_checker()
    errors = cc.run_checks(COMMUNITY, run_code=True)
    assert errors == [], errors


def test_every_fixture_strategy_has_results():
    for folder in sorted((FIXTURE_ROOT / "strategies").iterdir()):
        if folder.is_dir():
            results = folder / "RESULTS.md"
            assert results.exists() and results.read_text().strip(), f"{folder.name}: RESULTS.md"


# ----------------------------------------------------------------- the secret scanner

def test_the_secret_scan_is_a_real_gate(tmp_path):
    """A planted key makes the scan fail, and it writes only into tmp_path, never the repo."""
    cc = _load_checker()
    (tmp_path / "leak.py").write_text('aws_key = "AKIAABCDEFGHIJKLMNOP"\n')
    errors = []
    cc.scan_secrets(errors, tmp_path)
    assert any("possible secret" in e for e in errors), errors


def test_secret_scan_lets_benign_hashes_and_public_keys_through(tmp_path):
    """A sha256 digest and a public key are not secrets; a labelled private key is."""
    cc = _load_checker()
    benign = tmp_path / "benign.md"
    benign.write_text(
        "sha256 digest: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855\n"
        "public_key = 7S3P4HxJpyyigGzodYwHtCxZyUQe9JiBMHyRWXArAaKv\n"
        "pubkey: 9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin\n")
    errors = []
    cc.scan_secrets(errors, tmp_path)
    assert errors == [], errors
    # a labelled high-entropy value, on the other hand, must fail
    bad = tmp_path / "bad.py"
    # built at run time so no secret-shaped literal ever sits in the repository (secret scanners
    # such as GitGuardian flag a literal even when it is an obvious test value)
    fake = "".join("0123456789abcdef"[(i * 7 + 3) % 16] for i in range(64))
    bad.write_text(f'api_secret = "{fake}"\n')
    errors = []
    cc.scan_secrets(errors, tmp_path)
    assert any("possible secret" in e for e in errors), errors


def test_scan_line_mnemonic_needs_context():
    cc = _load_checker()
    words = "legal winner thank year wave sausage worth useful legal winner thank yellow"
    assert cc.scan_line(f"a plain english sentence with {words} and more words here") == []
    assert cc.scan_line(f'mnemonic = "{words}"'), "a labelled 12-word mnemonic should hit"


# ----------------------------------------------------------------- loader records bad files

def test_malformed_community_frontmatter_is_recorded(tmp_path, monkeypatch):
    """A malformed community file is not silently skipped: the loader records it (and warns)
    so library.summary() and check_community.py agree on what is broken."""
    from dashboard import library
    kinds_dir = tmp_path / "indicators"
    kinds_dir.mkdir()
    (kinds_dir / "good.md").write_text("---\nname: Good\nauthor: x\nfamily: trend\n"
                                       "description: ok\nlicence: CC-BY-4.0\n---\nbody\n")
    (kinds_dir / "broken.md").write_text("no frontmatter at all\n")
    monkeypatch.setattr(library, "COMMUNITY_DIR", tmp_path)
    monkeypatch.setattr(library, "_cache", {})
    monkeypatch.setattr(library, "_community_errors", [])
    rows = library.load("indicators")
    slugs = [r["slug"] for r in rows if r.get("source") == "community"]
    assert "good" in slugs and "broken" not in slugs
    errs = library.community_errors()
    assert any("broken.md" in e for e in errs), errs
    assert any("broken.md" in e for e in library.summary()["community_errors"])
