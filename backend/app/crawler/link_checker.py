import asyncio
import httpx

from backend.app.crawler.fetcher import make_client


# HTTP 429 means "you are sending requests too fast", not "this page is
# broken". We wait once and retry; if it is still 429 the link is reported
# as unverified instead of broken. Tests set this to 0.
RATE_LIMIT_RETRY_SECONDS = 2.0


async def _request_link(client, link):
    """
    Request a link and return what we learned about it.
    Uses a streamed GET so only the headers are read: large files such as
    PDFs or videos are not downloaded just to learn their status code.
    """

    try:
        for attempt in range(2):
            async with client.stream("GET", link) as response:
                result = {
                    "status_code": response.status_code,
                    "final_url": str(response.url),
                    "content_type": response.headers.get("content-type", ""),
                    "error": None,
                }

            if response.status_code != 429 or attempt == 1:
                return result

            await asyncio.sleep(RATE_LIMIT_RETRY_SECONDS)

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
    semaphore=None
):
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

    async def check_link(link):
        # Reuse an earlier result if this URL was already checked.
        if link not in cache:

            async with semaphore:

                # Check again after acquiring the semaphore.
                if link not in cache:
                    # The client checks every URL (and redirect hop)
                    # is public before sending, and sends our User-Agent.
                    cache[link] = await _request_link(client, link)

        result = cache[link]

        if result["error"] is not None:
            unverified_links.append({
                "url": link,
                "source_page": source_page,
                "reason": result["error"]
            })

        elif result["status_code"] == 429:
            unverified_links.append({
                "url": link,
                "source_page": source_page,
                "reason": "Rate limited by the website (HTTP 429)"
            })

        elif result["status_code"] >= 400:
            broken_links.append({
                "url": link,
                "source_page": source_page,
                "status_code": result["status_code"]
            })

    try:
        await asyncio.gather(
            *(check_link(link) for link in unique_links)
        )

    finally:
        if own_client:
            await client.aclose()

    return {
        "broken_links": broken_links,
        "unverified_links": unverified_links,
        "checked_links": len(unique_links)
    }
