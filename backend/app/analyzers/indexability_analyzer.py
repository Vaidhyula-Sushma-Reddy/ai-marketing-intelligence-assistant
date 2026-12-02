from bs4 import BeautifulSoup


# <meta name="robots"> applies to all search engines; "googlebot" to Google.
ROBOTS_META_NAMES = {"robots", "googlebot"}

# "none" is shorthand for "noindex, nofollow", so it also blocks indexing.
NOINDEX_DIRECTIVES = {"noindex", "none"}


def parse_directives(content: str):
    """
    "NoIndex, follow" -> {"noindex", "follow"}
    The X-Robots-Tag header may name a bot first ("googlebot: noindex"),
    so keep only the part after a colon.
    """

    directives = set()

    for part in (content or "").split(","):
        part = part.split(":")[-1].strip().lower()

        if part:
            directives.add(part)

    return directives


def analyze_indexability(html: str, headers: dict = None):
    soup = BeautifulSoup(html, "html.parser")

    # Find canonical URL
    canonical_tag = soup.find(
        "link",
        rel=lambda value: value and "canonical" in value
    )

    canonical_url = None

    if canonical_tag:
        canonical_url = canonical_tag.get("href")

    # Robots meta tags
    meta_contents = [
        tag.get("content", "")
        for tag in soup.find_all(
            "meta",
            attrs={"name": lambda value: value and value.lower() in ROBOTS_META_NAMES}
        )
    ]

    # Robots rules can also be sent as an HTTP header instead of a meta tag.
    header_value = ""

    for name, value in (headers or {}).items():
        if name.lower() == "x-robots-tag":
            header_value = value

    meta_noindex = any(
        parse_directives(content) & NOINDEX_DIRECTIVES for content in meta_contents
    )
    header_noindex = bool(parse_directives(header_value) & NOINDEX_DIRECTIVES)

    if meta_noindex:
        noindex_source = "meta tag"
    elif header_noindex:
        noindex_source = "X-Robots-Tag header"
    else:
        noindex_source = None

    noindex = noindex_source is not None

    return {
        "canonical_url": canonical_url,
        "canonical_present": canonical_url is not None,
        "robots_directive": ", ".join(c for c in meta_contents if c) or None,
        "x_robots_tag": header_value or None,
        "noindex": noindex,
        "noindex_source": noindex_source,
        "status": "FAIL" if noindex else "PASS"
    }
