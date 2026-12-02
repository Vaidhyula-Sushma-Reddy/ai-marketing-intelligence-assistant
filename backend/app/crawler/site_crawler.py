import asyncio
import logging

from collections import deque
from urllib.parse import urlparse

from backend.app.crawler.fetcher import fetch_page, make_client
from backend.app.analyzers.link_analyzer import extract_internal_links, site_key
from backend.app.analyzers.metadata_analyzer import analyze_metadata
from backend.app.analyzers.heading_analyzer import analyze_headings
from backend.app.analyzers.image_analyzer import analyze_images
from backend.app.analyzers.indexability_analyzer import analyze_indexability
from backend.app.crawler.link_checker import check_internal_links


logger = logging.getLogger(__name__)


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


async def crawl_website(start_url: str, max_pages: int = 20):

    queue = deque([start_url])
    # Every URL ever put in the queue, so nothing is queued twice.
    queued = {start_url}
    # Final URLs (after redirects) of pages already analysed.
    crawled_urls = set()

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

    # Shared cache: each link is requested only once per audit.
    link_cache = {}

    # Allow 10 link requests at the same time.
    semaphore = asyncio.Semaphore(10)

    # One HTTP client for page fetches AND link checks, so both send the
    # same User-Agent. (Before, link checks used the default python-httpx
    # agent, and sites that block it showed false 403 "broken" links.)
    async with make_client(timeout=10.0) as client:

        while queue and len(pages) < max_pages:

            current_url = queue.popleft()

            try:
                logger.info("Crawling %s", current_url)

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

                metadata = analyze_metadata(html)
                headings = analyze_headings(html)
                images = analyze_images(html)
                indexability = analyze_indexability(html, result["headers"])

                internal_links = extract_internal_links(
                    html,
                    page_url
                )

                # Check links using the shared client and cache.
                link_result = await check_internal_links(
                    internal_links,
                    page_url,
                    client=client,
                    cache=link_cache,
                    semaphore=semaphore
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
                    "internal_links_count": len(internal_links)
                })

                # Queue only links the checker found to be working HTML
                # pages. Queue the URL they finally land on, so a redirect
                # to a page we know is not fetched again.
                for link in internal_links:
                    check = link_cache[link]

                    if not _is_crawlable(check, start_site):
                        continue

                    target = check["final_url"]

                    if target in queued or target in crawled_urls:
                        continue

                    if len(queued) >= max_pages:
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

    return {
        "starting_url": start_url,
        "pages_crawled": len(pages),
        "max_pages": max_pages,
        "pages": pages,
        "broken_links": all_broken_links,
        "unverified_links": all_unverified,
        "errors": all_errors,
        "unique_links_checked": len(link_cache)
    }
