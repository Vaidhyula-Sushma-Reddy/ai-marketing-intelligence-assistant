from bs4 import BeautifulSoup


def analyze_headings(html: str):
    soup = BeautifulSoup(html, "html.parser")

    h1_tags = soup.find_all("h1")

    headings = {}

    for level in range(1, 7):
        headings[f"h{level}"] = len(
            soup.find_all(f"h{level}")
        )

    h1_count = len(h1_tags)

    if h1_count == 0:
        status = "FAIL"
        message = "Missing H1 heading"
    elif h1_count > 1:
        status = "FAIL"
        message = "Multiple H1 headings found"
    else:
        status = "PASS"
        message = "Exactly one H1 heading found"

    return {
        "heading_counts": headings,
        "h1_count": h1_count,
        "status": status,
        "message": message
    }