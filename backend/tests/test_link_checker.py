import asyncio

from backend.app.crawler import link_checker
from backend.app.crawler.link_checker import check_internal_links
from backend.tests.conftest import BASE, FakeSite


def check(site, paths, source="/"):
    async def run():
        async with site.client() as client:
            return await check_internal_links(
                [BASE + path for path in paths], BASE + source, client=client
            )
    return asyncio.run(run())


def test_404_and_500_reported_with_source_page():
    site = FakeSite({"/ok": ("html", "fine"), "/error": ("status", 500)})

    result = check(site, ["/ok", "/missing", "/error"], source="/pricing")

    broken = {link["url"]: link for link in result["broken_links"]}
    assert set(broken) == {BASE + "/missing", BASE + "/error"}
    assert broken[BASE + "/missing"]["status_code"] == 404
    assert broken[BASE + "/error"]["status_code"] == 500
    assert broken[BASE + "/missing"]["source_page"] == BASE + "/pricing"


def test_link_checks_send_our_user_agent(monkeypatch):
    # Regression (bug #3): link checks used the default python-httpx agent,
    # so sites that block it showed working pages as 403 "broken".
    site = FakeSite({"/strict": ("html", "fine")}, blocked_agents=("python-httpx",))
    # No client passed in: the checker must build one with our User-Agent.
    monkeypatch.setattr(link_checker, "make_client", lambda timeout: site.client())

    result = asyncio.run(check_internal_links([BASE + "/strict"], BASE + "/"))

    assert result["broken_links"] == []
    assert site.requests[0].headers["user-agent"].startswith("AIMarketingSEOAuditBot")


def test_429_is_unverified_not_broken(monkeypatch):
    # Regression (bug #4): HTTP 429 means "slow down", not "page is broken".
    monkeypatch.setattr(link_checker, "RATE_LIMIT_RETRY_SECONDS", 0)
    site = FakeSite({"/busy": ("status", 429)})

    result = check(site, ["/busy"])

    assert result["broken_links"] == []
    assert result["unverified_links"][0]["url"] == BASE + "/busy"
    assert "429" in result["unverified_links"][0]["reason"]
    # It waited and retried once before giving up.
    assert site.fetched_paths() == ["/busy", "/busy"]


def test_same_link_on_page_is_checked_once():
    site = FakeSite({})

    result = check(site, ["/missing", "/missing", "/missing"])

    assert len(result["broken_links"]) == 1
    assert site.fetched_paths() == ["/missing"]


def test_links_not_checked_before_deadline_are_unverified():
    # Edge case: hundreds of slow links on one page. Checks still running
    # at the deadline are stopped and reported, not left to time out the
    # whole audit.
    site = FakeSite({"/fast": ("html", "ok"), "/slow": ("slow", 5)})

    async def run():
        async with site.client() as client:
            deadline = asyncio.get_running_loop().time() + 0.3
            return await check_internal_links(
                [BASE + "/fast", BASE + "/slow"], BASE + "/", client=client, deadline=deadline
            )

    result = asyncio.run(run())

    assert result["broken_links"] == []
    assert [link["url"] for link in result["unverified_links"]] == [BASE + "/slow"]
    assert "time limit" in result["unverified_links"][0]["reason"]


def test_unverified_links_say_whether_they_are_file_downloads(monkeypatch):
    # The web page sums up unchecked downloads in one line instead of
    # listing thousands of .tgz files (seen on python.org).
    monkeypatch.setattr(link_checker, "RATE_LIMIT_RETRY_SECONDS", 0)
    site = FakeSite({"/busy": ("status", 429), "/ftp/Python-3.13.1.tgz": ("status", 429)})

    result = check(site, ["/busy", "/ftp/Python-3.13.1.tgz"])

    flags = {link["url"]: link["file_download"] for link in result["unverified_links"]}
    assert flags == {BASE + "/busy": False, BASE + "/ftp/Python-3.13.1.tgz": True}
