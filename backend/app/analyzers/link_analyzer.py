from bs4 import BeautifulSoup
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse


# Query parameters added for ad/analytics tracking. They do not change the
# page, so /pricing?utm_source=x and /pricing are the same page.
TRACKING_PARAMS = {"gclid", "fbclid", "msclkid", "dclid", "mc_cid", "mc_eid", "_ga", "_gl"}


# Extensions that are web pages. Anything else after a dot in the last path
# segment (.tgz, .zip, .pdf, .exe, .png ...) is treated as a file download.
PAGE_EXTENSIONS = {"html", "htm", "xhtml", "shtml", "php", "asp", "aspx", "jsp", "cfm"}


def looks_like_file(url: str) -> bool:
    """
    True for links to downloads such as /ftp/Python-3.5.6.tgz or /guide.pdf.
    /downloads/ and /python-3.12 count as pages (no extension, or one that
    starts with a digit, like a version number).
    """

    last_segment = urlparse(url).path.rsplit("/", 1)[-1]

    if "." not in last_segment:
        return False

    extension = last_segment.rsplit(".", 1)[-1].lower()

    return (
        extension[:1].isalpha()
        and len(extension) <= 5
        and extension not in PAGE_EXTENSIONS
    )


def is_tracking_param(name: str) -> bool:
    name = name.lower()
    return name.startswith("utm_") or name in TRACKING_PARAMS


def clean_url(url: str) -> str:
    """Drop the #fragment and tracking parameters; keep everything else."""

    parsed = urlparse(url)

    query = urlencode([
        (name, value)
        for name, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not is_tracking_param(name)
    ])

    return parsed._replace(fragment="", query=query).geturl()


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
            # Remove fragments and tracking parameters to avoid
            # auditing the same page under several URLs.
            internal_links[clean_url(absolute_url)] = None

    return list(internal_links)
