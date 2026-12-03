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


async def fill_link_cache(links, client, cache, semaphore, deadline=None):
    """
    Request every link not in the cache yet (in the given order, at most as
    many at once as the semaphore allows) and store what was learned.
    deadline: event-loop time (asyncio.get_running_loop().time()) after
    which unfinished requests are stopped; those links stay out of the cache.
    """

    async def fill(link):
        # Reuse an earlier result if this URL was already checked.
        if link not in cache:

            async with semaphore:

                # Check again after acquiring the semaphore.
                if link not in cache:
                    # The client checks every URL (and redirect hop)
                    # is public before sending, and sends our User-Agent.
                    cache[link] = await _request_link(client, link)

    tasks = [
        asyncio.create_task(fill(link))
        for link in dict.fromkeys(links)
        if link not in cache
    ]

    if not tasks:
        return

    timeout = None

    if deadline is not None:
        timeout = max(0.0, deadline - asyncio.get_running_loop().time())

    done, pending = await asyncio.wait(tasks, timeout=timeout)

    for task in pending:
        task.cancel()

    await asyncio.gather(*pending, return_exceptions=True)


def classify_links(links, source_page, cache):
    """
    Turn cached results into broken and unverified links for one page,
    in page order. A link missing from the cache was not checked in time.
    """

    broken_links = []
    unverified_links = []

    for link in dict.fromkeys(links):
        result = cache.get(link)

        if result is None:
            reason = TIME_LIMIT_REASON
        elif result["error"] is not None:
            reason = result["error"]
        elif result["status_code"] == 429:
            reason = "Rate limited by the website (HTTP 429)"
        elif result["status_code"] >= 400:
            broken_links.append({
                "url": link,
                "source_page": source_page,
                "status_code": result["status_code"]
            })
            continue
        else:
            continue

        unverified_links.append({
            "url": link,
            "source_page": source_page,
            "file_download": looks_like_file(link),
            "reason": reason
        })

    return {"broken_links": broken_links, "unverified_links": unverified_links}


async def check_internal_links(
    links,
    source_page,
    client=None,
    cache=None,
    semaphore=None,
    deadline=None
):
    """Check one page's links: request them (see fill_link_cache), then classify."""

    # Defaults keep this function usable on its own (e.g. in tests).
    if cache is None:
        cache = {}

    if semaphore is None:
        semaphore = asyncio.Semaphore(10)

    # Create a client only when one wasn't provided.
    own_client = client is None

    if own_client:
        client = make_client(timeout=5.0)

    try:
        await fill_link_cache(links, client, cache, semaphore, deadline)
    finally:
        if own_client:
            await client.aclose()

    result = classify_links(links, source_page, cache)
    result["checked_links"] = len(dict.fromkeys(links))

    return result
