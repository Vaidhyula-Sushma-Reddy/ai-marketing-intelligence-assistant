import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpx


# Every request (page fetches AND link checks) identifies itself the same way.
# Some sites return 403 to unknown clients such as the default "python-httpx".
USER_AGENT = "AIMarketingSEOAuditBot/1.0"


def validate_public_url(url: str):
    """
    Allow only HTTP/HTTPS URLs pointing to public IP addresses.
    Protects the crawler from accessing private systems.
    """

    parsed_url = urlparse(url)

    if parsed_url.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are allowed.")

    hostname = parsed_url.hostname

    if not hostname:
        raise ValueError("Invalid website hostname.")

    try:
        addresses = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        raise ValueError("Could not find the website address.")

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError(
                "Private or restricted website addresses are not allowed."
            )


async def _check_request_url(request: httpx.Request):
    # Runs before EVERY request, including each redirect hop, so a public
    # URL cannot redirect us to a private address. DNS lookup is blocking,
    # so it runs in a thread instead of freezing the event loop.
    await asyncio.to_thread(validate_public_url, str(request.url))


def make_client(timeout: float = 10.0, transport=None) -> httpx.AsyncClient:
    """
    One place that builds the HTTP client used for the whole audit.
    `transport` is only for tests (httpx.MockTransport fakes a website).
    """

    return httpx.AsyncClient(
        transport=transport,
        timeout=timeout,
        follow_redirects=True,
        max_redirects=5,
        headers={"User-Agent": USER_AGENT},
        event_hooks={"request": [_check_request_url]},
    )


async def fetch_page(url: str, client: httpx.AsyncClient = None):
    """
    Download HTML content and automatically follow redirects.
    Pass a client to reuse connections; otherwise a temporary one is made.
    """

    if client is None:
        async with make_client(timeout=15.0) as own_client:
            return await fetch_page(url, own_client)

    response = await client.get(url)

    response.raise_for_status()

    content_type = response.headers.get("content-type", "")

    if "text/html" not in content_type.lower():
        raise ValueError(
            "The website did not return HTML content."
        )

    return {
        "url": str(response.url),
        "status_code": response.status_code,
        "html": response.text,
        "headers": dict(response.headers),
    }
