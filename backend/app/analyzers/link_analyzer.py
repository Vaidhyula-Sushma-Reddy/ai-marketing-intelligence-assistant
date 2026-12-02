from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse


def site_key(hostname: str) -> str:
    """
    Treat example.com and www.example.com as the same website, so links
    between them count as internal (most sites redirect one to the other).
    """

    hostname = (hostname or "").lower()

    return hostname[4:] if hostname.startswith("www.") else hostname


def extract_internal_links(html: str, page_url: str):
    soup = BeautifulSoup(html, "html.parser")

    base_site = site_key(urlparse(page_url).hostname)

    # A dict keeps links in the order they appear on the page (and removes
    # duplicates). Navigation comes first in the HTML, so the most important
    # pages (Pricing, Features, Sign up) are crawled before deep footer links.
    # Sorting alphabetically meant /about.../guides used up the 20-page budget
    # and /pricing was never audited.
    internal_links = {}

    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()

        if not href or href.startswith(
            ("mailto:", "tel:", "javascript:", "#")
        ):
            continue

        absolute_url = urljoin(page_url, href)
        parsed_url = urlparse(absolute_url)

        if (
            parsed_url.scheme in ("http", "https")
            and site_key(parsed_url.hostname) == base_site
        ):
            # Remove fragments to avoid duplicate links
            clean_url = parsed_url._replace(
                fragment=""
            ).geturl()

            internal_links[clean_url] = None

    return list(internal_links)
