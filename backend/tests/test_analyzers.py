from backend.app.analyzers.heading_analyzer import analyze_headings
from backend.app.analyzers.image_analyzer import analyze_images
from backend.app.analyzers.link_analyzer import extract_internal_links


def test_heading_analyzer():
    html = "<h1>Welcome</h1><h2>About Us</h2>"

    result = analyze_headings(html)

    assert result["h1_count"] == 1
    assert result["status"] == "PASS"


def test_image_analyzer():
    html = """
    <img src="one.jpg" alt="Running shoes">
    <img src="two.jpg">
    """

    result = analyze_images(html)

    assert result["total_images"] == 2
    assert result["missing_alt"] == 1
    assert result["alt_coverage_percentage"] == 50.0


def test_empty_alt_is_decorative_not_missing():
    result = analyze_images('<img src="icon.svg" alt=""><img src="shoe.jpg">')

    assert result["missing_alt"] == 1
    assert result["decorative_empty_alt"] == 1


def test_page_without_images_is_not_applicable():
    result = analyze_images("<p>No images here</p>")

    assert result["status"] == "NOT_APPLICABLE"
    assert result["total_images"] == 0


def test_internal_link_extraction():
    html = """
    <a href="/about">About</a>
    <a href="https://google.com">Google</a>
    """

    links = extract_internal_links(html, "https://example.com")

    assert "https://example.com/about" in links
    assert not any("google.com" in link for link in links)

def test_links_keep_page_order_so_navigation_is_crawled_first():
    # Regression: links were sorted alphabetically, so on basecamp.com the
    # 20-page budget ran out at /guides/... and /pricing was never audited.
    html = """
    <nav><a href="/pricing">Pricing</a><a href="/features">Features</a></nav>
    <footer><a href="/about">About</a><a href="/pricing">Pricing again</a></footer>
    """

    links = extract_internal_links(html, "https://example.com/")

    assert links == [
        "https://example.com/pricing",
        "https://example.com/features",
        "https://example.com/about",
    ]


import pytest

from backend.app.analyzers.link_analyzer import looks_like_file


@pytest.mark.parametrize("url, is_file", [
    ("https://www.python.org/ftp/python/3.5.6/Python-3.5.6.tgz", True),
    ("https://example.com/guide.PDF", True),
    ("https://example.com/setup.exe", True),
    ("https://www.python.org/downloads/", False),
    ("https://example.com/pricing", False),
    ("https://example.com/about.html", False),
    ("https://example.com/index.php?id=3", False),
    ("https://example.com/releases/python-3.12", False),   # a version, not a file
])
def test_file_links_are_recognised(url, is_file):
    assert looks_like_file(url) is is_file
