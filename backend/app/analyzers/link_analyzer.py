from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse


def extract_internal_links(html: str, page_url: str):
    soup = BeautifulSoup(html, "html.parser")

    base_domain = urlparse(page_url).hostname

    internal_links = set()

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
            and parsed_url.hostname == base_domain
        ):
            # Remove fragments to avoid duplicate links
            clean_url = parsed_url._replace(
                fragment=""
            ).geturl()

            internal_links.add(clean_url)

    return sorted(internal_links)