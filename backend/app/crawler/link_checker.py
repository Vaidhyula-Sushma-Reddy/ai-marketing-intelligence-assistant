import asyncio
import httpx

from backend.app.crawler.fetcher import validate_public_url


async def check_internal_links(
    links,
    source_page,
    client=None,
    cache=None,
    semaphore=None
):
    broken_links = []
    errors = []

    # Reuse the cache and semaphore provided by the main crawler.
    # Defaults keep this function compatible with existing tests.
    if cache is None:
        cache = {}

    if semaphore is None:
        semaphore = asyncio.Semaphore(10)

    # Create a client only when one wasn't provided.
    own_client = client is None

    if own_client:
        client = httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
            max_redirects=5
        )

    # Remove duplicate URLs from this page.
    unique_links = list(dict.fromkeys(links))

    async def check_link(link):
        # Reuse an earlier result if this URL was already checked.
        if link not in cache:

            async with semaphore:

                # Check again after acquiring the semaphore.
                if link not in cache:
                    try:
                        validate_public_url(link)

                        response = await client.get(link)

                        # Validate the final destination after redirects.
                        validate_public_url(str(response.url))

                        cache[link] = {
                            "status_code": response.status_code,
                            "error": None
                        }

                    except (ValueError, httpx.HTTPError) as error:
                        cache[link] = {
                            "status_code": None,
                            "error": str(error)
                        }

        result = cache[link]

        if result["error"] is not None:
            errors.append({
                "url": link,
                "source_page": source_page,
                "error": result["error"]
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
        "errors": errors,
        "checked_links": len(unique_links)
    }