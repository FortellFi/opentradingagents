"""The Library: ingredients to build a strategy from, and the terms they come under."""
import pytest

from dashboard import library


@pytest.fixture(autouse=True)
def _installed():
    if not library.available():
        pytest.skip("library/ is not installed in this checkout")


def test_everything_ships_and_the_order_is_what_people_use():
    """1,657 items would be noise to a human and coverage to an agent, so all of it ships
    and popularity orders it. Searching is the curation; there is no hand-picked list."""
    s = library.summary()
    assert s["indicators"] > 800 and s["concepts"] > 700
    top = library.search(limit=10)["items"]
    adds = [i["chart_adds"] or 0 for i in top]
    assert adds == sorted(adds, reverse=True)
    assert adds[0] > 1000


def test_an_item_credits_luxalgo_and_links_back():
    """Every row is someone else's work, shown on that basis. The credit and the link are
    not decoration."""
    item = library.search(limit=1)["items"][0]
    assert item["by"]
    assert item["url"].startswith("https://www.luxalgo.com/library/")
    assert library.summary()["licence"].startswith("see library/LICENSE")


def test_search_reaches_names_descriptions_and_linked_concepts():
    assert library.search(q="vwap")["total"] > 5
    assert library.search(kind="concepts", q="order block")["total"] >= 3
    assert library.search(q="zzzznothing")["total"] == 0


def test_families_group_the_whole_set():
    fams = library.families()
    assert sum(f["count"] for f in fams) == library.summary()["indicators"]
    assert fams[0]["count"] >= fams[-1]["count"]
    only = library.search(family=fams[0]["family"], limit=5)
    assert all(i["family"] == fams[0]["family"] for i in only["items"])


def test_sorting_by_name_and_date_works():
    names = [i["name"].lower() for i in library.search(sort="name", limit=5)["items"]]
    assert names == sorted(names)
    with pytest.raises(ValueError, match="sort must be"):
        library.search(sort="vibes")


def test_an_article_is_read_only_when_an_item_is_opened():
    """The index holds no article text, so listing 1,657 things does not parse 15MB."""
    card = library.search(kind="concepts", q="value area", limit=1)["items"][0]
    assert "article" not in card
    full = library.get("concepts", card["slug"])
    assert len(full["article"]) > 500


def test_pine_source_carries_its_licence_so_nobody_copies_it_blind():
    """Claude writes from the technique an article describes, which is public method. The
    code is here for reference and its terms travel with it."""
    item = library.get("indicators", "value-area-reversion-signals")
    assert item["code_licence"] == "MPL-2.0"
    assert "Mozilla Public License" in item["code"][:300]
    # the restrictive majority is labelled too, and 82 files whose terms cannot be read are
    # labelled as such rather than quietly assumed to be permissive
    share = library.get("indicators", "1-2-3-reversal")
    assert share["code_licence"] == "CC BY-NC-SA 4.0"
    assert share["by"] == "LuxAlgo"


def test_an_indicator_resolves_its_concepts_and_related_for_the_map():
    """The detail page draws a relationship map from the data, so opening an indicator has to
    carry the concepts it implements (with their slug and the primary flag) and its related
    indicators resolved to names, not bare slugs a user cannot read."""
    item = library.get("indicators", "1-2-3-reversal")
    assert any(c["slug"] == "1-2-3-reversal" and c.get("primary") for c in item["concepts"])
    assert item["related_items"], "related indicators were not resolved"
    for n in item["related_items"]:
        assert n["slug"] and n["name"] and n["name"] != n["slug"]   # a readable name, not the slug
        assert n["kind"] == "indicators"


def test_a_concept_resolves_the_indicators_that_implement_it():
    """The reverse list: a concept page shows the tools that use it, ordered or sized by how
    many people use each, so the node needs the name, popularity and the image path."""
    item = library.get("concepts", "value-area")
    assert item["cluster"]                      # family -> cluster -> tier breadcrumb
    assert "tier" in item                       # some concepts have no tier; the key is still there
    assert item["implemented_by"], "no implementing indicators resolved"
    first = item["implemented_by"][0]
    assert first["name"] and first["kind"] == "indicators"
    assert "chart_adds" in first and "image" in first
    for n in item["related_items"]:
        assert n["kind"] == "concepts" and n["name"]


def test_a_stale_cross_link_still_renders_rather_than_vanishing():
    """A related slug that no longer resolves keeps its slug as a readable name instead of
    dropping the node, so the map never silently loses an edge."""
    n = library._node("indicators", "no-such-indicator-xyz")
    assert n["slug"] == "no-such-indicator-xyz"
    assert n["name"] == "no such indicator xyz" and n["image"] is None


def test_images_are_not_in_the_repository():
    """856 screenshots are 50MB that no strategy is ever written from. The card points at a
    fetch-on-view endpoint instead."""
    from pathlib import Path
    assert not (library.DIR / "images").exists()
    card = library.search(limit=1)["items"][0]
    assert card["image"].startswith("/api/library/image?")


def test_asking_for_something_that_is_not_there_says_so():
    with pytest.raises(ValueError, match="no indicator called"):
        library.get("indicators", "no-such-thing")
    with pytest.raises(ValueError, match="kind must be one of"):
        library.search(kind="strategies")


def test_the_library_is_not_a_list_of_strategies():
    """You cannot trade VWAP. Nothing here is tradeable until entry, exit and risk rules are
    written around it, and calling it a strategy would fill the Backtest step with rows that
    cannot be tested."""
    assert "strategies" not in library.KINDS
    assert library.KINDS == ("indicators", "concepts", "repos")


def test_the_repos_are_this_repositorys_own_list():
    """Not scraped and not a licence question: a name, a link and a sentence about somebody
    else's public project. Every one is somewhere a reader might actually want to go."""
    rows = library.search(kind="repos", limit=100)["items"]
    assert len(rows) >= 12
    for r in rows:
        assert r["url"].startswith("https://github.com/")
        assert r["owner"] and r["name"] and r["says"] and r["why"]
        assert r["language"] and r["licence"]
        assert r["family"] in library.REPO_TAGS


def test_repos_are_grouped_by_what_they_are_for():
    """"Useful" is not a reason to click. Somebody is looking for an engine, or data, or a
    method, or an agent."""
    tags = {t["family"]: t["count"] for t in library.repo_tags()}
    assert set(tags) == set(library.REPO_TAGS)
    assert all(n > 0 for n in tags.values())
    assert sum(tags.values()) == library.summary()["repos"]


def test_a_repo_can_be_searched_by_what_it_is_written_in():
    assert library.search(kind="repos", q="rust")["total"] >= 1
    assert library.search(kind="repos", q="freqtrade")["total"] == 1
    assert library.search(kind="repos", q="zzzznothing")["total"] == 0


def test_repos_are_ordered_by_github_stars():
    """Alphabetical put binance-skills-hub above ccxt. Stars are the repos' chartAdds."""
    rows = library.search(kind="repos", limit=100)["items"]
    stars = [r["stars"] for r in rows]
    assert all(s and s > 0 for s in stars)
    assert stars == sorted(stars, reverse=True)


def test_image_urls_with_spaces_are_encoded_before_fetching():
    """84 library images live at S3 keys with spaces; fetched raw they fail and the card
    shows a broken image."""
    from dashboard import library
    u = "https://luxalgo-images-production.s3.us-east-1.amazonaws.com/Screenshot 2026-07-03 at 10.31.03 AM.png"
    assert library.safe_url(u) == ("https://luxalgo-images-production.s3.us-east-1.amazonaws.com/"
                                   "Screenshot%202026-07-03%20at%2010.31.03%20AM.png")
    already = "https://x.s3.amazonaws.com/a%20b.png?v=1"
    assert library.safe_url(already) == already
