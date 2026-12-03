import asyncio
import logging

from collections import deque
from urllib.parse import urljoin, urlparse

import httpx

from backend.app.crawler.fetcher import NotHTMLError, fetch_page, make_client
from backend.app.analyzers.link_analyzer import (
    clean_url,
    extract_internal_links,
    looks_like_file,
    site_key,
)
from backend.app.analyzers.metadata_analyzer import analyze_metadata
from backend.app.analyzers.heading_analyzer import analyze_headings
from backend.app.analyzers.image_analyzer import analyze_images
from backend.app.analyzers.indexability_analyzer import analyze_indexability
from backend.app.analyzers.content_analyzer import analyze_content
from backend.app.crawler.link_checker import (
    TIME_LIMIT_REASON,
    TIMEOUT_REASON_PREFIX,
    classify_links,
    fill_link_cache,
)


logger = logging.getLogger(__name__)

# Pages fetched at the same time while crawling.
PAGE_FETCH_CONCURRENCY = 5

# Link checks at the same time, after the crawl.
LINK_CHECK_CONCURRENCY = 10


def _cache_entry(status_code, final_url, content_type):
    """What a page fetch tells the link checker, so the link is not requested again."""

    return {
        "status_code": status_code,
        "final_url": final_url,
        "content_type": content_type,
        "error": None,
    }


def canonical_key(page_url, canonical_href):
    """
    The URL a page says is its "real" address (<link rel="canonical">).
    /intl/en/pricing and /pricing?ref=nav often both point to /pricing.
    Search engines index only the canonical URL, so pages sharing one are
    duplicates. Canonicals pointing to another website are ignored.
    """

    if not canonical_href:
        return page_url

    canonical = clean_url(urljoin(page_url, canonical_href.strip()))

    if site_key(urlparse(canonical).hostname) != site_key(urlparse(page_url).hostname):
        return page_url

    return canonical


async def crawl_website(
    start_url: str,
    max_pages: int = 20,
    time_budget: float = 60.0,
    on_progress=None,
):
    """
    Audit up to max_pages pages in two phases:

    1. Crawl: fetch pages (several at a time), analyse each, and queue the
       page links it contains, in page order. Fetching a page already shows
       whether it works, so links are NOT checked before crawling on.
       (Checking every link first meant ~1,500 requests on python.org before
       20 pages were reached; on a slow network only 12-13 pages were done.)
    2. Check links: every internal link on the audited pages is requested
       once with the time that is left (page links first, then file
       downloads); links that timed out are retried once.

    time_budget: seconds for the whole audit; when it runs out, the audit
    returns what it found with stopped_early=True. None = no time limit.
    on_progress: optional async function called with progress events.
    """

    async def report(event):
        if on_progress is not None:
            await on_progress(event)

    loop = asyncio.get_running_loop()
    deadline = None if time_budget is None else loop.time() + time_budget

    def time_left():
        return None if deadline is None else max(0.0, deadline - loop.time())

    def time_is_up():
        return deadline is not None and loop.time() >= deadline

    stopped_early = False

    queue = deque([start_url])
    # Every URL ever put in the queue, so nothing is queued twice.
    queued = {start_url}
    # Position of each URL in the order it was found (for stable results).
    discovery_order = {start_url: 0}
    # URLs not to fetch again: final URLs and canonical URLs of audited pages.
    crawled_urls = set()
    # Audited pages by final URL and by canonical URL (see canonical_key).
    page_by_url = {}
    page_by_key = {}

    # Which website we are auditing. Set from the FIRST page's final URL,
    # because the address typed in may redirect to another domain
    # (e.g. twitter.com -> x.com, brand.com -> brand.co.in).
    start_site = None

    pages = []
    links_by_page = {}
    all_errors = []
    duplicates_skipped = []

    # Shared cache: each URL is requested only once per audit. Page fetches
    # fill it too, so a crawled page is never requested again as a link.
    link_cache = {}

    async with make_client(timeout=10.0) as client:

        async def fetch(url, pages_done):
            await report({
                "stage": "crawling",
                "url": url,
                "pages_done": pages_done,
                "max_pages": max_pages,
            })
            logger.info("Crawling %s", url)

            try:
                result = await fetch_page(url, client)
            except httpx.HTTPStatusError as error:
                # 429 = "too fast", not broken: leave it to the link check,
                # which waits and retries once.
                if error.response.status_code == 429:
                    return url, None, error

                # A broken page: the link check reports it from the cache.
                link_cache[url] = _cache_entry(
                    error.response.status_code,
                    str(error.response.url),
                    error.response.headers.get("content-type", ""),
                )
                return url, None, error
            except Exception as error:
                return url, None, error

            link_cache[url] = link_cache[result["url"]] = _cache_entry(
                result["status_code"], result["url"], "text/html"
            )
            return url, result, None

        def analyse(url, result, error):
            nonlocal start_site

            if error is not None:
                # Broken pages and files are reported by the link check;
                # anything else (or the start page failing) is a crawl error.
                if url == start_url or not isinstance(error, (httpx.HTTPStatusError, NotHTMLError)):
                    all_errors.append({
                        "url": url,
                        "error": str(error) or repr(error),
                        "error_type": type(error).__name__
                    })
                    logger.warning("Could not crawl %s: %s", url, repr(error))
                return

            html = result["html"]
            page_url = result["url"]
            order = discovery_order[url]

            # Pages are fetched several at a time and finish in any order.
            # When two URLs turn out to be the same page, the one FOUND
            # first is kept, so the result never depends on which request
            # happened to answer first.

            # A redirect can land on a page we already analysed
            # (e.g. /old -> /about): count it once, at the earlier position.
            if page_url in page_by_url:
                existing = page_by_url[page_url]
                existing["_order"] = min(existing["_order"], order)
                return

            indexability = analyze_indexability(html, result["headers"])

            # Same content under another URL (/x and /intl/x with one
            # canonical): keep the one found first, list the other as skipped.
            key = canonical_key(page_url, indexability["canonical_url"])
            existing = page_by_key.get(key)

            if existing is not None and existing["_order"] < order:
                duplicates_skipped.append({"url": page_url, "canonical_url": key})
                return

            if existing is None and len(pages) >= max_pages:
                return

            if start_site is None:
                start_site = site_key(urlparse(page_url).hostname or "")

            internal_links = extract_internal_links(html, page_url)

            page = {
                "_order": order,
                "url": page_url,
                "status_code": result["status_code"],
                "metadata": analyze_metadata(html),
                "headings": analyze_headings(html),
                "images": analyze_images(html),
                "indexability": indexability,
                "content": analyze_content(html),
                "internal_links_count": len(internal_links)
            }

            if existing is not None:
                # This page was found before the copy already audited:
                # it takes the copy's place.
                duplicates_skipped.append({"url": existing["url"], "canonical_url": key})
                pages[pages.index(existing)] = page
                links_by_page.pop(existing["url"], None)
                del page_by_url[existing["url"]]
            else:
                pages.append(page)

            page_by_url[page_url] = page
            page_by_key[key] = page
            links_by_page[page_url] = internal_links

            # Don't fetch these again if a link points to them.
            crawled_urls.update({page_url, key})

            # Queue this page's page links (not file downloads), in page
            # order, so navigation is crawled first.
            for link in internal_links:
                if looks_like_file(link) or link in queued or link in crawled_urls:
                    continue

                if site_key(urlparse(link).hostname) != start_site:
                    continue

                queued.add(link)
                discovery_order[link] = len(discovery_order)
                queue.append(link)

        # ---- Phase 1: crawl ----------------------------------------------
        # A sliding window of page fetches: as soon as any fetch finishes it
        # is analysed and the next queued page starts. (Fetching in fixed
        # groups made every group wait for its slowest page: one page that
        # never answered held up the others for the full 10 s timeout.)
        in_flight = {}

        while (queue or in_flight) and len(pages) < max_pages:

            # Always audit at least the first page.
            if pages and time_is_up():
                stopped_early = True
                break

            while queue and len(in_flight) < min(PAGE_FETCH_CONCURRENCY, max_pages - len(pages)):
                url = queue.popleft()

                # May have become known as a canonical URL after it was queued.
                if url not in crawled_urls:
                    in_flight[asyncio.create_task(fetch(url, len(pages)))] = url

            if not in_flight:
                continue

            # The first page gets all the time it needs.
            done, _ = await asyncio.wait(
                in_flight,
                timeout=time_left() if pages else None,
                return_when=asyncio.FIRST_COMPLETED,
            )

            if not done:
                stopped_early = True
                break

            # Several can finish together: analyse them in the order they
            # were found, so the page list does not depend on timing.
            for task in sorted(done, key=lambda t: discovery_order[in_flight[t]]):
                del in_flight[task]
                pages_before = len(pages)
                analyse(*task.result())

                # Send each finished page at once, so the web page can show
                # it while slower pages are still loading.
                if len(pages) > pages_before:
                    await report({
                        "stage": "page_done",
                        "page": {k: v for k, v in pages[-1].items() if k != "_order"},
                        "pages_crawled": len(pages),
                        "max_pages": max_pages,
                    })

        # Fetches still running are not needed (enough pages) or too late.
        for task in in_flight:
            task.cancel()

        await asyncio.gather(*in_flight, return_exceptions=True)

        # Pages finish in any order; report them in the order they were found.
        pages.sort(key=lambda page: page.pop("_order"))

        # The page results are final now; only links are left to check.
        # Send them at once so the web page can show them without waiting
        # for the link checks (on python.org the pages were ready in
        # seconds, then ~3,600 download links took the rest of the minute).
        await report({
            "stage": "pages_done",
            "pages": pages,
            "pages_crawled": len(pages),
            "max_pages": max_pages,
        })

        # ---- Phase 2: check every link on the audited pages ---------------
        semaphore = asyncio.Semaphore(LINK_CHECK_CONCURRENCY)

        all_links = [link for links in links_by_page.values() for link in links]
        # Page links first: they matter more than file downloads.
        ordered = list(dict.fromkeys(
            [link for link in all_links if not looks_like_file(link)]
            + [link for link in all_links if looks_like_file(link)]
        ))

        to_check = [link for link in ordered if link not in link_cache]

        if to_check:
            await report({"stage": "checking_links", "links": len(to_check)})
            await fill_link_cache(to_check, client, link_cache, semaphore, deadline)

        # Links that timed out get one more try with the time that is left:
        # one slow answer should not mark a working link as unchecked.
        timed_out = [
            link for link in ordered
            if link in link_cache
            and (link_cache[link]["error"] or "").startswith(TIMEOUT_REASON_PREFIX)
        ]

        if timed_out and not time_is_up():
            await report({"stage": "rechecking_links", "links": len(timed_out)})

            for link in timed_out:
                link_cache.pop(link)

            await fill_link_cache(timed_out, client, link_cache, semaphore, deadline)

    all_broken_links = []
    all_unverified = []

    for page_url, links in links_by_page.items():
        result = classify_links(links, page_url, link_cache)
        all_broken_links.extend(result["broken_links"])
        all_unverified.extend(result["unverified_links"])

    # Incomplete if links were left unchecked for lack of time.
    if any(link["reason"] == TIME_LIMIT_REASON for link in all_unverified):
        stopped_early = True

    return {
        "starting_url": start_url,
        "pages_crawled": len(pages),
        "max_pages": max_pages,
        "stopped_early": stopped_early,
        "time_budget_seconds": time_budget,
        "pages": pages,
        "broken_links": all_broken_links,
        "unverified_links": all_unverified,
        "errors": all_errors,
        "duplicates_skipped": duplicates_skipped,
        "unique_links_checked": len(link_cache)
    }
