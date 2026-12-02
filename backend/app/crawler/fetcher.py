

import httpx
import socket
import ipaddress
from urllib.parse import urlparse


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


async def fetch_page(url: str):
    """
    Download HTML content and automatically follow redirects.
    """

    validate_public_url(url)

    async with httpx.AsyncClient(
        timeout=15.0,
        follow_redirects=True,
        max_redirects=5
    ) as client:

        response = await client.get(
            url,
            headers={
                "User-Agent": "AIMarketingSEOAuditBot/1.0"
            }
        )

        response.raise_for_status()

        # Validate the final destination after redirects.
        validate_public_url(str(response.url))

        content_type = response.headers.get("content-type", "")

        if "text/html" not in content_type.lower():
            raise ValueError(
                "The website did not return HTML content."
            )

        return {
            "url": str(response.url),
            "status_code": response.status_code,
            "html": response.text
        }

