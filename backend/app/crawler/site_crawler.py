import asyncio

from collections import deque

from backend.app.crawler.fetcher import fetch_page, make_client
from backend.app.analyzers.link_analyzer import extract_internal_links
from backend.app.analyzers.metadata_analyzer import analyze_metadata
from backend.app.analyzers.heading_analyzer import analyze_headings
from backend.app.analyzers.image_analyzer import analyze_images
from backend.app.analyzers.indexability_analyzer import analyze_indexability
from backend.app.crawler.link_checker import check_internal_links


async def crawl_website(start_url: str, max_pages: int = 20):

    visited = set()
    # Final URLs (after redirects) of pages already analysed.
    crawled_urls = set()
    queue = deque([start_url])

    pages = []
    all_broken_links = []
    all_errors = []
    all_unverified = []

    # Shared cache: each link is requested only once per audit.
    link_cache = {}

    # Allow 10 link requests at the same time.
    semaphore = asyncio.Semaphore(10)

    # One HTTP client for page fetches AND link checks, so both send the
    # same User-Agent. (Before, link checks used the default python-httpx
    # agent, and sites that block it showed false 403 "broken" links.)
    async with make_client(timeout=10.0) as link_client:

        while queue and len(visited) < max_pages:

            current_url = queue.popleft()

            if current_url in visited:
                continue

            visited.add(current_url)

            try:
                print("CRAWLING:", current_url)

                result = await fetch_page(current_url, link_client)

                html = result["html"]
                page_url = result["url"]

                # A redirect can land on a page we already analysed
                # (e.g. /old -> /about). Skip it so the page is not
                # counted twice in the report, the score and the actions.
                if page_url in crawled_urls:
                    continue

                crawled_urls.add(page_url)
                visited.add(page_url)

                metadata = analyze_metadata(html)
                headings = analyze_headings(html)
                images = analyze_images(html)
                indexability = analyze_indexability(html)

                internal_links = extract_internal_links(
                    html,
                    page_url
                )

                # Check links using the shared client and cache.
                link_result = await check_internal_links(
                    internal_links,
                    page_url,
                    client=link_client,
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

                print("SUCCESS:", page_url)

                for link in internal_links:

                    if link not in visited and link not in queue:

                        if len(visited) + len(queue) < max_pages:
                            queue.append(link)

            except Exception as error:

                error_details = {
                    "url": current_url,
                    "error": repr(error),
                    "error_type": type(error).__name__
                }

                all_errors.append(error_details)

                print(
                    "CRAWLER ERROR:",
                    type(error).__name__,
                    repr(error)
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