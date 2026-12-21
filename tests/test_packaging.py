"""An install has to carry everything the dashboard reads, not only the .py files.

The wheel used to hold 30 files: all Python, no page, no scripts, no Library, and not even
`dashboard.providers`, so an installed copy raised ImportError on the first command. Nothing
caught it because the tests always run from a checkout, where every file is simply there.
These check what the install declares rather than building one, which is fast and catches the
only mistake anyone makes here: adding a folder and forgetting to declare it.

ponytail: a string check against pyproject.toml. Python 3.9 has no tomllib and this does not
earn a dependency. Build a real wheel here if the packaging ever gets more complicated than
"list the folder".
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYPROJECT = (REPO / "pyproject.toml").read_text()


def test_every_python_folder_is_declared_as_a_package():
    for folder in sorted((REPO / "dashboard").rglob("*")):
        if not folder.is_dir() or folder.name == "__pycache__":
            continue
        if not any(p.suffix == ".py" for p in folder.iterdir()):
            continue
        dotted = ".".join(folder.relative_to(REPO).parts)
        assert f'"{dotted}"' in PYPROJECT, f"{dotted} would be missing from an install"


def test_the_page_its_scripts_and_the_library_are_declared_as_data():
    # the files a served dashboard reads but setuptools would never guess at
    assert (REPO / "dashboard" / "dashboard.html").exists()
    assert '"dashboard.html", "static/*"' in PYPROJECT
    # the named lists of markets for a pooled backtest are JSON beside the code
    assert list((REPO / "dashboard" / "universes").glob("*.json"))
    assert '"universes/*.json"' in PYPROJECT, "dashboard/universes/*.json would be missing from an install"
    for folder in ("indicators", "concepts", "code"):
        assert (REPO / "library" / folder).is_dir()
        assert f'"library.{folder}"' in PYPROJECT, f"library/{folder} would be missing from an install"
    assert '"*.json", "LICENSE", "NOTICE"' in PYPROJECT   # the index and the licence it ships under
