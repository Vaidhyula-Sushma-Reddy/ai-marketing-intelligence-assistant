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
