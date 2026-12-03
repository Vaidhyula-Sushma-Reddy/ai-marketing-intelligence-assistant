from bs4 import BeautifulSoup


# Pass rules from the brief.
TITLE_MIN, TITLE_MAX = 30, 60
DESCRIPTION_MIN, DESCRIPTION_MAX = 70, 160


def clean_text(text):
    """
    Collapse runs of spaces, tabs and newlines into single spaces.
    Browsers and Google display "<title>About\\n    Us</title>" as
    "About Us", so that is the length that matters.
    """

    return " ".join(text.split()) if text else ""


def check_length(value, minimum, maximum):
    """Return (status, reason) so the report says WHY something failed."""

    if not value:
        return "FAIL", "MISSING"

    if len(value) < minimum:
        return "FAIL", "TOO_SHORT"

    if len(value) > maximum:
        return "FAIL", "TOO_LONG"

    return "PASS", "OK"


def analyze_metadata(html: str):
    soup = BeautifulSoup(html, "html.parser")

    # The page title is the first <title> that is not inside an <svg>:
    # an icon's <title> ("Back Button") is not the page title, even on a
    # page with no real title (crawler-test.com/titles/svg_title).
    title_tag = next(
        (tag for tag in soup.find_all("title") if tag.find_parent("svg") is None),
        None,
    )
    title = clean_text(title_tag.get_text()) if title_tag else ""

    description_tag = soup.find(
        "meta",
        attrs={"name": lambda value: value and value.lower() == "description"}
    )

    description = clean_text(description_tag.get("content", "")) if description_tag else ""

    title_status, title_reason = check_length(title, TITLE_MIN, TITLE_MAX)
    description_status, description_reason = check_length(
        description, DESCRIPTION_MIN, DESCRIPTION_MAX
    )

    return {
        "title": {
            "value": title or None,
            "present": bool(title),
            "length": len(title),
            "status": title_status,
            "reason": title_reason
        },
        "meta_description": {
            "value": description or None,
            "present": bool(description),
            "length": len(description),
            "status": description_status,
            "reason": description_reason
        }
    }
