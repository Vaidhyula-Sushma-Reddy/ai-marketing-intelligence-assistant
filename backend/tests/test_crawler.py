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


def test_http_and_https_copies_of_a_page_are_audited_once(monkeypatch):
    # Regression: on quotes.toscrape.com, /author/x redirects to
    # http://.../author/x/, whose links then point to http:// pages.
    # The http:// copies of "/" and "/login" were audited a second time.
    http_base = BASE.replace("https://", "http://")
    nav = '<a href="/">Home</a><a href="/login">Login</a>'
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1>' + nav + '<a href="/author/ada">Ada</a>')),
        "/login": ("html", html_page("Log in to your Acme Widgets account", "<h1>Log in</h1>" + nav)),
        "/author/ada": ("redirect", http_base + "/author/ada/"),
        "/author/ada/": ("html", html_page("Ada Lovelace - Acme Widgets authors", "<h1>Ada</h1>" + nav)),
    })

    result = crawl(monkeypatch, site)

    assert page_urls(result) == [BASE + "/", BASE + "/login", http_base + "/author/ada/"]


def test_link_redirecting_to_another_website_is_not_audited(monkeypatch):
    # Seen on crawler-test.com: a link on the site redirected to lumar.io,
    # which was audited as one of the site's pages, and its links checked
    # as the site's internal links.
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/about">About</a><a href="/partner">Partner</a>')),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
        "/partner": ("redirect", "https://partner.example/"),
    })
    other_site = FakeSite({
        "/": ("html", html_page("Partner Co - another website entirely", '<h1>Partner</h1><a href="/gone">x</a>')),
    })
    # One fake network for both websites, by host name.
    import httpx
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: (other_site if request.url.host == "partner.example" else site).handler(request)),
        follow_redirects=True,
    ))

    result = asyncio.run(crawl_website(BASE + "/", max_pages=20))

    assert page_urls(result) == [BASE + "/", BASE + "/about"]
    assert result["broken_links"] == []
    assert "/gone" not in other_site.fetched_paths()


def test_broken_links_and_files_are_not_crawled_as_pages(monkeypatch):
    # Regression (bug #8): broken links and the PDF were queued as pages.
    # Each used a slot of the max_pages budget and was reported twice
    # (as a broken link AND as a crawl error).
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/missing">x</a><a href="/error">x</a>'
            '<a href="/guide.pdf">x</a><a href="/about">x</a>')),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
        "/error": ("status", 500),
        "/guide.pdf": ("file", "application/pdf"),
    })

    result = crawl(monkeypatch, site)

    assert sorted(page_urls(result)) == [BASE + "/", BASE + "/about"]
    assert {link["url"] for link in result["broken_links"]} == {BASE + "/missing", BASE + "/error"}
    assert result["errors"] == []
    # Each link is requested once by the checker; only real pages are fetched again.
    assert site.fetched_paths().count("/missing") == 1
    assert site.fetched_paths().count("/guide.pdf") == 1


def test_max_pages_limit_is_respected(monkeypatch):
    links = "".join(f'<a href="/p{i}">x</a>' for i in range(10))
    routes = {"/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone", links))}
    for i in range(10):
        routes[f"/p{i}"] = ("html", html_page(f"Product page number {i} at Acme Widgets", "<h1>P</h1>"))

    result = crawl(monkeypatch, FakeSite(routes), max_pages=3)

    assert result["pages_crawled"] == 3


def test_www_and_bare_domain_are_the_same_site():
    from backend.app.analyzers.link_analyzer import extract_internal_links

    links = extract_internal_links(
        '<a href="https://example.com/a">a</a><a href="https://other.com/b">b</a>',
        "https://www.example.com/",
    )

    assert links == ["https://example.com/a"]


def test_start_url_redirecting_to_another_domain_is_followed(monkeypatch):
    # Edge case: the typed address redirects to a different domain
    # (like twitter.com -> x.com). Links on the new domain must still count
    # as internal; before, only the first page was crawled.
    site = FakeSite({
        "/": ("redirect", "https://newbrand.example/home"),
        "/home": ("html", html_page(
            "New Brand - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/pricing">Pricing</a>')),
        "/pricing": ("html", html_page("New Brand pricing plans for every team size", "<h1>Pricing</h1>")),
    })

    result = crawl(monkeypatch, site)

    assert page_urls(result) == ["https://newbrand.example/home", "https://newbrand.example/pricing"]


def test_tracking_links_and_canonical_duplicates_are_audited_once(monkeypatch):
    # Regression (seen on youtube.com): /x, /intl/x and /x?utm_campaign=...
    # were audited as 3 pages, inflating every finding for that page.
    guide = (
        '<html><head><title>The Acme Widgets guide to smart homes</title>'
        '<link rel="canonical" href="https://shop.example/guide"></head>'
        '<body><h1>Guide</h1></body></html>'
    )
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/guide?utm_source=nav&utm_medium=menu">a</a>'
            '<a href="/intl/en/guide">b</a><a href="/guide">c</a>')),
        "/guide": ("html", guide),
        "/intl/en/guide": ("html", guide),
    })

    result = crawl(monkeypatch, site)

    assert page_urls(result) == [BASE + "/", BASE + "/guide"]
    assert result["duplicates_skipped"] == [
        {"url": BASE + "/intl/en/guide", "canonical_url": BASE + "/guide"}
    ]


def test_tracking_parameters_are_removed_but_real_ones_kept():
    from backend.app.analyzers.link_analyzer import clean_url

    assert clean_url("https://a.com/p?utm_source=x&id=7&gclid=abc#top") == "https://a.com/p?id=7"


def test_duplicate_found_before_its_canonical_is_still_audited_once(monkeypatch):
    guide = (
        '<html><head><title>The Acme Widgets guide to smart homes</title>'
        '<link rel="canonical" href="/guide"></head><body><h1>Guide</h1></body></html>'
    )
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/intl/en/guide">b</a><a href="/guide">c</a>')),
        "/guide": ("html", guide),
        "/intl/en/guide": ("html", guide),
    })

    result = crawl(monkeypatch, site)

    assert page_urls(result) == [BASE + "/", BASE + "/intl/en/guide"]
    assert site.fetched_paths().count("/guide") == 1   # link check only, not re-crawled


def test_time_budget_returns_partial_results_instead_of_failing(monkeypatch):
    # Seen on youtube.com: a slow crawl hit the API's hard timeout and the
    # user got an error with no results. Now the crawl stops at its time
    # budget and returns what it found, marked stopped_early.
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/about">a</a>')),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", time_budget=0))

    assert result["pages_crawled"] == 1          # the first page is always audited
    assert result["stopped_early"] is True


def test_one_page_with_many_slow_links_does_not_use_the_whole_budget(monkeypatch):
    # Seen in an end-to-end run: a homepage with 200 slow links used all
    # 60 seconds, so the fast /about page was never audited.
    slow_links = "".join(f'<a href="/slow{i}">s</a>' for i in range(3))
    routes = {
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/about">a</a>' + slow_links)),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
    }
    for i in range(3):
        routes[f"/slow{i}"] = ("slow", 5)
    site = FakeSite(routes)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", time_budget=2))

    assert page_urls(result) == [BASE + "/", BASE + "/about"]
    # Still unchecked after the retry pass: the audit ran out of time.
    assert len(result["unverified_links"]) == 3
    assert result["stopped_early"] is True


def test_links_skipped_by_a_page_time_share_are_retried_with_time_left(monkeypatch):
    # Seen on basecamp.com through a slow proxy: the homepage's link-check
    # share ran out and 27 links were reported "not checked", although the
    # whole audit finished well inside its time budget.
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/slow-but-fine.pdf">s</a>')),
        "/slow-but-fine.pdf": ("slow_file", 1.0),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    # The 1-second link is checked after the crawl, within the 3 s budget.
    result = asyncio.run(crawl_website(BASE + "/", time_budget=3))

    assert result["unverified_links"] == []
    assert result["broken_links"] == []
    assert result["stopped_early"] is False


def test_link_that_timed_out_once_is_retried_before_reporting(monkeypatch):
    # Seen on basecamp.com: /about answered slowly once; the cached timeout
    # was reported as "No response within 5 seconds" on all 20 pages.
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/brochure.pdf">a</a>')),
        "/brochure.pdf": ("timeout_once", None),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", time_budget=5))

    assert result["unverified_links"] == []
    assert site.fetched_paths().count("/brochure.pdf") == 2   # timed out, then retried


def test_crawler_reports_progress_before_each_page(monkeypatch):
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/about">a</a>')),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())
    events = []

    async def collect(event):
        events.append(event)

    asyncio.run(crawl_website(BASE + "/", on_progress=collect))

    crawling = [(e["url"], e["pages_done"]) for e in events if e["stage"] == "crawling"]
    assert crawling == [(BASE + "/", 0), (BASE + "/about", 1)]

    # The finished pages are sent before the link checks start, so the web
    # page can show them without waiting.
    pages_done = [e for e in events if e["stage"] == "pages_done"]
    assert len(pages_done) == 1
    assert [page["url"] for page in pages_done[0]["pages"]] == [BASE + "/", BASE + "/about"]
    stages = [e["stage"] for e in events]
    assert stages.index("pages_done") < len(stages) and "crawling" not in stages[stages.index("pages_done"):]


def test_file_downloads_do_not_block_crawling_pages(monkeypatch):
    # Seen on python.org: /downloads/source/ links to thousands of .tgz files.
    # Checking them first used the time budget, so only 13 pages were audited
    # and 2,936 links were left unchecked.
    files = "".join(f'<a href="/ftp/Python-3.{i}.tgz">f</a>' for i in range(30))
    routes = {
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                "<h1>Home</h1>" + files + '<a href="/a">a</a><a href="/b">b</a>')),
        "/a": ("html", html_page("Acme Widgets page A about smart home sensors", "<h1>A</h1>")),
        "/b": ("html", html_page("Acme Widgets page B about smart home plugs", "<h1>B</h1>")),
    }
    for i in range(30):
        routes[f"/ftp/Python-3.{i}.tgz"] = ("slow_file", 0.5)
    site = FakeSite(routes)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    # 30 slow files ahead of /a and /b in the page: before the fix the
    # homepage's 1-second share ran out on files and /a, /b were never crawled.
    result = asyncio.run(crawl_website(BASE + "/", time_budget=4))

    assert page_urls(result) == [BASE + "/", BASE + "/a", BASE + "/b"]
    # The files are still checked, after the crawl, with the time left.
    assert result["unverified_links"] == []
    assert sum(path.endswith(".tgz") for path in site.fetched_paths()) == 30


def test_without_a_time_budget_every_page_and_link_is_checked(monkeypatch):
    # time_budget=None: no time limit. A slow link is waited for (up to its own
    # request timeout) instead of being left unchecked.
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/slow">s</a><a href="/about">a</a>')),
        "/slow": ("slow", 1.0),
        "/about": ("html", html_page("About Acme Widgets and the team behind it", "<h1>About</h1>")),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", time_budget=None))

    assert result["time_budget_seconds"] is None
    assert result["stopped_early"] is False
    assert result["unverified_links"] == []
    assert BASE + "/about" in page_urls(result)


def test_pages_are_crawled_before_links_are_checked_on_a_slow_network(monkeypatch):
    # Seen on python.org through a campus proxy: every page's ~150 links
    # were checked before the next page was crawled, so the 60 s budget ran
    # out after 12-13 pages. Now the pages are fetched first and the links
    # are checked with the time that is left.
    nav = '<a href="/a">a</a><a href="/b">b</a>'
    footer = "".join(f'<a href="/x{i}">x</a>' for i in range(40))
    routes = {"/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                      "<h1>Home</h1>" + nav + footer))}
    for path in ["/a", "/b"] + [f"/x{i}" for i in range(40)]:
        routes[path] = ("html", html_page("Acme Widgets page about smart home products", "<h1>P</h1>"))
    site = FakeSite(routes, latency=0.2)          # every request takes 0.2 s
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", max_pages=3, time_budget=1.0))

    # Checking 42 links first (0.2 s each, 10 at a time) would have used the
    # whole second on the homepage alone.
    assert page_urls(result) == [BASE + "/", BASE + "/a", BASE + "/b"]


def test_page_link_rate_limited_during_the_crawl_is_retried(monkeypatch):
    # A 429 while crawling must not be cached as the final answer: the link
    # check waits and retries it once, as for any other link.
    from backend.app.crawler import link_checker
    monkeypatch.setattr(link_checker, "RATE_LIMIT_RETRY_SECONDS", 0)
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/busy">b</a>')),
        "/busy": ("status", 429),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/"))

    assert result["broken_links"] == []
    assert "429" in result["unverified_links"][0]["reason"]
    assert site.fetched_paths().count("/busy") == 3   # crawl, link check, retry
    assert result["errors"] == []


def test_a_slow_page_does_not_hold_up_the_others(monkeypatch):
    # Pages were fetched in fixed groups and each group waited for its
    # slowest page. Now each finished page is analysed and reported at once.
    site = FakeSite({
        "/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                '<h1>Home</h1><a href="/slow">s</a><a href="/a">a</a><a href="/b">b</a>')),
        "/slow": ("slow", 1.0),
        "/a": ("html", html_page("Acme Widgets page A about smart home sensors", "<h1>A</h1>")),
        "/b": ("html", html_page("Acme Widgets page B about smart home plugs", "<h1>B</h1>")),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())
    finished = []

    async def collect(event):
        if event["stage"] == "page_done":
            finished.append(event["page"]["url"])

    result = asyncio.run(crawl_website(BASE + "/", on_progress=collect))

    # /a and /b are reported before the slow page that was found first...
    assert finished == [BASE + "/", BASE + "/a", BASE + "/b", BASE + "/slow"]
    # ...but the final list keeps the order the pages were found in.
    assert page_urls(result) == [BASE + "/", BASE + "/slow", BASE + "/a", BASE + "/b"]


def test_duplicate_keeps_the_page_found_first_even_if_it_answers_last(monkeypatch):
    # Pages are fetched at the same time. /guide is found first but answers
    # last; its copy /intl/en/guide is audited first. The result must still
    # keep /guide (found first), whatever the timing.
    guide = (
        '<html><head><title>The Acme Widgets guide to smart homes</title>'
        '<link rel="canonical" href="/guide"></head><body><h1>Guide</h1></body></html>'
    )
    site = FakeSite({
        "/": ("html", html_page(
            "Acme Widgets - Smart Home Products for Everyone",
            '<h1>Home</h1><a href="/guide">a</a><a href="/intl/en/guide">b</a>')),
        "/guide": ("slow_html", (0.3, guide)),
        "/intl/en/guide": ("html", guide),
    })
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/"))

    assert page_urls(result) == [BASE + "/", BASE + "/guide"]
    assert result["duplicates_skipped"] == [{"url": BASE + "/intl/en/guide", "canonical_url": BASE + "/guide"}]


def many_pages_site(count, latency=0.0, files_per_page=0):
    links = "".join(f'<a href="/p{i}">p</a>' for i in range(count))
    routes = {"/": ("html", html_page("Acme Widgets - Smart Home Products for Everyone",
                                      "<h1>Home</h1>" + links))}
    for i in range(count):
        files = "".join(f'<a href="/files/p{i}-{j}.tgz">f</a>' for j in range(files_per_page))
        routes[f"/p{i}"] = ("html", html_page(f"Acme Widgets product page number {i}", "<h1>P</h1>" + files))
        for j in range(files_per_page):
            routes[f"/files/p{i}-{j}.tgz"] = ("file", "application/gzip")
    return FakeSite(routes, latency=latency)


def test_crawls_beyond_the_base_pages_up_to_the_page_limit(monkeypatch):
    # The base pages come first; with time left the crawl continues up to
    # max_pages, and says so when more pages were waiting.
    site = many_pages_site(40)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    result = asyncio.run(crawl_website(BASE + "/", base_pages=5, max_pages=25))

    assert result["pages_crawled"] == 25
    assert result["page_limit_reached"] is True
    assert result["stopped_early"] is False


def test_small_site_finishes_without_using_the_time_budget(monkeypatch):
    import time
    site = many_pages_site(3)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    started = time.monotonic()
    result = asyncio.run(crawl_website(BASE + "/", time_budget=120))

    assert result["pages_crawled"] == 4
    assert result["page_limit_reached"] is False
    assert time.monotonic() - started < 2      # done, not waiting for 120 s


def test_no_link_checks_until_the_base_pages_are_crawled(monkeypatch):
    # The base pages get the network to themselves.
    site = many_pages_site(4, files_per_page=3)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())

    asyncio.run(crawl_website(BASE + "/", base_pages=5))

    paths = site.fetched_paths()
    first_file = min(i for i, p in enumerate(paths) if p.endswith(".tgz"))
    last_page = max(i for i, p in enumerate(paths) if not p.endswith(".tgz"))
    assert last_page < first_file


def test_after_the_base_links_are_checked_while_more_pages_are_crawled(monkeypatch):
    site = many_pages_site(12, latency=0.05, files_per_page=2)
    monkeypatch.setattr(site_crawler, "make_client", lambda timeout: site.client())
    progress = []

    async def collect(event):
        if event["stage"] == "checking_links":
            progress.append(event)

    result = asyncio.run(crawl_website(BASE + "/", base_pages=1, on_progress=collect))

    paths = site.fetched_paths()
    first_file = min(i for i, p in enumerate(paths) if p.endswith(".tgz"))
    last_page = max(i for i, p in enumerate(paths) if not p.endswith(".tgz"))
    assert first_file < last_page          # link checks overlapped the crawl
    assert result["pages_crawled"] == 13
    assert result["unverified_links"] == [] and result["broken_links"] == []
    # Live progress reports how many links are checked out of those found.
    assert progress and set(progress[0]) == {"stage", "checked", "total"}
