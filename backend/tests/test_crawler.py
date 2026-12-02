import asyncio

from backend.app.crawler import site_crawler
from backend.app.crawler.site_crawler import crawl_website
from backend.tests.conftest import BASE, FakeSite, html_page


def crawl(monkeypatch, site, max_pages=20):
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())
    return asyncio.run(crawl_website(BASE + "/", max_pages=max_pages))


def page_urls(result):
    return [page["url"] for page in result["pages"]]


def test_redirect_to_known_page_is_not_crawled_twice(monkeypatch):
    # Regression (bug #1): /old redirects to /about. /about was analysed
    # twice, which doubled its issues in the report, score and action list.
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/about">About</a><a href="/old">Old</a>')),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
        "/old": ("redirect", "/about"),
    })

    result = crawl(monkeypatch, site)

    assert sorted(page_urls(result)) == [BASE + "/", BASE + "/about"]
