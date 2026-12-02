from bs4 import BeautifulSoup


def has_content(tag):
    """
    An H1 counts only if it has text, or an image with ALT text
    (e.g. a logo used as the heading). <h1></h1> tells search engines nothing.
    """

    if tag.get_text(strip=True):
        return True

    return any(
        (image.get("alt") or "").strip() for image in tag.find_all("img")
    )


def analyze_headings(html: str):
    soup = BeautifulSoup(html, "html.parser")

    h1_tags = soup.find_all("h1")

    headings = {}

    for level in range(1, 7):
        headings[f"h{level}"] = len(
            soup.find_all(f"h{level}")
        )

    h1_count = len(h1_tags)
    empty_h1_count = sum(1 for tag in h1_tags if not has_content(tag))

    if h1_count == 0:
        reason, message = "MISSING", "Missing H1 heading"
    elif empty_h1_count == h1_count:
        reason, message = "EMPTY", "H1 heading is empty"
    elif h1_count > 1:
        reason, message = "MULTIPLE", "Multiple H1 headings found"
    else:
        reason, message = "OK", "Exactly one H1 heading found"

    return {
        "heading_counts": headings,
        "h1_count": h1_count,
        "empty_h1_count": empty_h1_count,
        "status": "PASS" if reason == "OK" else "FAIL",
        "reason": reason,
        "message": message
    }
