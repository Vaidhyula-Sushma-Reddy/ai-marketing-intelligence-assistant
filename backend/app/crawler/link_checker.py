import asyncio
import httpx

from backend.app.analyzers.link_analyzer import looks_like_file
from backend.app.crawler.fetcher import make_client


# HTTP 429 means "you are sending requests too fast", not "this page is
# broken". We wait once and retry; if it is still 429 the link is reported
# as unverified instead of broken. Tests set this to 0.
RATE_LIMIT_RETRY_SECONDS = 2.0

# A link check only needs the status code; don't wait as long as for a page.
LINK_TIMEOUT_SECONDS = 5.0

TIME_LIMIT_REASON = "Not checked: time limit for link checks reached"

# Start of the reason for a link that did not answer in time. The crawler
# retries these once at the end: one slow moment on a busy network
# should not mark a working link as unchecked on every page.
TIMEOUT_REASON_PREFIX = "No response within"


async def _request_link(client, link):
    """
    Request a link and return what we learned about it.
    Uses a streamed GET so only the headers are read: large files such as
    PDFs or videos are not downloaded just to learn their status code.
    """

    try:
        for attempt in range(2):
            async with client.stream("GET", link, timeout=LINK_TIMEOUT_SECONDS) as response:
                result = {
                    "status_code": response.status_code,
                    "final_url": str(response.url),
                    "content_type": response.headers.get("content-type", ""),
                    "error": None,
                }

            if response.status_code != 429 or attempt == 1:
                return result

            await asyncio.sleep(RATE_LIMIT_RETRY_SECONDS)

    except httpx.TimeoutException:
        return {
            "status_code": None,
            "final_url": None,
            "content_type": None,
            "error": f"{TIMEOUT_REASON_PREFIX} {LINK_TIMEOUT_SECONDS:g} seconds",
        }

    except (ValueError, httpx.HTTPError) as error:
        return {
            "status_code": None,
            "final_url": None,
            "content_type": None,
            "error": str(error) or type(error).__name__,
        }


async def check_internal_links(
    links,
    source_page,
    client=None,
    cache=None,
    semaphore=None,
    deadline=None
):
    """
    deadline: event-loop time (asyncio.get_running_loop().time()) after
    which unfinished checks are stopped and reported as unverified, so one
    page with hundreds of slow links cannot use up the whole audit.
    """
    broken_links = []
    unverified_links = []

    # Reuse the cache and semaphore provided by the main crawler.
    # Defaults keep this function usable on its own (e.g. in tests).
    if cache is None:
        cache = {}

    if semaphore is None:
        semaphore = asyncio.Semaphore(10)

    # Create a client only when one wasn't provided.
    own_client = client is None

    if own_client:
        client = make_client(timeout=5.0)

    # Remove duplicate URLs from this page.
    unique_links = list(dict.fromkeys(links))

    async def fill_cache(link):
        # Reuse an earlier result if this URL was already checked.
        if link not in cache:

            async with semaphore:

                # Check again after acquiring the semaphore.
                if link not in cache:
                    # The client checks every URL (and redirect hop)
                    # is public before sending, and sends our User-Agent.
                    cache[link] = await _request_link(client, link)

    try:
        tasks = [asyncio.create_task(fill_cache(link)) for link in unique_links]

        if tasks:
            timeout = None

            if deadline is not None:
                timeout = max(0.0, deadline - asyncio.get_running_loop().time())

            done, pending = await asyncio.wait(tasks, timeout=timeout)

            for task in pending:
                task.cancel()

            await asyncio.gather(*pending, return_exceptions=True)

    finally:
        if own_client:
            await client.aclose()

    # Classify in page order, so the report lists links as they appear.
    for link in unique_links:
        result = cache.get(link)

        if result is None:
            unverified_links.append({
                "url": link,
                "source_page": source_page,
                "file_download": looks_like_file(link),
                "reason": TIME_LIMIT_REASON
            })

        elif result["error"] is not None:
            unverified_links.append({
                "url": link,
                "source_page": source_page,
                "file_download": looks_like_file(link),
                "reason": result["error"]
            })

        elif result["status_code"] == 429:
            unverified_links.append({
                "url": link,
                "source_page": source_page,
                "file_download": looks_like_file(link),
                "reason": "Rate limited by the website (HTTP 429)"
            })

        elif result["status_code"] >= 400:
            broken_links.append({
                "url": link,
                "source_page": source_page,
                "status_code": result["status_code"]
            })

    return {
        "broken_links": broken_links,
        "unverified_links": unverified_links,
        "checked_links": len(unique_links)
    }
