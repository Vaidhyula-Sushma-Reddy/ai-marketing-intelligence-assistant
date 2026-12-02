from bs4 import BeautifulSoup


def analyze_metadata(html: str):
    soup = BeautifulSoup(html, "html.parser")

    # Extract title
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None

    # Extract meta description
    description_tag = soup.find(
        "meta",
        attrs={"name": lambda value: value and value.lower() == "description"}
    )

    description = None

    if description_tag:
        description = description_tag.get("content", "").strip()

    # Calculate character lengths
    title_length = len(title) if title else 0
    description_length = len(description) if description else 0

    # Check SEO rules
    title_pass = 30 <= title_length <= 60
    description_pass = 70 <= description_length <= 160

    return {
        "title": {
            "value": title,
            "length": title_length,
            "status": "PASS" if title_pass else "FAIL"
        },
        "meta_description": {
            "value": description,
            "length": description_length,
            "status": "PASS" if description_pass else "FAIL"
        }
    }