import asyncio
import logging

from collections import deque
from urllib.parse import urljoin, urlparse

from backend.app.crawler.fetcher import fetch_page, make_client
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
    check_internal_links,
)


logger = logging.getLogger(__name__)

# Link checks for ONE page may use at most this share of the time budget
# (but at least PAGE_LINK_CHECK_MIN_SECONDS). Otherwise one page with
# hundreds of slow links uses the whole budget and no other page is audited.
PAGE_LINK_CHECK_SHARE = 0.25
PAGE_LINK_CHECK_MIN_SECONDS = 5.0


def _is_crawlable(check_result, start_site):
    """
    Should a checked link be queued as a page to analyse?
    Only working HTML pages on the same site. Broken links, PDFs/images and
    links that redirect to another site are reported by the link checker
    but would only waste the max_pages budget if we tried to crawl them.
    """

    if check_result["error"] is not None:
        return False

    if check_result["status_code"] >= 400:
        return False

    if "text/html" not in (check_result["content_type"] or "").lower():
        return False

    final_host = urlparse(check_result["final_url"]).hostname or ""

    return site_key(final_host) == start_site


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
    Crawl up to max_pages pages, but stop starting new work after
    time_budget seconds and return what was found so far (with
    stopped_early=True). Before, a slow site hit the API's hard timeout
    and the user got an error and no results at all.

    on_progress: optional async function, called with an event before each
    page is fetched (used by the streaming endpoint to show live progress).
    """

    async def report(event):
        if on_progress is not None:
            await on_progress(event)

    loop = asyncio.get_running_loop()
    deadline = loop.time() + time_budget
    stopped_early = False

    queue = deque([start_url])
    # Every URL ever put in the queue, so nothing is queued twice.
    queued = {start_url}
    # Final URLs (after redirects) of pages already analysed.
    crawled_urls = set()
    # Canonical URLs of pages already analysed (see canonical_key).
    audited_keys = set()

    # Which website we are auditing. Set from the FIRST page's final URL,
    # because the address typed in may redirect to another domain
    # (e.g. twitter.com -> x.com, brand.com -> brand.co.in). Using the typed
    # address meant every link on the real site looked external and only
    # one page was crawled.
    start_site = None

    pages = []
    all_broken_links = []
    all_unverified = []
    all_errors = []
    duplicates_skipped = []
    # File links (downloads) per page, checked after the crawl: they can
    # never be crawled, so they must not hold up finding the next pages.
    # python.org/downloads/source/ alone links to thousands of .tgz files.
    deferred_file_links = {}

    # Shared cache: each link is requested only once per audit.
    link_cache = {}

    # Allow 10 link requests at the same time.
    semaphore = asyncio.Semaphore(10)

    # One HTTP client for page fetches AND link checks, so both send the
    # same User-Agent. (Before, link checks used the default python-httpx
    # agent, and sites that block it showed false 403 "broken" links.)
    async with make_client(timeout=10.0) as client:

        while queue and len(pages) < max_pages:

            # Always audit at least the first page.
            if pages and loop.time() >= deadline:
                stopped_early = True
                break

            current_url = queue.popleft()

            # May have become known as a canonical URL after it was queued.
            if current_url in crawled_urls:
                continue

            try:
                logger.info("Crawling %s", current_url)

                await report({
                    "stage": "crawling",
                    "url": current_url,
                    "pages_done": len(pages),
                    "max_pages": max_pages,
                })

                result = await fetch_page(current_url, client)

                html = result["html"]
                page_url = result["url"]

                # A redirect can land on a page we already analysed
                # (e.g. /old -> /about). Skip it so the page is not
                # counted twice in the report, the score and the actions.
                if page_url in crawled_urls:
                    continue

                crawled_urls.add(page_url)

                if start_site is None:
                    start_site = site_key(urlparse(page_url).hostname or "")

                indexability = analyze_indexability(html, result["headers"])

                # Same content under another URL (canonical already
                # audited): skip it so it is not counted twice.
                key = canonical_key(page_url, indexability["canonical_url"])

                if key in audited_keys:
                    duplicates_skipped.append({"url": page_url, "canonical_url": key})
                    continue

                audited_keys.add(key)
                # Don't fetch the canonical URL later if a link points to it.
                crawled_urls.add(key)

                metadata = analyze_metadata(html)
                headings = analyze_headings(html)
                images = analyze_images(html)

                internal_links = extract_internal_links(
                    html,
                    page_url
                )

                page_links = [link for link in internal_links if not looks_like_file(link)]
                file_links = [link for link in internal_links if looks_like_file(link)]

                if file_links:
                    deferred_file_links.setdefault(page_url, []).extend(file_links)

                # Check page links now (they decide what to crawl next),
                # using the shared client and cache.
                link_result = await check_internal_links(
                    page_links,
                    page_url,
                    client=client,
                    cache=link_cache,
                    semaphore=semaphore,
                    deadline=min(
                        deadline,
                        loop.time() + max(
                            PAGE_LINK_CHECK_MIN_SECONDS,
                            time_budget * PAGE_LINK_CHECK_SHARE
                        )
                    )
                )

                all_broken_links.extend(
                    link_result["broken_links"]
                )

                all_unverified.extend(
                    link_result["unverified_links"]
                )

                pages.append({
                    "url": page_url,
                    "status_code": result["status_code"],
                    "metadata": metadata,
                    "headings": headings,
                    "images": images,
                    "indexability": indexability,
                    "content": analyze_content(html),
                    "internal_links_count": len(internal_links)
                })

                # Queue only links the checker found to be working HTML
                # pages. Queue the URL they finally land on, so a redirect
                # to a page we know is not fetched again.
                for link in internal_links:
                    check = link_cache.get(link)

                    # None: not checked before the time limit.
                    if check is None or not _is_crawlable(check, start_site):
                        continue

                    target = check["final_url"]

                    if target in queued or target in crawled_urls:
                        continue

                    # Queue a few spare pages: some may turn out to be
                    # duplicates and be skipped.
                    if len(queued) >= max_pages * 2:
                        break

                    queued.add(target)
                    queue.append(target)

            except Exception as error:

                all_errors.append({
                    "url": current_url,
                    "error": str(error) or repr(error),
                    "error_type": type(error).__name__
                })

                logger.warning(
                    "Could not crawl %s: %s", current_url, repr(error)
                )

        # If time ran out during the crawl, links unchecked at that point
        # were never queued, so pages may be missing: incomplete, whatever
        # the retry pass below finds.
        if loop.time() >= deadline:
            stopped_early = True

        # Second pass. A page's link checks are capped at a share of the
        # budget, so on a slow network a big homepage can leave many links
        # unchecked even though the whole audit finishes early (seen on
        # basecamp.com: 27 links). Retry them with the time that is left.
        # Links already checked from a later page come straight from the
        # cache, so nothing is reported as "not checked" when it was.
        #
        # Links that timed out are retried once too: on basecamp.com one slow
        # answer for /about (linked from every page's footer) was cached and
        # reported as "no response" on all 20 pages.
        def should_retry(link):
            return (
                link["reason"] == TIME_LIMIT_REASON
                or link["reason"].startswith(TIMEOUT_REASON_PREFIX)
            )

        retry = {}

        for link in all_unverified:
            if should_retry(link):
                retry.setdefault(link["source_page"], []).append(link["url"])

                if link["reason"].startswith(TIMEOUT_REASON_PREFIX):
                    # Forget the cached timeout so the link is requested again.
                    link_cache.pop(link["url"], None)

        # File links held back during the crawl are checked here too.
        for source_page, links in deferred_file_links.items():
            retry.setdefault(source_page, []).extend(links)

        if retry:
            await report({
                "stage": "rechecking_links",
                # Unique URLs: a footer link appears once per page.
                "links": len({url for links in retry.values() for url in links}),
            })

            all_unverified = [
                link for link in all_unverified
                if not should_retry(link)
            ]

            for source_page, links in retry.items():
                second = await check_internal_links(
                    links,
                    source_page,
                    client=client,
                    cache=link_cache,
                    semaphore=semaphore,
                    deadline=deadline
                )
                all_broken_links.extend(second["broken_links"])
                all_unverified.extend(second["unverified_links"])

    # Also incomplete if links are still unchecked after the retry pass.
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
