from bs4 import BeautifulSoup


def analyze_indexability(html: str):
    soup = BeautifulSoup(html, "html.parser")

    # Find canonical URL
    canonical_tag = soup.find(
        "link",
        rel=lambda value: value and "canonical" in value
    )

    canonical_url = None

    if canonical_tag:
        canonical_url = canonical_tag.get("href")

    # Check robots meta tag
    robots_tag = soup.find(
        "meta",
        attrs={"name": lambda value: value and value.lower() == "robots"}
    )

    robots_content = ""

    if robots_tag:
        robots_content = robots_tag.get("content", "").lower()

    noindex = "noindex" in robots_content

    return {
        "canonical_url": canonical_url,
        "canonical_present": canonical_url is not None,
        "robots_directive": robots_content or None,
        "noindex": noindex,
        "status": "FAIL" if noindex else "PASS"
    }