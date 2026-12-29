"""Two sources for news, once the rule is on: a concern needs two independent sources, or one official one."""
import json
import re
import time

import pytest

from dashboard import cli, news_sources as ns, newsgate, spec, state


def src(text):
    return newsgate.parse_source(text)


A = "https://news.example.com/a | Token delisted | 2026-12-20"
B = "https://another-example.org/b | Delisting confirmed | 2026-12-20"
SEC = "https://www.sec.gov/Archives/edgar/data/1/0001.htm | 8-K | 2026-12-20"


@pytest.fixture
def two():
    ns.set_rule({"min_sources": 2}, source="agent")      # stricter, so an agent may


@pytest.fixture
def gated(built):
    def make(block="true"):
        f = built.path / "strategy.md"
        text = re.sub(r"^news_check:.*\n", "", f.read_text(), flags=re.M)
        f.write_text(text.replace("---\n", f"---\nnews_check: {block}\n", 1))
        return spec.get(built.name)
    return make


def concern(s, sources, decision=None, step="paper", **kw):
    return newsgate.record(s.news_check, s.name, "BTCUSDT", step, "concern", decision, "Delisting on Friday.",
                           [src(x) for x in sources], **kw)


def run(capsys, *argv):
    capsys.readouterr()
    code = 0
    try:
        cli.main(list(argv))
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else None


# ------------------------------------------------------------------ addresses only

@pytest.mark.parametrize("host, site", [("www.news.example.com", "example.com"), ("example.com", "example.com"),
                                        ("a.b.example.co.uk", "example.co.uk"), ("x.example.com.au", "example.com.au")])
def test_registered_site(host, site):
    assert ns.site_of(host) == site


@pytest.mark.parametrize("url", ["https://sec.gov.example.com/filing", "https://sec-gov.net/8k",
                                 "https://secgov.io/x", "https://www.sec.gov-filings.com/x",
                                 "https://xn--sc-gov-9ra.com/x", "https://séc.gov/x"])
def test_an_address_that_only_looks_official_does_not_count(url):
    j = ns.judge({"url": url}, ns.DEFAULT["official"])
    assert not j["counted"] and not j["official"], url
    c = ns.confirm([{"url": url}, {"url": "https://example.com/a"}])
    assert c["confirmed"] is False and c["not_counted"][0]["url"] == url


def test_one_official_source_is_enough():
    c = ns.confirm([src(SEC)])
    assert c["confirmed"] and c["official"] == ["sec.gov"] and c["independent"] == 1
    assert ns.confirm([{"url": "https://www.bls.gov/news.release/x.htm"}])["confirmed"]


def test_two_different_sites_confirm_and_the_same_site_twice_does_not():
    assert ns.confirm([src(A), src(B)])["confirmed"]
    same = ns.confirm([src(A), src("https://www.example.com/other | Same site | 2026-12-20")])
    assert not same["confirmed"] and same["independent"] == 1 and "second independent source" in same["missing"]


def test_two_copies_of_one_wire_story_are_one_source():
    c = ns.confirm([src("https://finance.example.com/x | Story | 2026-12-20 | by Wirenews"),
                    src("https://wirenews.com/x | Story | 2026-12-20")])
    assert c["independent"] == 1 and not c["confirmed"]
    c = ns.confirm([src("https://a-example.com/x | Story | by Wirenews"), src("https://b-example.com/x | by WireNews")])
    assert c["independent"] == 1


@pytest.mark.parametrize("url", ["https://bit.ly/3abc", "https://t.co/xyz", "https://x.com/someone/status/1",
                                 "https://web.archive.org/web/2026/https://example.com", "https://203.0.113.5/news",
                                 "https://news.google.com/articles/abc"])
def test_shorteners_reposts_and_numbers_do_not_count(url):
    j = ns.judge({"url": url}, ns.DEFAULT["official"])
    assert not j["counted"] and j["why"]
    assert not ns.confirm([{"url": url}, src(A)])["confirmed"]


@pytest.mark.parametrize("domain", [d for domains in ns.NOT_A_SOURCE.values() for d in domains])
def test_every_address_of_a_platform_is_no_source(domain):
    for host in (domain, f"m.{domain}", f"a.b.{domain}", domain.upper(), f"{domain}."):
        j = ns.judge({"url": f"https://{host}/story"}, ns.DEFAULT["official"])
        assert not j["counted"] and j["why"], host
    assert not ns.confirm([{"url": f"https://{domain}/a"}, src(A)])["confirmed"]
    with pytest.raises(ValueError, match="never an official source"):
        ns.validate({"official": [domain]})
    assert ns.judge({"url": f"https://not{domain}/x"}, [])["counted"]          # another site that only ends alike


@pytest.mark.parametrize("url", ["https://youtu.be/abc", "https://redd.it/abc", "https://fb.me/abc", "https://fb.watch/abc",
                                 "https://archive.li/abc", "https://archive.md/abc", "https://archive.vn/abc",
                                 "https://archive.fo/abc", "https://x-com.translate.goog/a/status/1?_x_tr_sl=en",
                                 "https://www-reddit-com.translate.goog/r/x", "https://news-example-com.translate.goog/a"])
def test_other_addresses_of_the_same_platforms(url):
    assert not ns.confirm([{"url": url}, src(A)])["confirmed"]


def test_parse_source_takes_a_publisher_and_keeps_the_old_forms():
    assert src("https://e.com/a | Title | 2026-12-20 | by Wire Co") == {
        "url": "https://e.com/a", "title": "Title", "published": "2026-12-20", "publisher": "Wire Co"}
    assert src("https://e.com/a | Title | 2026-12-20") == {
        "url": "https://e.com/a", "title": "Title", "published": "2026-12-20"}
    assert src("https://e.com/a | A | B") == {"url": "https://e.com/a", "title": "A | B"}


def test_the_app_says_it_cannot_judge_content():
    assert "never what it says" in ns.confirm([src(A)])["cannot_judge"]


# ------------------------------------------------------------------ off, the default

def test_by_default_nothing_changes(gated, capsys):
    s = gated()
    assert ns.status()["min_sources"] == 1 and ns.status()["is_default"]
    assert "sources_rule" not in newsgate.brief(s, "BTCUSDT", "paper")
    rec = concern(s, ["https://bit.ly/x"], "wait", recheck_hours=700)
    assert "confirm" not in rec and "confirmed" not in newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    s = gated()
    assert concern(s, [A], "reject")["decision"] == "reject"
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["says"] == \
        "Your agent held it back over the news. Delisting on Friday."
    assert not (state.home() / ns.FILE).exists()


# ------------------------------------------------------------------ the news check with it

def test_one_source_cannot_reject_before_paper(two, gated):
    s = gated()
    with pytest.raises(ValueError, match="not enough to reject.*Missing: a second independent source"):
        concern(s, [A], "reject")
    with pytest.raises(ValueError, match="at most 24 hours"):
        concern(s, [A], "wait", recheck_hours=48)
    rec = concern(s, [A], "wait")
    assert rec["confirm"]["confirmed"] is False and rec["recheck_at"] - rec["at"] == 24 * 3600
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    assert st["state"] == "wait" and not st["ok"] and st["confirmed"] is False
    assert "Not confirmed: it rests on one source." in st["says"]


def test_after_the_day_it_must_be_looked_at_again(two, gated, monkeypatch):
    s = gated()
    concern(s, [A], "wait")
    later = time.time() + 25 * 3600
    monkeypatch.setattr(newsgate.time, "time", lambda: later)
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["state"] == "needed"


def test_one_source_may_go_on_and_is_shown_as_not_confirmed(two, gated):
    s = gated()
    concern(s, [A], "go")
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    assert st["ok"] and st["state"] == "go" and st["confirmed"] is False


def test_two_sources_or_one_official_may_reject(two, gated):
    s = gated()
    assert concern(s, [A, B], "reject")["confirm"]["confirmed"]
    s2 = gated()
    newsgate.answer(s2.news_check, s2.name, "BTCUSDT", "paper", "recheck",
                    about=newsgate.status(s2.news_check, s2.name, "BTCUSDT", "paper")["check"]["id"])
    rec = concern(s2, [SEC], "reject")
    assert rec["confirm"]["official"] == ["sec.gov"]
    st = newsgate.status(s2.news_check, s2.name, "BTCUSDT", "paper")
    assert st["state"] == "rejected" and st["confirmed"] is True and "Not confirmed" not in st["says"]


def test_before_live_one_source_waits_for_the_user_marked(two, gated):
    s = gated()
    newsgate.record(s.news_check, s.name, "BTCUSDT", "paper", "clear", None, "", [src(A)])
    rec = concern(s, [A], step="live")
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "live")
    assert st["state"] == "waiting_user" and not st["ok"] and st["confirmed"] is False
    ans = newsgate.answer(s.news_check, s.name, "BTCUSDT", "live", "go", about=rec["id"])
    assert ans["confirm"]["confirmed"] is False     # the page still shows what the yes rested on
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "live")
    assert st["ok"] and st["confirmed"] is False


def test_with_decide_user_one_source_waits_for_the_user(two, gated):
    s = gated("{decide: user}")
    concern(s, [A])
    assert newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["state"] == "waiting_user"


def test_a_clear_check_is_not_asked_for_two_sources(two, gated):
    s = gated()
    rec = newsgate.record(s.news_check, s.name, "BTCUSDT", "paper", "clear", None, "", [src(A)])
    assert "confirm" not in rec
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    assert st["state"] == "clear" and "confirmed" not in st


def test_old_records_keep_their_meaning(two, gated, strat_home):
    s = gated()
    old = {"id": "old1", "at": int(time.time()), "strategy": s.name, "symbol": "BTCUSDT", "step": "paper",
           "result": "concern", "decision": "reject", "by": "agent", "reason": "Old one-source reject.",
           "sources": [{"url": "https://example.com/a", "title": "a"}]}
    (strat_home / newsgate.FILE).write_text(json.dumps(old) + "\n")
    st = newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")
    assert st["state"] == "rejected" and "confirmed" not in st and "Not confirmed" not in st["says"]
    assert st["says"] == "Your agent held it back over the news. Old one-source reject."


def test_brief_names_the_rule_and_that_text_is_data(two, gated):
    s = gated()
    b = newsgate.brief(s, "BTCUSDT", "paper")["sources_rule"]
    assert b["min_sources"] == 2 and "sec.gov" in b["official"]
    assert any("BREAKING" in x and "proves nothing" in x for x in b["how"])


def test_the_cli_says_what_is_missing(two, gated, capsys):
    s = gated()
    code, out = run(capsys, "news-check", s.name, "--symbol", "BTCUSDT", "--result", "concern",
                    "--decision", "go", "--reason", "A delisting rumour.", "--source", A)
    assert code == 0 and "Missing: a second independent source" in out["missing"]
    code, out = run(capsys, "news-sources", "--check", A, "--check", SEC)
    assert code == 0 and out["confirm"]["confirmed"]


# ------------------------------------------------------------------ the setting

def test_an_agent_may_switch_it_on_and_only_the_person_off(gated, capsys):
    code, out = run(capsys, "news-sources", "--two")
    assert code == 0 and out["news_sources"]["min_sources"] == 2
    with pytest.raises(ValueError, match="dashboard page"):
        ns.set_rule({"min_sources": 1}, source="agent")
    with pytest.raises(ValueError, match="dashboard page"):
        ns.set_rule({"official": ns.DEFAULT["official"] + ["example.com"]}, source="agent")
    code, out = run(capsys, "news-sources", "--remove-official", "https://www.BEA.gov/")
    assert code == 0 and "bea.gov" not in out["news_sources"]["official"]
    code, out = run(capsys, "news-sources", "--remove-official", "bae.gov")
    assert code != 0 and "bae.gov is not on the official list" in out["error"]
    ns.set_rule({"min_sources": 1}, source="dashboard", page=True)
    assert "confirm" not in concern(gated(), [A], "reject")            # as before the rule


def test_nothing_counted_asks_for_two(two, gated):
    c = ns.confirm([{"url": "https://bit.ly/x"}])
    assert not c["confirmed"] and c["independent"] == 0 and "two independent sources" in c["missing"]
    s = gated()
    concern(s, ["https://bit.ly/x"], "go")
    assert "no source of it counts" in newsgate.status(s.news_check, s.name, "BTCUSDT", "paper")["says"]


def test_an_unreadable_rule_needs_two_sources(strat_home):
    for text in ("{bad", "{}", '{"official": []}', "[]"):
        (strat_home / ns.FILE).write_text(text)
        ld = ns.load()
        assert ld["rule"]["min_sources"] == 2 and ld["problem"], text
    with pytest.raises(ValueError):
        ns.set_rule({"min_sources": 2}, source="agent")


@pytest.mark.parametrize("bad", ["https://", "bit.ly", "not a site", "x.com"])
def test_an_official_entry_must_be_a_plain_site(bad):
    with pytest.raises(ValueError):
        ns.validate({"official": [bad]})


def test_routes(api):
    st, body = api("/api/news-sources")
    assert st == 200 and body["min_sources"] == 1
    st, body = api("/api/news-sources", {"min_sources": 2}, page=False)      # stricter: a script may
    assert st == 200 and body["min_sources"] == 2 and body["set_by"] == "script"
    for change in ({"min_sources": 1}, {"official": ["example.com"]}):
        st, body = api("/api/news-sources", change, page=False)
        assert st == 403 and "dashboard page" in body["error"]
    assert api("/api/news-sources", {"min_sources": 3})[0] == 400
    st, body = api("/api/news-sources", {"min_sources": 1})
    assert st == 200 and body["min_sources"] == 1 and body["set_by"] == "dashboard"


# ------------------------------------------------------------------ address tricks (review findings)

@pytest.mark.parametrize("url", [
    "https://evil.example\\.sec.gov/x", "https://evil.example\\@sec.gov/x", "https://sec.gov@evil.example/x",
    "https://user:pw@sec.gov/x", "https://sec.gov:8443/x", "https://sec%2egov/x", "https://%73ec.gov/x",
    "https://sec.gov%00.evil.example/x", "https://[::1]/x", "https://3232235777/x", "https://0x7f.1/x",
    "https://sec .gov/x", "https://sec.gov\t/x", "https://xn--sec-gov.com/x", "ftp://sec.gov/x",
])
def test_address_tricks_count_as_nothing(url):
    j = ns.judge({"url": url}, ns.DEFAULT["official"])
    assert not j["counted"] and not j["official"] and j["why"], url
    assert not ns.confirm([{"url": url}])["confirmed"], url


def test_usual_ports_and_a_trailing_dot_still_count():
    assert ns.judge({"url": "https://www.sec.gov:443/x"}, ns.DEFAULT["official"])["official"]
    assert ns.judge({"url": "http://example.com:80/x"}, ns.DEFAULT["official"])["counted"]
    assert ns.judge({"url": "https://www.sec.gov./x"}, ns.DEFAULT["official"])["official"]


def test_removing_an_official_site_keeps_its_look_alikes_out(capsys):
    code, out = run(capsys, "news-sources", "--remove-official", "sec.gov")
    assert code == 0 and "sec.gov" not in out["news_sources"]["official"]
    assert "sec.gov" in out["news_sources"]["guarded"]
    fake = ns.judge({"url": "https://sec.gov.example.com/x"}, ns.load()["rule"]["official"],
                    ns.guarded(ns.load()["rule"]))
    assert not fake["counted"]
    assert not ns.confirm([{"url": "https://sec.gov.example.com/x"}, src(A)])["confirmed"]
    real = ns.confirm([{"url": "https://www.sec.gov/x"}])          # the real site: an ordinary source now
    assert real["sites"] == ["sec.gov"] and real["official"] == [] and not real["confirmed"]


def test_a_site_the_person_listed_keeps_its_guard_after_removal():
    ns.set_rule({"official": ns.DEFAULT["official"] + ["exchange-notices.example"]}, source="dashboard", page=True)
    ns.set_rule({"official": list(ns.DEFAULT["official"])}, source="agent")    # stricter: allowed
    rule = ns.load()["rule"]
    assert "exchange-notices.example" not in rule["official"]
    assert "exchange-notices.example" in ns.guarded(rule)
    assert not ns.confirm([{"url": "https://exchange-notices.example.evil.example/x"}, src(A)])["confirmed"]
